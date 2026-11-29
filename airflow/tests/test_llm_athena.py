"""Testes da execução no Athena, com um cliente de MENTIRA (Fase 6, passo 4).

NENHUM TESTE AQUI FALA COM A AWS. O `ClienteFalso` imita as quatro chamadas do boto3 que o módulo
usa e devolve respostas no formato exato da API. Isso é de propósito e vale mais que conveniência:

  - teste que depende de credencial não roda no contêiner, e um dia deixa de rodar em todo lugar;
  - os casos que mais importam são os que não dá para provocar de verdade sem gastar: uma consulta
    que estoura o teto de 1 GiB, uma que trava e tem de ser cancelada, uma que devolve 10 mil
    linhas. Com cliente de mentira, cada um desses é uma linha de dicionário.

O que NÃO é testado aqui, e por que: se o formato da resposta da AWS é esse mesmo. Isso não é
testável contra uma imitação — a única prova é uma chamada real, e ela vive no
scripts/fase-6/perguntar.py, que diz GASTA DINHEIRO no nome do arquivo.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from include.llm import athena, config
from include.llm.validador import Veredito

SQL_BOM = "SELECT count(*) AS total FROM gold.fct_od_mensal WHERE source_month = '2026-09'"
APROVADO = Veredito(ok=True, regra="", motivo="aprovado", sql_normalizado=SQL_BOM)


def _linha(*valores: str | None) -> dict:
    """Uma linha no formato do ResultSet. NULL é a AUSÊNCIA da chave, como a API faz de verdade."""
    return {"Data": [({} if v is None else {"VarCharValue": v}) for v in valores]}


def _pagina(colunas: list[str], linhas: list[dict], token: str | None = None) -> dict:
    pagina = {
        "ResultSet": {
            "ResultSetMetadata": {"ColumnInfo": [{"Name": c} for c in colunas]},
            "Rows": linhas,
        }
    }
    if token:
        pagina["NextToken"] = token
    return pagina


class ClienteFalso:
    """Imita o cliente boto3 de Athena. Guarda o que foi chamado, para o teste conferir."""

    def __init__(
        self,
        estados: list[str] | None = None,
        paginas: list[dict] | None = None,
        motivo: str = "",
        bytes_varridos: int = 1234,
        ms: int = 4321,
    ) -> None:
        self.estados = estados or ["SUCCEEDED"]
        self.paginas = paginas or [_pagina(["total"], [_linha("total"), _linha("42")])]
        self.motivo = motivo
        self.bytes_varridos = bytes_varridos
        self.ms = ms

        self.pedidos_de_inicio: list[dict] = []
        self.consultas_de_estado = 0
        self.pedidos_de_resultado: list[dict] = []
        self.cancelamentos: list[str] = []

    def start_query_execution(self, **kwargs):
        self.pedidos_de_inicio.append(kwargs)
        return {"QueryExecutionId": "exec-1"}

    def get_query_execution(self, QueryExecutionId: str):
        # Avança um estado por chamada, e repete o último quando a lista acaba: é assim que o teste
        # de timeout consegue "ficar em RUNNING para sempre" sem lista infinita.
        indice = min(self.consultas_de_estado, len(self.estados) - 1)
        self.consultas_de_estado += 1
        estado = self.estados[indice]
        return {
            "QueryExecution": {
                "Status": {"State": estado, "StateChangeReason": self.motivo},
                "Statistics": {
                    "DataScannedInBytes": self.bytes_varridos,
                    "TotalExecutionTimeInMillis": self.ms,
                },
            }
        }

    def get_query_results(self, **kwargs):
        self.pedidos_de_resultado.append(kwargs)
        return self.paginas[len(self.pedidos_de_resultado) - 1]

    def stop_query_execution(self, QueryExecutionId: str):
        self.cancelamentos.append(QueryExecutionId)
        return {}


# ---------------------------------------------------------------------------
# A assinatura como guardrail: o que NÃO pode chegar ao Athena
# ---------------------------------------------------------------------------


def test_sql_em_texto_cru_nao_executa():
    """A função não aceita string. É a camada 3 virando impossibilidade, não recomendação."""
    cliente = ClienteFalso()
    with pytest.raises(TypeError, match="Veredito"):
        athena.executar(SQL_BOM, cliente)  # type: ignore[arg-type]
    assert cliente.pedidos_de_inicio == [], "nem chegou a chamar a AWS"


def test_veredito_reprovado_nao_executa():
    cliente = ClienteFalso()
    barrado = Veredito(ok=False, regra="R4", motivo="falta filtro de particao", sql_normalizado="x")
    with pytest.raises(ValueError, match="R4"):
        athena.executar(barrado, cliente)
    assert cliente.pedidos_de_inicio == []


def test_o_motivo_do_veredito_aparece_no_erro():
    """Quem lê o log precisa saber QUAL regra barrou, não só que barrou."""
    cliente = ClienteFalso()
    barrado = Veredito(ok=False, regra="R3", motivo="tabela silver.corridas fora do nucleo")
    with pytest.raises(ValueError, match="silver.corridas"):
        athena.executar(barrado, cliente)


# ---------------------------------------------------------------------------
# O pedido que sai: workgroup, banco e SQL normalizado
# ---------------------------------------------------------------------------


def test_o_pedido_vai_no_workgroup_do_agente():
    cliente = ClienteFalso()
    athena.executar(APROVADO, cliente)
    assert cliente.pedidos_de_inicio[0]["WorkGroup"] == config.WORKGROUP == "rideshare-agente"


@pytest.mark.parametrize("ambiente,banco", [("prod", "gold"), ("dev", "dev_gold")])
def test_o_banco_vem_do_ambiente(ambiente: str, banco: str):
    cliente = ClienteFalso()
    athena.executar(APROVADO, cliente, ambiente=ambiente)
    contexto = cliente.pedidos_de_inicio[0]["QueryExecutionContext"]
    assert contexto == {"Database": banco}


def test_o_que_roda_e_o_sql_normalizado_nao_o_original():
    """O validador leu o normalizado. Executar outro texto seria executar o que ninguém verificou."""
    cliente = ClienteFalso()
    veredito = Veredito(ok=True, regra="", motivo="", sql_normalizado="SELECT 1")
    athena.executar(veredito, cliente)
    assert cliente.pedidos_de_inicio[0]["QueryString"] == "SELECT 1"


def test_o_pedido_nao_escolhe_onde_grava_o_resultado():
    """O workgroup tem enforce_workgroup_configuration = true: o destino não é da consulta."""
    cliente = ClienteFalso()
    athena.executar(APROVADO, cliente)
    assert "ResultConfiguration" not in cliente.pedidos_de_inicio[0]


# ---------------------------------------------------------------------------
# O resultado que volta
# ---------------------------------------------------------------------------


def test_resultado_traz_colunas_linhas_bytes_e_tempo():
    cliente = ClienteFalso(bytes_varridos=168_558_592, ms=3_200)
    resultado = athena.executar(APROVADO, cliente)

    assert resultado.colunas == ("total",)
    assert resultado.linhas == (("42",),)
    assert len(resultado) == 1
    assert resultado.bytes_varridos == 168_558_592
    assert round(resultado.megabytes_varridos, 1) == 160.8  # os 160,8 MB medidos em 23/11
    assert resultado.milissegundos == 3_200
    assert resultado.id_execucao == "exec-1"
    assert resultado.truncado is False


def test_o_cabecalho_que_a_api_devolve_nao_entra_como_linha_de_dado():
    """O Athena repete os nomes das colunas na 1a linha do SELECT. Contar isso como dado daria 2."""
    paginas = [_pagina(["mes", "corridas"], [_linha("mes", "corridas"), _linha("2026-09", "10")])]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=paginas))
    assert resultado.linhas == (("2026-09", "10"),)


def test_primeira_linha_igual_ao_cabecalho_por_coincidencia_e_preservada_nas_outras_paginas():
    """A remoção vale só na 1a página: numa página seguinte, essa linha é dado de verdade."""
    paginas = [
        _pagina(["valor"], [_linha("valor"), _linha("1")], token="t1"),
        _pagina(["valor"], [_linha("valor")]),
    ]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=paginas))
    assert resultado.linhas == (("1",), ("valor",))


def test_nulo_volta_como_none_e_sai_vazio_no_csv():
    """No ResultSet, NULL é a chave VarCharValue AUSENTE — não string vazia."""
    paginas = [_pagina(["zona", "espera"], [_linha("zona", "espera"), _linha("Astoria", None)])]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=paginas))
    assert resultado.linhas == (("Astoria", None),)
    assert resultado.csv == "zona,espera\nAstoria,\n"


def test_varias_paginas_sao_juntadas_na_ordem():
    paginas = [
        _pagina(["n"], [_linha("n"), _linha("1")], token="t1"),
        _pagina(["n"], [_linha("2")], token="t2"),
        _pagina(["n"], [_linha("3")]),
    ]
    cliente = ClienteFalso(paginas=paginas)
    resultado = athena.executar(APROVADO, cliente)

    assert resultado.linhas == (("1",), ("2",), ("3",))
    assert cliente.pedidos_de_resultado[1]["NextToken"] == "t1"
    assert "NextToken" not in cliente.pedidos_de_resultado[0]


# ---------------------------------------------------------------------------
# O CSV: formato, e por que não é um join de vírgulas
# ---------------------------------------------------------------------------


def test_csv_tem_cabecalho_e_quebra_de_linha_unix():
    resultado = athena.executar(APROVADO, ClienteFalso())
    assert resultado.csv == "total\n42\n"
    assert "\r" not in resultado.csv, "o \\r do RFC seria token pago em toda linha, sem utilidade"


def test_valor_com_virgula_sai_entre_aspas():
    """A dim_zona tem nomes com vírgula. Sem escape, o modelo leria o número da coluna errada."""
    linhas = [("Bay Ridge, Brooklyn", "10")]
    assert athena.para_csv(["zona", "n"], linhas) == 'zona,n\n"Bay Ridge, Brooklyn",10\n'


def test_valor_com_aspas_e_escapado():
    assert athena.para_csv(["t"], [['ele disse "oi"']]) == 't\n"ele disse ""oi"""\n'


def test_csv_de_resultado_vazio_tem_so_o_cabecalho():
    """Consulta sem linha nenhuma não é erro: a instrução manda o modelo dizer que não há dado."""
    paginas = [_pagina(["total"], [_linha("total")])]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=paginas))
    assert len(resultado) == 0
    assert resultado.csv == "total\n"


# ---------------------------------------------------------------------------
# O teto de linhas: o buraco que a regra R5 não fecha
# ---------------------------------------------------------------------------


def test_resultado_acima_do_teto_e_cortado_e_marcado_como_truncado():
    muitas = [_linha("n")] + [_linha(str(i)) for i in range(config.TETO_LINHAS + 50)]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=[_pagina(["n"], muitas)]))

    assert len(resultado) == config.TETO_LINHAS
    assert resultado.truncado is True, "o modelo precisa saber que está vendo uma amostra"
    assert resultado.linhas[0] == ("0",), "corta o excedente do fim, não do começo"


def test_resultado_exatamente_no_teto_nao_e_truncado():
    """Fronteira: 300 linhas cabem; a 301a é que trunca."""
    no_teto = [_linha("n")] + [_linha(str(i)) for i in range(config.TETO_LINHAS)]
    resultado = athena.executar(APROVADO, ClienteFalso(paginas=[_pagina(["n"], no_teto)]))
    assert len(resultado) == config.TETO_LINHAS
    assert resultado.truncado is False


def test_o_teto_para_de_pedir_paginas():
    """Truncar sem parar de paginar pagaria a chamada da AWS para jogar o dado no lixo."""
    cheia = [_linha("n")] + [_linha(str(i)) for i in range(config.TETO_LINHAS + 1)]
    cliente = ClienteFalso(paginas=[_pagina(["n"], cheia, token="t1"), _pagina(["n"], [])])
    athena.executar(APROVADO, cliente)
    assert len(cliente.pedidos_de_resultado) == 1


# ---------------------------------------------------------------------------
# Quando o Athena diz não
# ---------------------------------------------------------------------------


def test_consulta_que_falha_levanta_erro_com_o_motivo_da_aws():
    cliente = ClienteFalso(
        estados=["QUEUED", "RUNNING", "FAILED"],
        motivo="Bytes scanned limit was exceeded",
    )
    with pytest.raises(athena.ErroDoAthena) as erro:
        athena.executar(APROVADO, cliente)

    assert erro.value.estado == "FAILED"
    # É este texto que distingue a camada 2 agindo de um erro de coluna. Mensagem minha no lugar
    # dele apagaria a diferença.
    assert "Bytes scanned limit" in erro.value.motivo
    assert erro.value.id_execucao == "exec-1"


def test_consulta_cancelada_tambem_levanta():
    cliente = ClienteFalso(estados=["CANCELLED"], motivo="cancelada por fora")
    with pytest.raises(athena.ErroDoAthena, match="CANCELLED"):
        athena.executar(APROVADO, cliente)


def test_falha_nao_tenta_ler_resultado():
    cliente = ClienteFalso(estados=["FAILED"], motivo="qualquer")
    with pytest.raises(athena.ErroDoAthena):
        athena.executar(APROVADO, cliente)
    assert cliente.pedidos_de_resultado == []


def test_espera_passar_por_queued_e_running_antes_de_ler(monkeypatch):
    monkeypatch.setattr(athena.time, "sleep", lambda _: None)
    cliente = ClienteFalso(estados=["QUEUED", "QUEUED", "RUNNING", "SUCCEEDED"])
    athena.executar(APROVADO, cliente)
    assert cliente.consultas_de_estado == 4


def test_timeout_cancela_a_consulta_em_vez_de_abandonar(monkeypatch):
    """Consulta abandonada continua varrendo dado e continua custando."""
    monkeypatch.setattr(athena.time, "sleep", lambda _: None)
    cliente = ClienteFalso(estados=["RUNNING"])

    with pytest.raises(athena.ErroDoAthena) as erro:
        athena.executar(APROVADO, cliente, espera_maxima=0.0)

    assert erro.value.estado == "TIMEOUT"
    assert cliente.cancelamentos == ["exec-1"], "tem de chamar stop_query_execution"
    assert cliente.pedidos_de_resultado == []


# ---------------------------------------------------------------------------
# Guardas estáticas: o que este módulo não tem o direito de fazer
# ---------------------------------------------------------------------------
# As duas guardas abaixo leem o CÓDIGO do módulo, com os docstrings retirados. Tem de ser assim:
# os docstrings explicam justamente o que não se faz aqui, então citam as palavras proibidas. Uma
# busca por texto cru acusaria a explicação e deixaria passar a linha de código.


def _codigo_sem_docstring() -> str:
    """O módulo athena.py em texto, sem docstrings e sem comentários."""
    arvore = ast.parse(Path(athena.__file__).read_text(encoding="utf-8"))
    for no in ast.walk(arvore):
        if not isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            continue
        primeiro = no.body[0] if no.body else None
        if (
            isinstance(primeiro, ast.Expr)
            and isinstance(primeiro.value, ast.Constant)
            and isinstance(primeiro.value.value, str)
        ):
            no.body = no.body[1:] or [ast.Pass()]
    # ast.unparse devolve só o código: comentário não existe na árvore.
    return ast.unparse(arvore)


def test_o_modulo_nao_conhece_ctas_nem_unload():
    """A opção perigosa não existe nem como palavra no código: o agente não pode criar tabela."""
    codigo = _codigo_sem_docstring()
    for proibida in ("ctas_approach", "unload_approach", "awswrangler", "read_sql_query"):
        assert proibida not in codigo, f"{proibida} não tem o que fazer no módulo do agente"


def test_o_modulo_nao_monta_sql_por_interpolacao():
    """Todo SQL daqui vem de um Veredito. Um f-string com SELECT abriria a porta pelo lado."""
    palavras = re.compile(r"\b(select|from|where|join|union|insert|create|drop)\b", re.I)
    arvore = ast.parse(_codigo_sem_docstring())

    for no in ast.walk(arvore):
        if not isinstance(no, ast.JoinedStr):
            continue
        texto = "".join(p.value for p in no.values if isinstance(p, ast.Constant))
        assert not palavras.search(texto), f"f-string montando SQL: {texto!r}"


def test_as_cinco_acoes_usadas_sao_as_cinco_que_o_papel_tem():
    """Guarda contra crescer para fora do iam_agente.tf.

    Se um dia este módulo chamar `get_database`, `create_table` ou `get_query_results_stream`, o
    código vai falhar em produção com AccessDenied — e o lugar de descobrir isso é aqui, não lá.
    """
    permitidas = {
        "start_query_execution",
        "get_query_execution",
        "get_query_results",
        "stop_query_execution",
        "get_work_group",
    }
    arvore = ast.parse(_codigo_sem_docstring())
    chamadas = {
        no.func.attr
        for no in ast.walk(arvore)
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
    }
    # Só as chamadas feitas no objeto `cliente` interessam; o resto é biblioteca padrão.
    no_cliente = {
        no.func.attr
        for no in ast.walk(arvore)
        if isinstance(no, ast.Call)
        and isinstance(no.func, ast.Attribute)
        and isinstance(no.func.value, ast.Name)
        and no.func.value.id == "cliente"
    }
    assert no_cliente <= permitidas, f"ação de Athena fora do papel: {no_cliente - permitidas}"
    assert chamadas, "sanidade: a árvore foi lida de verdade"
