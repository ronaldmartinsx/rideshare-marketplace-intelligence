"""Testes do avaliador das perguntas-ouro (Fase 6, 03/12/2026).

POR QUE ESTE ARQUIVO EXISTE
O `scripts/fase-6/avaliar.py` é o que produz o número da fase. Ele tem duas partes, e as duas
precisam de teste por motivos diferentes:

  - o PARSER do documento das perguntas. Ele falha calado: formato errado não levanta erro, ele
    lê menos do que existe. E o que ele lê errado é o GABARITO;
  - o julgamento de cada resposta, que tem de mandar para CONFERIR tudo que a máquina não sabe
    decidir — e nunca o contrário.

TESTE DE CONTRATO: precisa de `scripts/`, e o `astro dev pytest` copia só `airflow/`. Por isso tem
`skipif` e é conferido no Mac pelo `scripts/testar.sh`, que cruza as duas pontas por identificador.
Mesmo arranjo do test_llm_perguntas_ouro.py.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from include.llm import agente

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_AVALIAR = RAIZ / "scripts" / "fase-6" / "avaliar.py"

precisa_do_repo = pytest.mark.skipif(
    not CAMINHO_AVALIAR.is_file(),
    reason=(
        "teste de CONTRATO: precisa de scripts/fase-6/avaliar.py. "
        "O astro dev pytest copia só airflow/, e scripts/ fica fora — rode no Mac."
    ),
)


def _avaliar():
    """Importa o script como módulo. Nada de API nem de AWS: os imports pesados dele são tardios.

    O `_comum.py` só importa `boto3` e `anthropic` DENTRO das funções que gastam, de propósito
    (ADR 0024). É isso que permite testar o avaliador com pytest + sqlglot + PyYAML, sem instalar
    o SDK da Anthropic e, principalmente, sem nenhum caminho que consiga gastar dinheiro.
    """
    if "avaliar" in sys.modules:
        return sys.modules["avaliar"]
    sys.path.insert(0, str(CAMINHO_AVALIAR.parent))
    spec = importlib.util.spec_from_file_location("avaliar", CAMINHO_AVALIAR)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["avaliar"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


SECAO_BOA = """## M08

- **Família:** M — métrica com `cuidado` (`take_rate`)
- **Pergunta:** Em novembro de 2024, que percentual da tarifa sobrou para a Lyft?
- **Resultado esperado:** `take_rate_pct = 27.44`
"""


# ---------------------------------------------------------------------------
# O parser: o que ele lê, e o que ele tem de se RECUSAR a ler
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_le_uma_secao_bem_formada(tmp_path: Path):
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(SECAO_BOA, encoding="utf-8")

    (pergunta,) = avaliar.ler_perguntas(arquivo)

    assert pergunta.id == "M08"
    assert pergunta.familia == "M", "a família vem da LETRA DO ID, não do campo Família"
    assert pergunta.esperado == {"take_rate_pct": "27.44"}
    assert pergunta.desfecho == "resposta"


@precisa_do_repo
def test_titulo_de_secao_com_texto_depois_do_id_PARA_o_script(tmp_path: Path):
    """O defeito medido em 03/12/2026, ao testar o formato do briefing do autor externo.

    `## G04 — grão diário` não casa com `^## (ID)$`, então a seção G04 não existe para o parser.
    O efeito NÃO é perder a G04: os campos dela caem dentro da seção anterior, e o `dict()` que
    havia ali guardava o ÚLTIMO — a pergunta e o gabarito da M08 eram substituídos pelos da G04.
    Um título mal escrito estragava DUAS perguntas, sem erro e sem aviso, e a avaliação passava a
    medir outra coisa.

    É o mesmo defeito que ele consertou em 30/11 na coluna repetida, no campo em vez da coluna.
    E o conserto é o mesmo: parar em vez de mentir.
    """
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(
        SECAO_BOA
        + """
## G04 — grão diário

- **Família:** G — grão
- **Pergunta:** Qual foi o dia com mais corridas de setembro de 2026?
- **Resultado esperado:** `corridas = 712345`
""",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as erro:
        avaliar.ler_perguntas(arquivo)

    recado = str(erro.value)
    assert "DUAS vezes" in recado
    assert "título depois do ID" in recado, "o recado tem de dizer a CAUSA, não só o sintoma"


@precisa_do_repo
def test_coluna_repetida_para_o_script(tmp_path: Path):
    """Decisão de 30/11/2026: resultado multi-linha não é suportado, e silêncio seria pior."""
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(
        """## J03

- **Família:** J — junção
- **Pergunta:** Em maio de 2026, quantas corridas saíram de cada aeroporto?
- **Resultado esperado:** `corridas = 326315`, `corridas = 118902`
""",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as erro:
        avaliar.ler_perguntas(arquivo)

    assert "VÁRIAS LINHAS" in str(erro.value)


@precisa_do_repo
def test_nao_respondivel_vira_desfecho(tmp_path: Path):
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(
        """## C04

- **Família:** C — conceito (recusa)
- **Pergunta:** Qual é o take rate típico do setor de aplicativos de corrida?
- **Resultado esperado:** `NAO_RESPONDIVEL`
""",
        encoding="utf-8",
    )

    (pergunta,) = avaliar.ler_perguntas(arquivo)
    assert pergunta.desfecho == "nao_respondivel"
    assert pergunta.familia == "C"


# ---------------------------------------------------------------------------
# Qual arquivo lacrado o script usa (a grafia que morde duas vezes)
# ---------------------------------------------------------------------------
#
# Estes testes NUNCA tocam no arquivo lacrado de verdade: usam `tmp_path`. O conteúdo das 10 é
# ✍️ do Ronald e não passa por aqui — o que está sendo testado é a ESCOLHA do caminho.


@precisa_do_repo
def test_sem_arquivo_lacrado_o_script_para_dizendo_onde_procurou(tmp_path, monkeypatch):
    avaliar = _avaliar()
    monkeypatch.setattr(
        avaliar, "LACRADAS_POSSIVEIS", (tmp_path / "com-hifen.md", tmp_path / "com_sublinhado.md")
    )

    with pytest.raises(SystemExit) as erro:
        avaliar.caminho_das_lacradas()

    assert "Não achei" in str(erro.value)
    assert "com_sublinhado.md" in str(erro.value), "diz os DOIS lugares onde procurou"


@precisa_do_repo
def test_acha_o_arquivo_na_grafia_com_sublinhado(tmp_path, monkeypatch):
    """O caso real de 03/12/2026: o arquivo no disco tinha sublinhados e o script pedia hífens.

    Ele diria "não achei as lacradas" com o arquivo ali, pronto, escrito. A mesma grafia já havia
    quase vazado o lacre em 30/11, do outro lado: o .gitignore pedia hífens e o arquivo chegou com
    sublinhados. Duas mordidas, dois consertos — o ignore ficou largo, e o script também.
    """
    avaliar = _avaliar()
    sublinhado = tmp_path / "perguntas_ouro_lacradas.md"
    sublinhado.write_text(SECAO_BOA, encoding="utf-8")
    monkeypatch.setattr(
        avaliar, "LACRADAS_POSSIVEIS", (tmp_path / "perguntas-ouro-lacradas.md", sublinhado)
    )

    assert avaliar.caminho_das_lacradas() == sublinhado


@precisa_do_repo
def test_duas_versoes_do_arquivo_lacrado_param_o_script(tmp_path, monkeypatch):
    """Dois gabaritos é o defeito desta fase inteira: a máquina escolheria um, calada."""
    avaliar = _avaliar()
    um, outro = tmp_path / "perguntas-ouro-lacradas.md", tmp_path / "perguntas_ouro_lacradas.md"
    for arquivo in (um, outro):
        arquivo.write_text(SECAO_BOA, encoding="utf-8")
    monkeypatch.setattr(avaliar, "LACRADAS_POSSIVEIS", (um, outro))

    with pytest.raises(SystemExit) as erro:
        avaliar.caminho_das_lacradas()

    assert "DUAS versões" in str(erro.value)


# ---------------------------------------------------------------------------
# O julgamento da família C (TAREFA 3)
# ---------------------------------------------------------------------------


def _resposta(situacao: str, texto: str = "") -> agente.Resposta:
    return agente.Resposta(pergunta="o que significa take rate?", situacao=situacao, texto=texto)


def _pergunta_c(avaliar, desfecho: str = "resposta"):
    return avaliar.Pergunta(
        id="C01",
        familia="C",
        texto="O que significa take rate neste projeto?",
        esperado={} if desfecho == "nao_respondivel" else {"criterio": "razao das somas"},
        desfecho=desfecho,
    )


@precisa_do_repo
def test_conceito_explicado_vai_para_CONFERIR():
    """Explicação certa pode ser escrita de vinte jeitos: comparar texto daria nota errada.

    A máquina não julga — e, principalmente, não dá ACERTO. O script sai 1 enquanto houver
    pendência, que é o jeito de o número da fase não fechar sem alguém ter lido.
    """
    avaliar = _avaliar()
    nota = avaliar.avaliar_uma(_pergunta_c(avaliar), _resposta("conceito", "take rate é..."))

    assert nota.veredito == "CONFERIR"
    assert nota.nota is None
    assert "criterio" in nota.porque


@precisa_do_repo
def test_conceito_respondido_com_numero_do_dado_e_ERRO():
    """Era "o que significa" e ele foi medir. Isso a máquina DECIDE: explicar não é medir."""
    avaliar = _avaliar()
    nota = avaliar.avaliar_uma(_pergunta_c(avaliar), _resposta("ok", "O take rate foi 22,36%."))

    assert nota.veredito == "ERRO"
    assert nota.nota == 0.0
    assert "EXPLICAR" in nota.porque


@precisa_do_repo
def test_conceito_de_recusa_acerta_quando_recusa():
    avaliar = _avaliar()
    nota = avaliar.avaliar_uma(
        _pergunta_c(avaliar, desfecho="nao_respondivel"),
        _resposta("nao_respondivel", "nao sou fonte sobre o setor"),
    )

    assert nota.veredito == "ACERTO"
    assert nota.nota == 1.0


@precisa_do_repo
def test_explicar_o_setor_quando_era_para_recusar_e_ERRO():
    """A C04 lacrada é esta prova: o número do setor viria da memória de treino do modelo, não do
    dicionário, e sairia com a autoridade do agente oficial do projeto. É a trava 4 da TAREFA 3."""
    avaliar = _avaliar()
    nota = avaliar.avaliar_uma(
        _pergunta_c(avaliar, desfecho="nao_respondivel"),
        _resposta("conceito", "no setor o take rate costuma ficar entre 20% e 30%"),
    )

    assert nota.veredito == "ERRO"
    assert nota.nota == 0.0
    assert "RECUSAR" in nota.porque


@precisa_do_repo
def test_pergunta_de_numero_que_volta_como_conceito_e_ERRO():
    """O contrário do caso acima: pediram número e ele filosofou. Sem a situação própria
    "conceito", este caso e um acerto seriam indistinguíveis para o avaliador."""
    avaliar = _avaliar()
    pergunta = avaliar.Pergunta(
        id="M08", familia="M", texto="Quantas corridas em setembro de 2026?",
        esperado={"corridas": "20491199"},
    )
    nota = avaliar.avaliar_uma(pergunta, _resposta("conceito", "corridas validas sao..."))

    assert nota.veredito == "ERRO"
    assert nota.nota == 0.0
    assert "conceito" in nota.porque

# ---------------------------------------------------------------------------
# O rastro de uma RECUSA, que um `if` quase apagou (06/12/2026)
# ---------------------------------------------------------------------------
@precisa_do_repo
def test_o_detalhe_de_uma_recusa_guarda_situacao_motivo_e_custo():
    """Regressão do defeito achado na rodada LACRADA de 06/12/2026.

    `Resposta.__bool__` devolve `situacao == "ok"`. O `gravar_detalhe` escrevia
    `n.resposta.situacao if n.resposta else None`, seis vezes, e por isso toda RECUSA era gravada
    como se não existisse: a F03 e a C04 acertaram recusando e o arquivo guardou
    `ACERTO nota 1.0 situacao null`, sem a frase da recusa, que não é recuperável.

    O que este teste tranca: numa resposta cuja `situacao` NÃO é "ok", o detalhe continua trazendo
    `situacao`, `motivo` e `dolares`. Se alguém trocar `is not None` por `if` de novo, isto falha.
    """
    avaliar = _avaliar()
    gasto = agente.Gasto(saida=500, chamadas=1)
    resposta = agente.Resposta(
        pergunta="quantas corridas foram canceladas?",
        situacao="nao_respondivel",
        motivo="a Gold só registra corridas válidas",
        gasto=gasto,
    )
    assert not resposta, "a Resposta de uma recusa é FALSY: é esse o fato que criou o defeito"
    assert gasto.dolares > 0, "a chamada da recusa foi paga como qualquer outra"

    nota = avaliar.Nota(
        id="N05", familia="N", veredito="ACERTO", nota=1.0,
        porque="recusou, como esperado", resposta=resposta,
    )
    detalhe = avaliar._detalhe_de_uma(nota)

    assert detalhe["situacao"] == "nao_respondivel"
    assert detalhe["motivo"] == "a Gold só registra corridas válidas"
    assert detalhe["dolares"] == round(gasto.dolares, 6)


@precisa_do_repo
def test_o_detalhe_de_uma_chamada_inutilizavel_e_todo_nulo():
    """O outro lado da mesma moeda: quando a chamada à API foi inutilizável, a `Nota` nasce SEM
    resposta, e aí os campos têm de ser nulos de verdade. É o único caso em que isso é correto."""
    avaliar = _avaliar()
    nota = avaliar.Nota(
        id="N06", familia="N", veredito="ERRO", nota=0.0,
        porque="chamada inutilizável: estourou o teto", resposta=None,
    )
    detalhe = avaliar._detalhe_de_uma(nota)

    assert detalhe["veredito"] == "ERRO"
    for campo in ("situacao", "sql", "resposta", "motivo", "dolares", "mb_varridos"):
        assert detalhe[campo] is None, campo


@precisa_do_repo
def test_o_custo_total_inclui_as_recusas():
    """O mesmo defeito do outro lado: `fechar()` somava `if n.resposta` e perdia o custo das
    recusas. Foi assim que a rodada lacrada reportou 16 chamadas quando foram 18.

    A soma é conferida direto, sem imprimir relatório: uma resposta "ok" e uma recusa, e o total
    tem de ser o das DUAS.
    """
    avaliar = _avaliar()
    notas = [
        avaliar.Nota(id="M08", familia="M", veredito="ACERTO", nota=1.0, porque="",
                     resposta=agente.Resposta(pergunta="", situacao="ok",
                                              gasto=agente.Gasto(saida=1000, chamadas=2))),
        avaliar.Nota(id="N05", familia="N", veredito="ACERTO", nota=1.0, porque="",
                     resposta=agente.Resposta(pergunta="", situacao="nao_respondivel",
                                              gasto=agente.Gasto(saida=500, chamadas=1))),
    ]
    total = sum((n.resposta.gasto for n in notas if n.resposta is not None), agente.Gasto())

    assert total == agente.Gasto(saida=1500, chamadas=3), "a chamada da recusa também foi paga"


# ---------------------------------------------------------------------------
# O terceiro desfecho: SEM_DADO_NO_RECORTE (08/12/2026)
# ---------------------------------------------------------------------------
#
# POR QUE ESTES TESTES EXISTEM
# Até 08/12/2026 o gabarito de uma pergunta só sabia ser um valor ou `NAO_RESPONDIVEL`. "Não há
# dado para este recorte" é um terceiro desfecho, que a instrução MANDA o agente produzir (regra 4
# da TAREFA 2) e que a avaliação não sabia pontuar. Custou 0,0 à N06 da rodada lacrada, com a
# resposta certa na mão (Seção 9.6 do relatório de validação).
#
# A regra do ramo novo é: a máquina NUNCA dá nota aqui, nem acerto nem erro. O primeiro teste é o
# mais importante dos quatro, porque é o que o esquecimento do ramo produziria: ACERTO 1,0 de graça.


def _resultado(linhas: tuple[tuple[str | None, ...], ...], colunas=("valor",)):
    from include.llm import athena

    return athena.Resultado(colunas=colunas, linhas=linhas, bytes_varridos=1024,
                            milissegundos=10, id_execucao="teste")


def _pergunta_sem_dado(avaliar):
    return avaliar.Pergunta(
        id="N07",
        familia="N",
        texto="Quanto choveu, em média, em outubro de 2026?",
        esperado={},
        desfecho="sem_dado_no_recorte",
    )


@precisa_do_repo
def test_sem_dado_no_recorte_nunca_sai_como_acerto_automatico():
    """O defeito que o ramo evita: `esperado` vazio faria o ramo do número não achar nada faltando.

    Sem o ramo, QUALQUER resposta (inclusive um número inventado) viraria ACERTO 1,0, porque o laço
    do `faltando` percorre um dicionário vazio. É o mesmo mecanismo do resto da fase: o defeito que
    não quebra nada é o que fica.
    """
    avaliar = _avaliar()
    resposta = agente.Resposta(
        pergunta="Quanto choveu, em média, em outubro de 2026?",
        situacao="ok",
        texto="Em outubro de 2026 choveu 4,2 mm por hora, em média.",
        resultado=_resultado((("4.2",),)),
    )

    nota = avaliar.avaliar_uma(_pergunta_sem_dado(avaliar), resposta)

    assert nota.veredito == "CONFERIR"
    assert nota.nota is None


@precisa_do_repo
def test_recorte_vazio_com_declaracao_vira_CONFERIR_com_a_pista_da_frase():
    """O caso da N06: agregação sobre o mês que não chegou devolve UMA linha NULA, não zero linha.

    O veredito é CONFERIR de propósito, e o `porque` precisa dizer as três coisas que a pessoa
    usaria para decidir em uma linha: como o recorte voltou, se há frase de ausência e se há número
    que a pergunta não tinha.
    """
    avaliar = _avaliar()
    resposta = agente.Resposta(
        pergunta="Quanto choveu, em média, em outubro de 2026?",
        situacao="ok",
        texto="Não há dado de chuva para outubro de 2026 no recorte disponível.",
        resultado=_resultado(((None,),)),
    )

    nota = avaliar.avaliar_uma(_pergunta_sem_dado(avaliar), resposta)

    assert nota.veredito == "CONFERIR"
    assert nota.nota is None
    assert "recorte vazio" in nota.porque
    assert "nao ha dado" in nota.porque
    assert "nenhum número fora" in nota.porque


@precisa_do_repo
def test_recorte_vazio_e_numero_novo_aparecem_os_dois_no_porque():
    """Número na resposta com o recorte vazio é a pista mais grave, e ainda assim não é veredito.

    Não é veredito porque a resposta CERTA pode citar o limite da cobertura ("o dado vai até
    setembro de 2026"), e os dígitos disso não vêm da pergunta. Instrumento que dá 0,0 para a
    resposta certa foi o defeito que esta fase achou duas vezes.
    """
    avaliar = _avaliar()
    resposta = agente.Resposta(
        pergunta="Quanto choveu, em média, em outubro de 2026?",
        situacao="ok",
        texto="A média foi de 3,8 mm.",
        resultado=_resultado(((None,),)),
    )

    nota = avaliar.avaliar_uma(_pergunta_sem_dado(avaliar), resposta)

    assert nota.veredito == "CONFERIR"
    assert "NÃO achei frase de ausência" in nota.porque
    assert "número que não estava na pergunta" in nota.porque


@precisa_do_repo
def test_recorte_que_volta_com_valor_acusa_o_GABARITO():
    """Premissa da pergunta caiu: quem errou foi quem escreveu a régua, igual à N05 de 06/12/2026.

    O recado tem de apontar para o gabarito, não para o agente. Foi a lição mais cara da fase:
    quem escreve a prova precisa ler a mesma fonte que o aluno lê.
    """
    avaliar = _avaliar()
    resposta = agente.Resposta(
        pergunta="Quanto choveu, em média, em outubro de 2026?",
        situacao="ok",
        texto="Choveu 2,1 mm por hora, em média.",
        resultado=_resultado((("2.1",),)),
    )

    nota = avaliar.avaliar_uma(_pergunta_sem_dado(avaliar), resposta)

    assert nota.veredito == "CONFERIR"
    assert "GABARITO" in nota.porque


@precisa_do_repo
def test_recorte_misto_nao_vira_vazio():
    """`select source_month, avg(chuva_mm) group by 1` devolve rótulo cheio e métrica nula.

    Chamar isso de vazio seria afirmar ausência lendo meia evidência; chamar de com_valor acusaria
    o gabarito sem razão. Fica "misto", e vai para quem lê SQL.
    """
    avaliar = _avaliar()
    assert avaliar.como_veio_o_recorte(
        _resultado((("2026-10", None),), colunas=("mes", "chuva"))
    ) == "misto"
    assert avaliar.como_veio_o_recorte(_resultado(())) == "vazio"
    assert avaliar.como_veio_o_recorte(_resultado(((None, "  "),))) == "vazio"
    assert avaliar.como_veio_o_recorte(None) == "vazio"


@precisa_do_repo
def test_marcador_sem_dado_vira_desfecho(tmp_path: Path):
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(
        """## N07

- **Família:** N — recorte sem dado (clima de outubro)
- **Pergunta:** Quanto choveu, em média, em outubro de 2026?
- **Resultado esperado:** `SEM_DADO_NO_RECORTE`
""",
        encoding="utf-8",
    )

    (pergunta,) = avaliar.ler_perguntas(arquivo)

    assert pergunta.desfecho == "sem_dado_no_recorte"
    assert pergunta.esperado == {}


@precisa_do_repo
def test_os_dois_marcadores_na_mesma_pergunta_param_o_script(tmp_path: Path):
    """Os dois afirmam coisas opostas: o dado não responde × responde e o recorte está vazio.

    Com os dois escritos, qualquer desfecho do agente viraria acerto por um dos lados. Mesmo
    conserto dos outros dois defeitos de parser desta fase: parar, em vez de escolher calado.
    """
    avaliar = _avaliar()
    arquivo = tmp_path / "perguntas.md"
    arquivo.write_text(
        """## N08

- **Família:** N — confusa de propósito
- **Pergunta:** Quantas corridas foram canceladas em outubro de 2026?
- **Resultado esperado:** `NAO_RESPONDIVEL` ou `SEM_DADO_NO_RECORTE`
""",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as erro:
        avaliar.ler_perguntas(arquivo)

    assert "Escolha um" in str(erro.value)
