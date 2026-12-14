"""Executa no Athena o SELECT que o validador APROVOU, e devolve linhas, CSV e bytes varridos.

POR QUE ESTE MÓDULO NÃO REUSA O include/ml/dados.py
Aquele módulo é bom no que faz, e nada do que ele faz serve aqui. Ele carrega três modos de leitura
do awswrangler, e dois deles o agente nunca pode usar: o `ctas` CRIA tabela no banco da consulta —
que em produção é a `gold` — e o `unload` GRAVA Parquet no S3. Um módulo onde a opção perigosa
existe é um módulo onde um dia alguém passa o parâmetro errado.

Aqui o awswrangler nem entra. São cinco chamadas de boto3, que são exatamente as cinco ações de
Athena que o papel `RideshareAgenteGold` tem (infra/terraform/iam_agente.tf):

    StartQueryExecution -> GetQueryExecution (em laço) -> GetQueryResults
    StopQueryExecution  -> só no timeout
    GetWorkGroup        -> não usado aqui; fica para diagnóstico

E vale notar o que esse papel NÃO tem: `glue:CreateTable`. O `ctas_approach=False` do plano deixou
de ser uma convenção que eu preciso lembrar de respeitar — a identidade do agente não consegue
criar tabela nem se o código pedir. Camada 1 do guardrail, antes de qualquer linha de Python.

A ASSINATURA É PARTE DO GUARDRAIL
`executar` não aceita `str`. Aceita um `Veredito` aprovado, que só o `validador.validar` sabe
produzir. Não é capricho de tipagem: é a diferença entre "o código deve validar antes de executar"
e "o código não tem como executar sem validar". Comentário não impede ninguém; assinatura impede.

Ponte com o Power BI: é a mesma ideia do papel `RideshareLeituraGold` que o seu relatório usa. O
relatório não "escolhe" não escrever na Gold — ele não tem permissão para escrever. A diferença é
que aqui a mesma lógica foi aplicada duas vezes, no IAM e na função.

POR QUE TEM TETO DE LINHAS, se o validador já cobra LIMIT
Porque a regra R5 só cobra `LIMIT` em consulta de DETALHE. Uma consulta COM agregação passa sem
`LIMIT`, e `group by zona_id, hora` devolve milhares de linhas — todas viram entrada nova no
prompt da chamada 2, a preço cheio. O `LIMIT` protege a chamada 2 das consultas de detalhe; o teto
daqui protege das agregadas. Ver `config.TETO_LINHAS`.
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass
from typing import Any, Iterator, Sequence

from include.llm import config
from include.llm.validador import Veredito

# Estados finais de uma execução no Athena, conferidos na documentação oficial em 29/11/2026.
# QUEUED e RUNNING são os dois estados em que ainda se espera.
SUCESSO = "SUCCEEDED"
FALHA = "FAILED"
CANCELADA = "CANCELLED"
ESTADOS_FINAIS = (SUCESSO, FALHA, CANCELADA)


class ErroDoAthena(RuntimeError):
    """A consulta foi aceita pelo validador, mas não terminou bem no Athena.

    Carrega o estado e o motivo que a própria AWS deu, em vez de uma mensagem minha: é esse texto
    que distingue "estourou o teto de 1 GiB do workgroup" (camada 2 agindo) de "coluna não existe"
    (contexto desatualizado) de "AccessDenied" (camada 1 agindo). Três causas diferentes que, com
    uma mensagem genérica, virariam o mesmo "deu erro".
    """

    def __init__(self, estado: str, motivo: str, id_execucao: str) -> None:
        super().__init__(f"consulta {id_execucao} terminou em {estado}: {motivo}")
        self.estado = estado
        self.motivo = motivo
        self.id_execucao = id_execucao


@dataclass(frozen=True)
class Resultado:
    """O que voltou do Athena, já pronto para virar mensagem da chamada 2.

    `frozen=True` pelo mesmo motivo do `Veredito`: o resultado de uma consulta é um fato registrado,
    não um rascunho para alguém ajustar depois.
    """

    colunas: tuple[str, ...]
    linhas: tuple[tuple[str | None, ...], ...]
    bytes_varridos: int
    milissegundos: int
    id_execucao: str
    # True quando o Athena tinha MAIS linhas do que o config.TETO_LINHAS deixou trazer. Vai escrito
    # na mensagem do modelo: ele precisa saber que vê uma amostra, para não falar como se fosse o
    # total. Resposta confiante sobre dado truncado é o pior defeito possível num agente de dados.
    truncado: bool = False

    def __len__(self) -> int:
        return len(self.linhas)

    @property
    def megabytes_varridos(self) -> float:
        """Os bytes em MB. O teto do workgroup é 1 GiB = 1024 MB — é essa a escala que interessa."""
        return self.bytes_varridos / (1024 * 1024)

    @property
    def csv(self) -> str:
        """O resultado em CSV com cabeçalho, do jeito que vai para o prompt.

        Usa o módulo `csv` da biblioteca padrão, e não um `",".join(...)`: nome de zona com vírgula
        ("Bay Ridge, Brooklyn" existe na dim_zona) quebraria o alinhamento das colunas e o modelo
        leria o número da coluna errada. CSV é formato com regra de escape, não texto com vírgulas.
        """
        return para_csv(self.colunas, self.linhas)


def para_csv(colunas: Sequence[str], linhas: Sequence[Sequence[str | None]]) -> str:
    """Cabeçalho + linhas em CSV. Separado do `Resultado` para poder ser testado sozinho."""
    buffer = io.StringIO()
    # lineterminator explícito: o padrão do módulo é "\r\n" (regra do RFC), e o \r viraria token
    # pago em toda linha do prompt, sem acrescentar nada.
    escritor = csv.writer(buffer, lineterminator="\n")
    escritor.writerow(colunas)
    for linha in linhas:
        escritor.writerow(["" if v is None else v for v in linha])
    return buffer.getvalue()


def sessao_de_perfil(perfil: str | None = None):
    """Sessão boto3 do perfil do agente (o padrão é config.PERFIL_AWS).

    O import de boto3 é feito AQUI DENTRO, de propósito, igual ao include/ml/dados.py: assim este
    módulo pode ser importado numa máquina ou num contêiner sem boto3 instalado, o que é o que
    permite testar todo o formato do resultado sem nada da AWS por perto.
    """
    import boto3

    return boto3.Session(profile_name=perfil or config.PERFIL_AWS)


def executar(
    veredito: Veredito,
    cliente: Any,
    ambiente: str = "prod",
    espera_maxima: float = 120.0,
) -> Resultado:
    """Roda no Athena o SQL que o validador aprovou e devolve o `Resultado`.

    `cliente` é um cliente boto3 de "athena" (`sessao.client("athena")`). Recebido pronto, e não
    criado aqui, por dois motivos: no teste entra um cliente de mentira, e em produção a sessão tem
    de ser criada DENTRO da task do Airflow, para cada task ganhar a sua credencial de 1 hora.

    Levanta ValueError se o `Veredito` não estiver aprovado — nunca executa o que foi barrado.
    """
    if not isinstance(veredito, Veredito):
        raise TypeError(
            "executar() recebe o Veredito do validador, não uma string de SQL. "
            "Chame validador.validar(sql, particoes) primeiro."
        )
    if not veredito.ok:
        raise ValueError(
            f"SQL reprovado pela regra {veredito.regra} não é executado: {veredito.motivo}"
        )

    # O SQL que vai para a AWS é o NORMALIZADO, não o que o modelo escreveu: é ele que já teve o
    # ponto e vírgula final retirado e é ele que o validador leu de verdade. Executar o texto
    # original seria executar algo que ninguém verificou.
    id_execucao = cliente.start_query_execution(
        QueryString=veredito.sql_normalizado,
        QueryExecutionContext={"Database": config.BANCO[ambiente]},
        WorkGroup=config.WORKGROUP,
        # Nada de ResultConfiguration aqui: o workgroup tem enforce_workgroup_configuration = true,
        # então o destino e a criptografia vêm dele. Mandar outro local só daria erro — e é isso
        # que a gente quer de um guardrail: que a consulta não possa escolher onde grava.
    )["QueryExecutionId"]

    execucao = _esperar(cliente, id_execucao, espera_maxima)
    estatisticas = execucao.get("Statistics") or {}

    colunas, linhas, truncado = _ler_resultado(cliente, id_execucao)
    return Resultado(
        colunas=colunas,
        linhas=linhas,
        bytes_varridos=int(estatisticas.get("DataScannedInBytes") or 0),
        milissegundos=int(estatisticas.get("TotalExecutionTimeInMillis") or 0),
        id_execucao=id_execucao,
        truncado=truncado,
    )


def _esperar(cliente: Any, id_execucao: str, espera_maxima: float) -> dict:
    """Pergunta o estado até terminar. Devolve o QueryExecution; levanta ErroDoAthena se não deu.

    A espera cresce (0,5 s, 0,75 s, ... até 2 s) em vez de ser fixa: a maioria das consultas termina
    nos primeiros segundos, e GetQueryExecution tem limite de chamadas por segundo na AWS. Perguntar
    rápido no começo e devagar depois é o padrão de quem não quer tomar throttling.

    No timeout a consulta é CANCELADA, não abandonada. Consulta abandonada continua varrendo dado e
    continua custando, mesmo que ninguém esteja mais esperando a resposta.
    """
    limite = time.monotonic() + espera_maxima
    intervalo = 0.5

    while True:
        execucao = cliente.get_query_execution(QueryExecutionId=id_execucao)["QueryExecution"]
        estado = execucao["Status"]["State"]

        if estado in ESTADOS_FINAIS:
            if estado != SUCESSO:
                raise ErroDoAthena(
                    estado=estado,
                    motivo=execucao["Status"].get("StateChangeReason", "sem motivo informado"),
                    id_execucao=id_execucao,
                )
            return execucao

        if time.monotonic() >= limite:
            cliente.stop_query_execution(QueryExecutionId=id_execucao)
            raise ErroDoAthena(
                estado="TIMEOUT",
                motivo=(
                    f"passou de {espera_maxima:.0f} s em {estado} e foi cancelada. "
                    "Consulta assim costuma ser varredura grande: confira o filtro de partição."
                ),
                id_execucao=id_execucao,
            )

        time.sleep(intervalo)
        intervalo = min(intervalo * 1.5, 2.0)


def _ler_resultado(
    cliente: Any, id_execucao: str
) -> tuple[tuple[str, ...], tuple[tuple[str | None, ...], ...], bool]:
    """As colunas, as linhas (até o teto) e se sobrou linha para trás."""
    paginas = _paginas(cliente, id_execucao)

    primeira = next(paginas, None)
    if primeira is None:  # pragma: no cover - a API sempre devolve ao menos uma página
        return (), (), False

    colunas = tuple(
        c["Name"] for c in primeira["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]
    )

    linhas: list[tuple[str | None, ...]] = []
    truncado = False
    primeira_pagina = True

    for pagina in _com_a_primeira(primeira, paginas):
        cruas = [_valores(linha) for linha in pagina["ResultSet"]["Rows"]]

        # O Athena devolve o CABEÇALHO como primeira linha de dados num SELECT (comportamento da
        # API, não do SQL). Em vez de descartar a primeira linha às cegas, comparo com os nomes das
        # colunas: se um dia a API mudar, o resultado perde a linha de cabeçalho — não a primeira
        # linha de dado, que é o erro que passaria em silêncio.
        if primeira_pagina and cruas and tuple(cruas[0]) == colunas:
            cruas = cruas[1:]
        primeira_pagina = False

        for linha in cruas:
            if len(linhas) >= config.TETO_LINHAS:
                truncado = True
                return colunas, tuple(linhas), truncado
            linhas.append(linha)

    return colunas, tuple(linhas), truncado


def _com_a_primeira(primeira: dict, resto: Iterator[dict]) -> Iterator[dict]:
    """Devolve a página já consumida e depois as outras. Só para não ler o metadata duas vezes."""
    yield primeira
    yield from resto


def _paginas(cliente: Any, id_execucao: str) -> Iterator[dict]:
    """Percorre as páginas de GetQueryResults à mão.

    À mão, e não com o paginator do boto3, porque o cliente de mentira dos testes teria de implementar
    `get_paginator` — e aí o teste passaria a exercitar a imitação do boto3 em vez do meu código.
    """
    token: str | None = None
    while True:
        pedido: dict[str, Any] = {"QueryExecutionId": id_execucao, "MaxResults": 1000}
        if token:
            pedido["NextToken"] = token
        pagina = cliente.get_query_results(**pedido)
        yield pagina

        token = pagina.get("NextToken")
        if not token:
            return


def _valores(linha: dict) -> tuple[str | None, ...]:
    """Uma linha do ResultSet em tupla de texto.

    `.get("VarCharValue")` em vez de `["VarCharValue"]`: num NULL a chave simplesmente NÃO VEM, e
    um KeyError aqui derrubaria a pergunta por causa de uma célula vazia. NULL volta como None e o
    CSV o escreve como campo vazio.

    Tudo volta como TEXTO, inclusive número: é assim que a API do Athena entrega. Não converto de
    propósito — quem lê é o modelo, que recebe texto de qualquer forma, e converter aqui criaria a
    chance de o número mostrado na resposta não ser o número que o Athena calculou.
    """
    return tuple(celula.get("VarCharValue") for celula in linha.get("Data", []))
