"""Guardas do tema e dos componentes do app (Fase 6, 09/12/2026).

POR QUE ESTE ARQUIVO EXISTE
O app agora tem aparência própria, portada do design system Bancada, e aparência quebra de um
jeito diferente de código: ela não levanta exceção. Um hex trocado, um `@import` fora de lugar ou
um link que envelheceu não falham em lugar nenhum, só aparecem errados na tela de quem abrir.

São quatro famílias de guarda, e cada uma nasceu de um defeito real:

  1. DUAS CÓPIAS DA MESMA VERDADE. O `.streamlit/config.toml` e o `app/tema.py` descrevem as
     mesmas cores, porque o Streamlit exige as dele num TOML e o resto sai de CSS. A regra escrita
     nos dois arquivos é "nenhum hex nasce no config"; sem teste, isso é um pedido.
  2. O `@IMPORT` FORA DA PRIMEIRA LINHA. O navegador descarta um `@import` que venha depois de
     qualquer seletor, e as três fontes somem sem aviso.
  3. O ESTADO QUE ATRAVESSA A REEXECUÇÃO. Achado em 09/12/2026: um guard em `st.session_state`
     fez a folha de estilo ser emitida só na primeira execução. A página voltava sem CSS a partir
     da segunda, e o rodapé era onde isso aparecia primeiro.
  4. NÚMERO E LINK QUE ENVELHECEM. O recorte do dado e o endereço do relatório existem em mais de
     um lugar do repositório, e o jeito mais comum de ficarem errados é um deles ser atualizado.

TESTE DE CONTRATO: precisa de `app/`, `.streamlit/` e `docs/`, e o `astro dev pytest` copia só
`airflow/`. Por isso tem `skipif` e é conferido no Mac pelo `scripts/testar.sh`, que cruza as duas
pontas por identificador. Mesmo arranjo do `test_llm_avaliador.py`.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_TEMA = RAIZ / "app" / "tema.py"
CAMINHO_COMPONENTES = RAIZ / "app" / "componentes.py"
CAMINHO_CONFIG = RAIZ / ".streamlit" / "config.toml"
CAMINHO_README = RAIZ / "README.md"
CAMINHO_ABERTAS = RAIZ / "docs" / "perguntas-ouro-abertas.md"

precisa_do_repo = pytest.mark.skipif(
    not CAMINHO_TEMA.is_file(),
    reason=(
        "teste de CONTRATO: precisa de app/ e .streamlit/, que ficam fora de airflow/. "
        "O astro dev pytest copia só airflow/ — rode no Mac."
    ),
)

HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def _texto(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def constantes(caminho: Path) -> dict[str, object]:
    """As constantes de módulo do arquivo, lidas pela ÁRVORE em vez de importadas.

    POR QUE NÃO IMPORTAR: `app/componentes.py` importa `streamlit`, e o streamlit não está (nem
    deve estar) no ambiente de teste. Ele tem 36 dependências e não roda no contêiner do Airflow;
    pôr isso na suíte para conferir quatro strings seria pagar caro por nada.

    É a mesma "guarda estática" que o projeto já usa no `test_app_guardas.py`: o teste lê o código
    em vez de executá-lo. Só literais entram (`ast.literal_eval`); o que não é literal é ignorado.
    """
    valores: dict[str, object] = {}
    for no in ast.parse(_texto(caminho)).body:
        if not isinstance(no, ast.Assign):
            continue
        for alvo in no.targets:
            if isinstance(alvo, ast.Name):
                try:
                    valores[alvo.id] = ast.literal_eval(no.value)
                except ValueError:
                    pass
    return valores


def ambiente_isolado(caminho: Path, nomes: set[str]) -> dict[str, object]:
    """Executa SÓ as funções pedidas e as constantes literais do arquivo, num espaço vazio.

    POR QUE ISTO EXISTE. `app/componentes.py` importa streamlit, que não está no ambiente de teste
    (36 dependências, e não roda no contêiner do Airflow). Mas várias funções dele são puras:
    formatam data, número e etiqueta, sem tocar na tela. Elas merecem teste de COMPORTAMENTO, não
    só de texto do código.

    A saída: a árvore é filtrada, sobra o que não depende de nada, e isso é compilado e executado
    sozinho. Se uma dessas funções um dia passar a chamar `st.`, este ajudante falha com
    NameError, e a falha é informativa: a função deixou de ser pura.
    """
    arvore = ast.parse(_texto(caminho))
    corpo: list[ast.stmt] = []
    for no in arvore.body:
        if isinstance(no, ast.ImportFrom) and no.module == "__future__":
            corpo.append(no)
        elif isinstance(no, ast.Assign):
            try:
                ast.literal_eval(no.value)
            except ValueError:
                continue
            corpo.append(no)
        elif isinstance(no, ast.FunctionDef) and no.name in nomes:
            corpo.append(no)

    espaco: dict[str, object] = {}
    exec(compile(ast.Module(body=corpo, type_ignores=[]), str(caminho), "exec"), espaco)  # noqa: S102
    faltando = nomes - set(espaco)
    assert not faltando, f"não achei no {caminho.name}: {sorted(faltando)}"
    return espaco


def textos_de_codigo(caminho: Path) -> list[str]:
    """Todo texto que o arquivo pode EXIBIR: literais de string, menos as docstrings.

    A primeira versão desta guarda lia o arquivo inteiro e reprovava por causa do exemplo escrito
    na docstring do `periodo_curto` (`"`2024-01`, `2026-10` vira..."`). Seria o terceiro teste
    desta fase a casar com a própria explicação: já aconteceu com o guard do `session_state` e com
    a contagem do `subir_app.sh`. Exemplo em docstring não vai parar na tela de ninguém; string de
    código, sim. Comentário também não entra, porque a árvore nem o enxerga.
    """
    arvore = ast.parse(_texto(caminho))
    docstrings = {
        id(no.body[0].value)
        for no in ast.walk(arvore)
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and no.body
        and isinstance(no.body[0], ast.Expr)
        and isinstance(no.body[0].value, ast.Constant)
        and isinstance(no.body[0].value.value, str)
    }
    return [
        no.value for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str)
        and id(no) not in docstrings
    ]


def fonte_da_funcao(caminho: Path, nome: str) -> str:
    (funcao,) = [
        no for no in ast.walk(ast.parse(_texto(caminho)))
        if isinstance(no, ast.FunctionDef) and no.name == nome
    ]
    return ast.unparse(funcao)


# ---------------------------------------------------------------------------
# 1. As duas cópias da mesma verdade
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_todo_hex_do_config_existe_como_token_no_tema():
    """A regra de manutenção que os dois arquivos anunciam, cobrada.

    O `config.toml` pinta o que o Streamlit desenha; o `tema.py` pinta o resto. Se um hex só
    existir no TOML, ele é um valor sem dono: ninguém sabe de que token ele veio, e a próxima
    mudança de paleta deixa o app com duas aparências ao mesmo tempo.
    """
    do_config = {h.upper() for h in HEX.findall(_texto(CAMINHO_CONFIG))}
    do_tema = {h.upper() for h in HEX.findall(_texto(CAMINHO_TEMA))}

    orfaos = sorted(do_config - do_tema)
    assert not orfaos, (
        f"estes hex existem no .streamlit/config.toml e não em app/tema.py: {orfaos}. "
        "Nenhum hex nasce no config: crie o token primeiro."
    )


@precisa_do_repo
def test_o_tema_e_claro_nos_dois_arquivos():
    """A tese do Bancada aplicada: o artefato é claro. Trocar isso é decisão, não ajuste."""
    config = _texto(CAMINHO_CONFIG)
    assert 'base = "light"' in config
    assert "#F4F6F8" in config, "o fundo é o --papel do Bancada"


# ---------------------------------------------------------------------------
# 2. A folha de estilo
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_o_import_das_fontes_e_a_primeira_regra_da_folha():
    """Depois de qualquer seletor, o navegador DESCARTA o `@import`, e as fontes somem caladas."""
    fonte = _texto(CAMINHO_TEMA)
    inicio = fonte.index("<style>")
    depois = fonte[inicio + len("<style>"):]
    # A primeira coisa que não é comentário nem linha em branco tem de ser o @import.
    sem_comentario = re.sub(r"/\*.*?\*/", "", depois, flags=re.S).strip()
    assert sem_comentario.startswith("@import"), (
        "o @import das fontes não é a primeira regra da folha: as três famílias do Bancada não "
        f"vão carregar. Primeira regra encontrada: {sem_comentario[:80]!r}"
    )


@precisa_do_repo
def test_a_folha_e_emitida_em_toda_reexecucao():
    """Regressão do defeito de 09/12/2026: o guard em `st.session_state` matava o CSS.

    O Streamlit reconstrói a página a cada interação, e o `session_state` sobrevive. Um guard de
    "já apliquei" guardado ali acerta na primeira execução e, da segunda em diante, devolve uma
    página SEM FOLHA DE ESTILO. O rodapé foi onde apareceu primeiro, mas tinham sumido também os
    chips e o versalete.

    O teste lê a ÁRVORE da função, e não o texto dela: a primeira versão procurava a palavra
    `session_state` no código impresso e casava com a própria docstring, que conta esta história.
    Procurar o acesso ao atributo responde a pergunta certa ("ela consulta o estado?") em vez de
    "a palavra aparece em algum lugar?".
    """
    arvore = ast.parse(_texto(CAMINHO_TEMA))
    (funcao,) = [
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == "estilos"
    ]
    acessos = [
        ast.unparse(no) for no in ast.walk(funcao)
        if isinstance(no, ast.Attribute) and no.attr == "session_state"
    ]
    assert not acessos, (
        f"estilos() voltou a consultar o session_state ({acessos}). A folha tem de ser emitida "
        "em TODA reexecução: a página é reconstruída do zero, o session_state não."
    )


# ---------------------------------------------------------------------------
# 3. Número e link que envelhecem
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_o_recorte_do_dado_na_tela_e_o_mesmo_do_conjunto_ouro():
    """O recorte anunciado na tela é o mesmo que o Anexo A das perguntas-ouro declara.

    São dois lugares porque servem a leitores diferentes: a tela, para quem abre o app, e o anexo,
    para quem escreve pergunta nova. Este teste impede que só um dos dois seja atualizado.

    O QUE ELE NÃO PEGA, E ISSO CUSTOU UM APP PÚBLICO MENTINDO (10/12/2026). Ele compara duas
    cópias da mesma frase: garante COERÊNCIA entre elas, nunca a VERDADE de nenhuma. O pipeline
    construiu 2026-10 sozinho, os dois lugares continuaram dizendo 2026-09, e este teste passou
    verde enquanto a página pública afirmava um recorte que o dado desmentia.

    Quem derrubou a afirmação velha foi uma pergunta-ouro contra o dado real (a H01), numa rodada
    paga. Não existe teste de graça que faça isso: a verdade está na Gold, e chegar nela custa uma
    consulta. O que dá para exigir sem gastar é que a constante diga QUANDO foi conferida, para a
    data velha ser visível a quem ler.
    """
    sys.path.insert(0, str(RAIZ / "airflow"))
    from include.llm import config

    de, ate = config.RECORTE_DOS_DADOS
    anexo = _texto(CAMINHO_ABERTAS)

    assert f"**{de} a {ate}**" in anexo, (
        f"o Anexo A não declara o recorte {de} a {ate} que o config.py afirma"
    )
    assert f"({config.MESES_DE_DADO} meses)" in anexo

    # A data da conferência é o único antídoto barato contra a podridão silenciosa: ela não prova
    # que o número está certo, mas mostra de quando é a afirmação.
    assert config.RECORTE_CONFERIDO_EM, "o recorte tem de dizer quando foi conferido"
    assert config.RECORTE_CONFERIDO_EM in anexo, (
        f"o Anexo A não registra a conferência de {config.RECORTE_CONFERIDO_EM}"
    )


@precisa_do_repo
def test_o_link_do_relatorio_e_o_mesmo_do_readme():
    """Três cópias de um link é o jeito mais fácil de ter duas erradas."""
    c = constantes(CAMINHO_COMPONENTES)
    assert c["RELATORIO_PBI"] in _texto(CAMINHO_README), (
        "o link do Power BI no app não é o mesmo do README"
    )


@precisa_do_repo
def test_o_rodape_leva_portfolio_github_e_linkedin():
    """O rodapé é o mesmo do portfólio: é por ele que alguém chega no resto do trabalho."""
    c = constantes(CAMINHO_COMPONENTES)
    assert c["PORTFOLIO"]
    assert "github.com" in c["GITHUB"]
    assert "linkedin.com" in c["LINKEDIN"]
    assert c["REPOSITORIO"].startswith("https://github.com/")


# ---------------------------------------------------------------------------
# 4. O que o app afirma sobre o dado
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_a_tela_nao_repete_o_erro_do_anexo_sobre_gorjeta_e_clima():
    """A lista do que o dado NÃO tem não pode citar gorjeta nem clima: o dado tem os dois.

    O Anexo A das perguntas-ouro afirmava que não tinha, e a rodada lacrada de 06/12/2026 provou
    o contrário (`gorjetas_total` na `fct_demanda_zona_hora`; as cinco colunas de clima na
    `dim_tempo_hora`, nulas nos meses que a Silver do clima ainda não tem). Publicar essa lista
    para um recrutador seria publicar o defeito que a fase achou.
    """
    tudo = " ".join(constantes(CAMINHO_COMPONENTES)["NAO_RESPONDE"]).lower()

    assert "gorjeta" not in tudo, "o dado TEM gorjeta (gorjetas_total)"
    assert "clima" not in tudo and "chuva" not in tudo, "o dado TEM clima (dim_tempo_hora)"


@precisa_do_repo
def test_os_exemplos_clicaveis_continuam_existindo():
    """Eles são a coisa mais útil da tela para quem chega sem saber o que perguntar."""
    exemplos = constantes(CAMINHO_COMPONENTES)["EXEMPLOS"]
    assert len(exemplos) >= 3
    assert all(e.strip().endswith("?") for e in exemplos), "exemplo é pergunta"

# ---------------------------------------------------------------------------
# 5. A revisão de tela de 13/12/2026
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_a_etiqueta_do_cartao_vem_da_situacao_e_nao_do_texto_da_pergunta():
    """A etiqueta é consequência do que a execução produziu, não um rótulo escrito por cima.

    Casar por pedaço do texto da pergunta ("JFK" é contagem, "5 zonas" é ranking) funcionaria hoje
    e ficaria errado em silêncio no dia em que as quatro fossem regravadas com outras palavras. É o
    formato de defeito que esta fase achou três vezes: nada falha, só passa a mentir.
    """
    etiqueta = ambiente_isolado(
        CAMINHO_COMPONENTES, {"etiqueta_do_comportamento"}
    )["etiqueta_do_comportamento"]

    assert etiqueta("ok", 1) == "CONTAGEM"
    assert etiqueta("ok", 5) == "RANKING"
    assert etiqueta("conceito", None).startswith("CONCEITO")
    assert etiqueta("nao_respondivel", None).startswith("RECUSA")
    assert etiqueta("barrado", None)
    assert etiqueta("erro_no_athena", None)

    fonte = fonte_da_funcao(CAMINHO_COMPONENTES, "etiqueta_do_comportamento").lower()
    for pedaco in ("jfk", "take rate", "zonas", "cancel"):
        assert pedaco not in fonte, (
            f"a etiqueta voltou a depender do texto da pergunta ({pedaco!r}): regravar as quatro "
            "respostas deixaria o rótulo errado sem nada falhar."
        )


@precisa_do_repo
def test_data_numero_e_periodo_saem_em_portugues():
    """Formatação é trabalho de tela, e a tela toda fala português. Os dígitos são os mesmos."""
    espaco = ambiente_isolado(
        CAMINHO_COMPONENTES, {"data_br", "numero_br", "mes_curto", "periodo_curto"}
    )

    assert espaco["data_br"]("2026-12-09") == "09/12/2026"
    assert espaco["numero_br"](16198) == "16.198"
    assert espaco["numero_br"](374883) == "374.883"
    assert espaco["mes_curto"]("2024-01") == "jan/2024"
    assert espaco["periodo_curto"]("2024-01", "2026-10") == "jan/2024–out/2026"


@precisa_do_repo
def test_o_recorte_da_tela_nao_esta_escrito_a_mao_em_lugar_nenhum():
    """A linha de metadados do topo é DERIVADA do config, e tem de continuar sendo.

    Em 10/12/2026 a página pública anunciou um recorte que o dado desmentia, porque o mês estava
    copiado em dois lugares e só um foi atualizado. Um mês escrito à mão dentro de `app/` é esse
    defeito esperando para acontecer de novo, agora num texto que o visitante lê primeiro.
    """
    sys.path.insert(0, str(RAIZ / "airflow"))
    from include.llm import config

    de, ate = config.RECORTE_DOS_DADOS
    proibidos = {de, ate, "jan/2024"}
    for arquivo in sorted((RAIZ / "app").glob("*.py")):
        for texto in textos_de_codigo(arquivo):
            for proibido in proibidos:
                assert proibido not in texto, (
                    f"{arquivo.name} tem {proibido!r} escrito à mão em {texto[:60]!r}. O recorte "
                    "vem do config.RECORTE_DOS_DADOS, que é o único lugar que diz quando foi "
                    "conferido."
                )


@precisa_do_repo
def test_a_assinatura_do_rodape_e_grande_o_bastante_para_ser_lida():
    """A 16 px o sinal da marca parecia caractere quebrado, e assinatura ilegível é pior que nenhuma."""
    sinal = constantes(CAMINHO_COMPONENTES)["_SINAL_MARCA"]
    altura = re.search(r'height="(\d+)"', str(sinal))
    assert altura, "o SVG da assinatura perdeu o atributo height"
    assert int(altura.group(1)) >= 24, (
        f"a assinatura do rodapé está com {altura.group(1)}px: a 16px ela lê como glifo quebrado."
    )


@precisa_do_repo
def test_o_sql_mostrado_na_tela_continua_sendo_o_executado():
    """`sql_para_ler` só pode mexer em espaço em branco, e tem de voltar ao texto cru se falhar.

    A tela afirma "SQL executado no Athena". Mostrar ali uma consulta reescrita seria a mesma
    categoria de defeito que esta fase consertou o tempo todo, com a agravante de estar numa página
    pública: a evidência deixaria de ser evidência sem nada falhar.
    """
    fonte = fonte_da_funcao(CAMINHO_COMPONENTES, "sql_para_ler")
    assert "pretty=True" in fonte, "a formatação do SQL saiu do sqlglot"
    assert "return sql" in fonte, (
        "sql_para_ler não volta mais ao texto cru quando o parse falha: uma consulta que o sqlglot "
        "não entenda sumiria da tela em vez de aparecer como está."
    )
