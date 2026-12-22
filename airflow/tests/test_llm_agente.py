"""Testes do laço do agente, com dublês da API e do Athena (Fase 6, passo 4).

NENHUMA CHAMADA REAL, E AQUI ISSO É MAIS GRAVE QUE NO RESTO DO PROJETO. O `astro dev pytest`
carrega o `airflow/.env`, então a `ANTHROPIC_API_KEY` ESTÁ disponível dentro dos testes: um teste
descuidado não falharia por falta de chave — ele gastaria dinheiro em silêncio, a cada rodada, para
sempre. O dublê não é conveniência, é a trava.

O que os dublês deixam provar, e uma chamada real não deixaria:
  - que o `system` sai IDÊNTICO nas duas chamadas (a fronteira do cache, byte a byte);
  - quantas chamadas pagas cada caminho gasta — inclusive os caminhos de falha;
  - que o Athena NÃO é chamado quando o validador barra.

O que eles não provam: que o formato da chamada é aceito pela API de verdade. Isso só a chamada
real prova, e ela vive no scripts/fase-6/perguntar.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from include.llm import agente, athena, config, prompt, validador

# Um SQL que passa nas 6 regras do validador, e um que não passa a R4 (fato sem filtro).
SQL_BOM = "SELECT count(*) AS total FROM gold.fct_od_mensal WHERE source_month = '2026-09'"
SQL_RUIM = "SELECT count(*) AS total FROM gold.fct_od_mensal"

PARTICOES = {
    "dim_zona": [],
    "dim_operadora": [],
    "dim_faixa_espera": [],
    "dim_tempo_hora": [],
    "dim_mes": [],
    "dim_periodo_espera": [],
    "fct_demanda_zona_hora": ["source_month"],
    "fct_espera_histograma": ["source_month"],
    "fct_od_diario": ["source_month"],
    "fct_od_mensal": ["source_month"],
}

CONTEXTO = "DICIONARIO DE DADOS (de mentira, so para o teste)\n" + "x" * 200

# O SQL NORMALIZADO do SQL_BOM. Derivado do validador, nunca escrito à mão: o que o agente
# guarda e manda para a AWS é a árvore impressa de volta (o `count` sai `COUNT`), e um esperado
# digitado aqui viraria uma segunda definição de normalização, livre para divergir da primeira.
SQL_BOM_NORMALIZADO = validador.validar(SQL_BOM, PARTICOES).sql_normalizado


# ---------------------------------------------------------------------------
# Os dublês
# ---------------------------------------------------------------------------


class Bloco:
    def __init__(self, texto: str, tipo: str = "text") -> None:
        self.text = texto
        self.type = tipo


class Uso:
    def __init__(self, entrada=10, escrita=0, leitura=6700, saida=120) -> None:
        self.input_tokens = entrada
        self.cache_creation_input_tokens = escrita
        self.cache_read_input_tokens = leitura
        self.output_tokens = saida


class RespostaFalsa:
    def __init__(self, blocos: list[Bloco], stop_reason: str = "end_turn", uso=None) -> None:
        self.content = blocos
        self.stop_reason = stop_reason
        self.usage = uso or Uso()


class ApiFalsa:
    """Imita `cliente.messages.create`. Devolve as respostas combinadas, uma por chamada."""

    def __init__(self, *respostas: RespostaFalsa) -> None:
        self.respostas = list(respostas)
        self.pedidos: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.pedidos.append(kwargs)
        if len(self.pedidos) > len(self.respostas):
            raise AssertionError(
                f"chamada {len(self.pedidos)} nao estava prevista: o laco gastou mais do que devia"
            )
        return self.respostas[len(self.pedidos) - 1]

    @property
    def quantas(self) -> int:
        return len(self.pedidos)

    def conteudo(self, indice: int) -> str:
        return self.pedidos[indice]["messages"][0]["content"]


def texto(conteudo: str, **uso) -> RespostaFalsa:
    return RespostaFalsa([Bloco(conteudo)], uso=Uso(**uso) if uso else None)


def resultado_falso(
    colunas=("total",), linhas=(("42",),), truncado=False, bytes_varridos=2048
) -> athena.Resultado:
    return athena.Resultado(
        colunas=colunas,
        linhas=linhas,
        bytes_varridos=bytes_varridos,
        milissegundos=800,
        id_execucao="exec-teste",
        truncado=truncado,
    )


class AthenaEspiao:
    """Substitui `athena.executar`. Guarda o Veredito recebido; pode levantar em vez de responder."""

    def __init__(self, resultado=None, erro: Exception | None = None) -> None:
        self.resultado = resultado if resultado is not None else resultado_falso()
        self.erro = erro
        self.vereditos: list = []

    def __call__(self, veredito, cliente, ambiente="prod"):
        self.vereditos.append(veredito)
        if self.erro:
            raise self.erro
        return self.resultado


@pytest.fixture
def espiao(monkeypatch) -> AthenaEspiao:
    espiao = AthenaEspiao()
    monkeypatch.setattr(agente.athena, "executar", espiao)
    return espiao


def perguntar(api, **extra):
    return agente.perguntar(
        pergunta="Quantas corridas em setembro de 2026?",
        cliente_api=api,
        cliente_athena=object(),  # nunca usado: quem fala com a AWS é o athena.executar, dublado
        contexto_texto=CONTEXTO,
        particoes=PARTICOES,
        **extra,
    )


# ---------------------------------------------------------------------------
# O caminho feliz
# ---------------------------------------------------------------------------


def test_caminho_feliz_gasta_duas_chamadas(espiao):
    api = ApiFalsa(texto(SQL_BOM), texto("Setembro de 2026 teve 42 corridas."))
    resposta = perguntar(api)

    assert resposta.ok and bool(resposta) is True
    assert resposta.situacao == "ok"
    assert resposta.texto == "Setembro de 2026 teve 42 corridas."
    assert resposta.sql == SQL_BOM_NORMALIZADO
    assert resposta.tentativas_de_sql == 1
    assert api.quantas == 2
    assert resposta.gasto.chamadas == 2


def test_a_primeira_mensagem_pede_a_tarefa_1_e_a_segunda_a_tarefa_2(espiao):
    api = ApiFalsa(texto(SQL_BOM), texto("resposta"))
    perguntar(api)

    assert api.conteudo(0).startswith("TAREFA 1")
    assert api.conteudo(1).startswith("TAREFA 2")


def test_o_system_sai_identico_nas_duas_chamadas(espiao):
    """A FRONTEIRA DO CACHE, byte a byte. Um byte diferente aqui = chamada 2 reescreve o cache."""
    api = ApiFalsa(texto(SQL_BOM), texto("resposta"))
    perguntar(api)

    assert api.pedidos[0]["system"] == api.pedidos[1]["system"]
    assert api.pedidos[0]["system"][-1]["cache_control"] == {"type": "ephemeral"}


def test_as_duas_chamadas_usam_o_mesmo_modelo_e_esforco(espiao):
    """Cache é por modelo E por esforço: variar entre as chamadas jogaria o prefixo fora."""
    api = ApiFalsa(texto(SQL_BOM), texto("resposta"))
    perguntar(api)

    for pedido in api.pedidos:
        assert pedido["model"] == config.MODELO
        assert pedido["output_config"] == {"effort": config.ESFORCO}
        assert pedido["max_tokens"] == config.MAX_TOKENS


def test_o_sql_vai_ao_athena_dentro_de_um_veredito_aprovado(espiao):
    api = ApiFalsa(texto(SQL_BOM), texto("resposta"))
    perguntar(api)

    assert len(espiao.vereditos) == 1
    assert espiao.vereditos[0].ok is True


def test_o_sql_mostrado_e_o_mesmo_que_o_athena_executou(espiao):
    """O normalizado, sem ponto e vírgula. Duas cópias da mesma verdade um dia divergem."""
    api = ApiFalsa(texto(SQL_BOM + ";"), texto("resposta"))
    resposta = perguntar(api)

    assert not resposta.sql.endswith(";")
    assert resposta.sql == espiao.vereditos[0].sql_normalizado
    assert resposta.sql in api.conteudo(1)


def test_o_resultado_do_athena_chega_na_resposta(espiao):
    espiao.resultado = resultado_falso(bytes_varridos=168_558_592)
    api = ApiFalsa(texto(SQL_BOM), texto("resposta"))
    resposta = perguntar(api)

    assert resposta.bytes_varridos == 168_558_592
    assert resposta.resultado is not None
    assert "total\n42\n" in api.conteudo(1), "o CSV vai inteiro na chamada 2"


# ---------------------------------------------------------------------------
# A única segunda chance (decisão D2)
# ---------------------------------------------------------------------------


def test_barrado_uma_vez_ganha_uma_correcao_e_segue(espiao):
    api = ApiFalsa(texto(SQL_RUIM), texto(SQL_BOM), texto("Foram 42 corridas."))
    resposta = perguntar(api)

    assert resposta.ok
    assert resposta.tentativas_de_sql == 2
    assert api.quantas == 3, "o pior caso de uma pergunta que dá certo"


def test_a_correcao_leva_o_motivo_do_validador_em_portugues(espiao):
    api = ApiFalsa(texto(SQL_RUIM), texto(SQL_BOM), texto("ok"))
    perguntar(api)

    segunda = api.conteudo(1)
    assert "REPROVADA" in segunda
    assert SQL_RUIM in segunda
    assert "source_month" in segunda, "o motivo tem de dizer a coluna que falta"


def test_barrado_duas_vezes_para_e_nao_chama_o_athena(espiao):
    api = ApiFalsa(texto(SQL_RUIM), texto(SQL_RUIM))
    resposta = perguntar(api)

    assert resposta.situacao == "barrado"
    assert resposta.ok is False
    assert resposta.motivo.startswith("R4"), "a resposta diz QUAL regra barrou"
    assert api.quantas == 2, "nao existe terceira tentativa"
    assert espiao.vereditos == [], "SQL barrado nunca chega na AWS"


def test_sql_que_nem_parseia_tambem_gasta_so_duas_chamadas(espiao):
    api = ApiFalsa(texto("isto nao e sql"), texto("isto tambem nao e"))
    resposta = perguntar(api)

    assert resposta.situacao == "barrado"
    assert api.quantas == 2


# ---------------------------------------------------------------------------
# As saídas sem resposta, e o que cada uma custa
# ---------------------------------------------------------------------------


def test_nao_respondivel_gasta_uma_chamada_so(espiao):
    """O modelo já respondeu em português. Pagar a chamada 2 seria pagar duas vezes pela frase."""
    api = ApiFalsa(texto("NAO_RESPONDIVEL: nao ha dado de cancelamento nas 10 tabelas"))
    resposta = perguntar(api)

    assert resposta.situacao == "nao_respondivel"
    assert resposta.texto == "nao ha dado de cancelamento nas 10 tabelas"
    assert resposta.sql == ""
    assert api.quantas == 1
    assert espiao.vereditos == []


def test_conceito_gasta_uma_chamada_e_nao_toca_no_dado(espiao):
    """TAREFA 3: a pergunta mais barata que o agente atende — 1 chamada, 0 byte varrido.

    Três coisas provadas de uma vez, e as três são o desenho da TAREFA 3:
      - UMA chamada paga (a resposta sai do prefixo que já está cacheado);
      - o validador NÃO roda, porque não existe SQL para validar;
      - o Athena NÃO é chamado (`espiao.vereditos == []`), logo o dado não é tocado.
    """
    api = ApiFalsa(
        texto("CONCEITO: take rate e a razao entre o que a plataforma retem e a tarifa.")
    )
    resposta = perguntar(api)

    assert resposta.situacao == "conceito"
    assert resposta.texto == (
        "take rate e a razao entre o que a plataforma retem e a tarifa."
    ), "o marcador CONCEITO sai do texto, como o NAO_RESPONDIVEL ja fazia"
    assert resposta.sql == "", "pergunta de conceito nao produz SQL"
    assert api.quantas == 1
    assert espiao.vereditos == [], "o Athena nao pode ser chamado numa pergunta de conceito"
    assert resposta.bytes_varridos == 0


def test_conceito_nao_e_situacao_ok(espiao):
    """POR QUE "conceito" É UMA SITUAÇÃO PRÓPRIA, E NÃO "ok" COM UM TEXTO DIFERENTE.

    O avaliador precisa distinguir as duas sem ler o texto da resposta: uma pergunta que pedia
    NÚMERO e voltou como conceito é erro (ele deveria ter consultado o dado), e uma pergunta de
    conceito que voltou como "ok" também é erro (ele foi buscar número que ninguém pediu). Com uma
    situação só, os dois casos ficariam indistinguíveis de um acerto.
    """
    api = ApiFalsa(texto("CONCEITO: receita por milha e tarifa dividida por milha rodada."))
    resposta = perguntar(api)

    assert resposta.situacao == "conceito"
    assert resposta.ok is False and bool(resposta) is False
    assert resposta.resultado is None


def test_conceito_aceita_o_marcador_sem_dois_pontos(espiao):
    """`lstrip(": ")` também cobre "CONCEITO take rate é...", que o modelo às vezes escreve."""
    api = ApiFalsa(texto("CONCEITO take rate e a razao das somas."))
    resposta = perguntar(api)

    assert resposta.situacao == "conceito"
    assert resposta.texto == "take rate e a razao das somas."


def test_erro_no_athena_nao_paga_a_chamada_2(espiao):
    """Pagar $0,02 para o modelo escrever 'deu erro' é gasto sem nada em troca."""
    espiao.erro = athena.ErroDoAthena(
        estado="FAILED", motivo="Bytes scanned limit was exceeded", id_execucao="exec-1"
    )
    api = ApiFalsa(texto(SQL_BOM))
    resposta = perguntar(api)

    assert resposta.situacao == "erro_no_athena"
    assert "Bytes scanned limit" in resposta.motivo, "o motivo da AWS chega inteiro a quem lê"
    assert resposta.sql == SQL_BOM_NORMALIZADO, "o SQL que falhou fica guardado, para arrumar"
    assert api.quantas == 1


def test_resposta_cortada_pelo_max_tokens_nao_vira_sql(espiao):
    """SQL cortado pode ser SQL válido com sentido DIFERENTE. Nunca executar."""
    api = ApiFalsa(RespostaFalsa([Bloco(SQL_BOM[:40])], stop_reason="max_tokens"))
    with pytest.raises(agente.RespostaInutilizavel, match="max_tokens"):
        perguntar(api)
    assert espiao.vereditos == []


def test_recusa_do_modelo_nao_segue_adiante(espiao):
    api = ApiFalsa(RespostaFalsa([Bloco("")], stop_reason="refusal"))
    with pytest.raises(agente.RespostaInutilizavel, match="refusal"):
        perguntar(api)


# ---------------------------------------------------------------------------
# Ler a resposta do modelo
# ---------------------------------------------------------------------------


def test_cerca_de_markdown_e_retirada(espiao):
    api = ApiFalsa(texto(f"```sql\n{SQL_BOM}\n```"), texto("ok"))
    resposta = perguntar(api)

    assert resposta.ok
    assert resposta.sql == SQL_BOM_NORMALIZADO


def test_bloco_de_raciocinio_nao_entra_no_sql(espiao):
    """Com esforço de raciocínio vêm blocos de pensamento: contam no custo, não são a resposta."""
    bruta = RespostaFalsa([Bloco("deixa eu pensar...", tipo="thinking"), Bloco(SQL_BOM)])
    api = ApiFalsa(bruta, texto("ok"))
    resposta = perguntar(api)

    assert resposta.sql == SQL_BOM_NORMALIZADO


def test_resultado_truncado_avisa_o_modelo(espiao):
    espiao.resultado = resultado_falso(truncado=True, linhas=tuple((str(i),) for i in range(300)))
    api = ApiFalsa(texto(SQL_BOM), texto("ok"))
    perguntar(api)

    segunda = api.conteudo(1)
    assert "CORTADO" in segunda
    assert segunda.index("CORTADO") < segunda.index("total"), "o aviso vem ANTES do CSV"


def test_resultado_inteiro_nao_avisa_nada(espiao):
    api = ApiFalsa(texto(SQL_BOM), texto("ok"))
    perguntar(api)
    assert "CORTADO" not in api.conteudo(1)


# ---------------------------------------------------------------------------
# A conta
# ---------------------------------------------------------------------------


def test_gasto_soma_as_chamadas(espiao):
    api = ApiFalsa(
        texto(SQL_BOM, entrada=20, escrita=6700, leitura=0, saida=100),
        texto("ok", entrada=4100, escrita=0, leitura=6700, saida=60),
    )
    resposta = perguntar(api)

    assert resposta.gasto.escrita_cache == 6700
    assert resposta.gasto.leitura_cache == 6700
    assert resposta.gasto.entrada == 4120
    assert resposta.gasto.saida == 160


def test_dolares_usa_os_quatro_precos():
    """Cada ponta tem preço próprio: entrada, escrita de cache, leitura de cache e saída."""
    gasto = agente.Gasto(entrada=1_000_000, escrita_cache=0, leitura_cache=0, saida=0)
    assert gasto.dolares == pytest.approx(config.PRECO["entrada"])

    leitura = agente.Gasto(leitura_cache=1_000_000)
    assert leitura.dolares == pytest.approx(config.PRECO["leitura_cache"])
    assert leitura.dolares * 20 == pytest.approx(gasto.dolares), "leitura = 1/20 da entrada"


def test_entrada_de_verdade_e_a_soma_das_tres():
    """A pegadinha de 26/11: `input_tokens` é só o RESTO não cacheado."""
    gasto = agente.Gasto(entrada=20, escrita_cache=0, leitura_cache=6700)
    assert gasto.entrada == 20
    assert gasto.tokens_de_entrada == 6720


def test_gasto_de_aceita_campo_de_cache_vindo_nulo():
    class UsoMagro:
        input_tokens = 100
        cache_creation_input_tokens = None
        cache_read_input_tokens = None
        output_tokens = 50

    gasto = agente.gasto_de(UsoMagro())
    assert gasto.tokens_de_entrada == 100
    assert gasto.chamadas == 1


def test_o_pior_caso_de_uma_pergunta_sao_tres_chamadas(espiao):
    """O teto da decisão D2, escrito como teste: sem ele, o custo por pergunta não tem teto."""
    api = ApiFalsa(texto(SQL_RUIM), texto(SQL_BOM), texto("ok"))
    perguntar(api)
    assert api.quantas == 3

    # E o pior caso de uma que NÃO dá certo são duas.
    api_barrada = ApiFalsa(texto(SQL_RUIM), texto(SQL_RUIM))
    perguntar(api_barrada)
    assert api_barrada.quantas == 2


# ---------------------------------------------------------------------------
# Ambiente
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ambiente,banco", [("prod", "gold"), ("dev", "dev_gold")])
def test_o_banco_do_ambiente_aparece_na_instrucao(espiao, ambiente: str, banco: str):
    sql = SQL_BOM.replace("gold.", f"{banco}.")
    api = ApiFalsa(texto(sql), texto("ok"))
    resposta = perguntar(api, ambiente=ambiente)

    assert resposta.ok, f"o validador do ambiente {ambiente} tem de aceitar {banco}"
    assert f"`{banco}`" in api.pedidos[0]["system"][0]["text"]


def _modulos_do_agente() -> list[Path]:
    """Os .py de include/llm/. A guarda vale para o pacote inteiro, não só para este módulo."""
    return sorted(Path(agente.__file__).parent.glob("*.py"))


def test_nenhum_modulo_do_agente_importa_airflow():
    """ADR 0024: dois consumidores, o Streamlit (Mac, sem Airflow) e a DAG (contêiner).

    Esta guarda é o que mantém o ADR 0024 verdadeiro. Sem ela, um `from airflow...` conveniente
    entra num commit qualquer e só é descoberto quando o app não abre no Mac — ou quando metade
    dos testes para de rodar.
    """
    for caminho in _modulos_do_agente():
        fonte = caminho.read_text(encoding="utf-8")
        codigo = "\n".join(linha for linha in fonte.splitlines() if not linha.lstrip().startswith("#"))
        assert "import airflow" not in codigo, f"{caminho.name} passou a exigir Airflow"
        assert "from airflow" not in codigo, f"{caminho.name} passou a exigir Airflow"


@pytest.mark.parametrize("biblioteca", ["boto3", "anthropic", "awswrangler"])
def test_biblioteca_de_nuvem_nao_e_importada_no_topo(biblioteca: str):
    """Import de nuvem no topo impediria importar o módulo numa máquina sem ela.

    É o que permite rodar todos estes testes sem boto3 e sem o SDK da Anthropic instalados. Quando
    a biblioteca é mesmo necessária (`athena.sessao_de_perfil`), o import vai DENTRO da função.
    """
    for caminho in _modulos_do_agente():
        for numero, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), start=1):
            if linha.startswith((f"import {biblioteca}", f"from {biblioteca}")):
                pytest.fail(f"{caminho.name}:{numero} importa {biblioteca} no topo do módulo")


def test_o_contexto_nao_e_montado_dentro_do_laco():
    """Montar aqui faria I/O por pergunta e, pior, poderia variar o prefixo entre duas perguntas."""
    fonte = Path(agente.__file__).read_text(encoding="utf-8")
    assert "contexto.montar" not in fonte
    assert "ler_particoes" not in fonte
    assert prompt.sistema is not None  # sanidade: o laço usa o prompt, não monta texto sozinho
