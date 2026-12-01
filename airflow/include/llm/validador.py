"""Camada 3 do guardrail: lê o SQL que o modelo escreveu e decide passa/barra (Fase 6, passo 3).

POR QUE ESTE MÓDULO EXISTE
--------------------------
O modelo escreve SQL que *parece* certo. Em 26/11/2026, na primeira chamada real da API, ele
escreveu um take rate impecável — razão das somas, como o `cuidado` manda — e filtrou por
`hora_embarque` em vez de `source_month`. SQL válido, resposta correta, 33 meses varridos.
As outras duas camadas não pegariam isso: a identidade `RideshareAgenteGold` (camada 1) só diz
"pode ler o gold", e o teto de 1 GiB do workgroup (camada 2) só reclama DEPOIS de gastar.

Este módulo roda ANTES de qualquer execução. É o único lugar onde "caro" e "errado de um jeito que
não dá erro" podem ser barrados de graça.

PONTE COM O QUE VOCÊ JÁ CONHECE
-------------------------------
É a mesma ideia do teste `relationships` do dbt, só que apontado para o SQL em vez de para o dado:
uma regra escrita uma vez, aplicada toda vez, que falha ANTES de estragar algo. A diferença é que
aqui a regra não olha linhas — olha a árvore do comando.

Um parser transforma texto em árvore. "WHERE source_month = '2026-09'" deixa de ser 30 caracteres e
passa a ser: um nó de igualdade, com uma coluna de um lado e um literal do outro. É por isso que o
validador consegue dizer "esta consulta compara a partição com uma COLUNA, não com um valor" — coisa
que nenhuma busca por texto consegue.

O CONTRATO
----------
As 6 regras (R1 a R6) e as 52 linhas que as provam estão em docs/cenarios-validador-sql.md.
Decididas pelo Ronald em 27 e 28/11/2026. Mudar uma regra aqui obriga a mudar a tabela e o teste.

| regra | o que exige                                                      | o que ela impede |
|-------|------------------------------------------------------------------|------------------|
| R1    | nó raiz é consulta de leitura, e nada de UNION/INTERSECT/EXCEPT  | DROP, INSERT, CTAS |
| R2    | exatamente 1 comando                                             | "SELECT 1; DROP ..." |
| R3    | toda tabela real nas 10 do núcleo, com banco explícito           | silver, ml_*, inventada |
| R4    | todo FATO com predicado na partição, contra literal, em AND topo | varredura de 33 meses |
| R5    | sem agregação, exige LIMIT <= 100                                | resultado ilimitado |
| R6    | zero comentário                                                  | "-- ; DROP TABLE" |

ORDEM IMPORTA: as regras rodam da mais grosseira para a mais fina, para que a mensagem de erro seja
a mais útil. Um `DROP TABLE` tem de ser barrado por R1 ("não é consulta de leitura"), não por R4
("falta filtro de partição"), que seria verdade e inútil.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

import sqlglot
from sqlglot import exp

from include.llm import config

# Comparações que contam como filtro de partição. O que elas têm em comum: amarram a coluna a
# VALOR escrito na consulta, então o Athena sabe quais partições abrir antes de ler qualquer byte.
# `=` e `IN` dão a lista exata; `>=`, `>`, `<=`, `<` e BETWEEN dão a faixa (linha D2: faixa é
# intenção declarada, não esquecimento); LIKE entrou pela linha D4.
# Fora da lista, de propósito: `!=` (não poda nada de útil) e qualquer comparação entre duas
# colunas (linha D8 — varredura vestida de filtro).
_COMPARACOES_DE_PARTICAO = (
    exp.EQ,
    exp.GT,
    exp.GTE,
    exp.LT,
    exp.LTE,
    exp.Like,
    exp.In,
    exp.Between,
)


@dataclass(frozen=True)
class Veredito:
    """A resposta do validador: passou ou não, por qual regra, e em português.

    `motivo` vai para o log e pode voltar ao modelo numa segunda tentativa — por isso é frase, não
    código de erro. `sql_normalizado` é a árvore impressa de volta: sem comentário e sem `;` no fim,
    pronta para o Athena.
    """

    ok: bool
    regra: str
    motivo: str
    sql_normalizado: str = ""

    def __bool__(self) -> bool:
        return self.ok


_APROVADO = Veredito(ok=True, regra="", motivo="")


def validar(
    sql: str,
    particoes: Mapping[str, Iterable[str]],
    ambiente: str = "prod",
) -> Veredito:
    """Aplica R1 a R6 na ordem. Devolve no primeiro problema encontrado.

    `particoes` é o que `contexto.ler_particoes()` devolve: {tabela: [colunas de partição]}.
    É também quem diz o que é FATO — tabela com partição é fato, as 6 dimensões vêm com lista
    vazia. O validador não precisa da Glue nem da AWS: roda offline, em milissegundos.
    """
    banco = config.BANCO[ambiente]

    comandos, erro = _parsear(sql)
    if erro is not None:
        return erro

    raiz = comandos[0]

    for regra in (
        lambda: _r1_so_leitura(raiz),
        lambda: _r6_sem_comentario(raiz),
        lambda: _r3_tabelas_permitidas(raiz, banco),
        lambda: _r4_filtro_de_particao(raiz, particoes),
        lambda: _r5_limite_de_linhas(raiz),
    ):
        reprovado = regra()
        if reprovado is not None:
            return reprovado

    return Veredito(
        ok=True,
        regra="",
        motivo="",
        sql_normalizado=raiz.sql(dialect=config.DIALETO),
    )


# ---------------------------------------------------------------------------
# R2 (e o portão de entrada): virar texto em árvore, e exigir 1 comando só
# ---------------------------------------------------------------------------
def _parsear(sql: str) -> tuple[list[exp.Expression], Veredito | None]:
    """Parseia e aplica R2. Devolve (comandos, None) ou ([], veredito reprovado).

    Três peculiaridades do sqlglot, todas medidas em 28/11/2026, que esta função esconde:
      - string vazia devolve [None] — UM comando que não é nada;
      - texto que não é SQL levanta ParseError (linha A15);
      - `;` só no fim devolve 1 comando (linha A11: passa), `;` no meio devolve 2 (A10: barra).
    Por isso R2 conta comandos de verdade em vez de confiar no que vem depois do `;`.
    """
    try:
        comandos = sqlglot.parse(sql, dialect=config.DIALETO)
    except sqlglot.ParseError as erro:
        primeira_linha = str(erro).splitlines()[0]
        return [], Veredito(False, "R0", f"Não é SQL válido: {primeira_linha}")

    de_verdade = [comando for comando in comandos if comando is not None]

    if not de_verdade:
        return [], Veredito(False, "R0", "SQL vazio.")

    if len(de_verdade) > 1:
        return [], Veredito(
            False,
            "R2",
            f"São {len(de_verdade)} comandos num só pedido; o agente manda um por vez.",
        )

    return de_verdade, None


# ---------------------------------------------------------------------------
# R1: só consulta de leitura
# ---------------------------------------------------------------------------
def _r1_so_leitura(raiz: exp.Expression) -> Veredito | None:
    """O nó raiz tem de ser `exp.Query`, e não pode haver UNION/INTERSECT/EXCEPT em lugar nenhum.

    POR QUE `exp.Query` E NÃO `exp.Select` (achado da aula de 26/11/2026): `UNION` não é um nó
    Select, é Union. Travar em Select rejeitaria uma consulta de leitura legítima. `exp.Query` é
    ancestral de Select e de Union, e NÃO é ancestral de Drop, Insert, Create, Update, Delete,
    Alter nem Describe — conferido nos 9 casos do bloco A.

    O UNION é barrado à parte, por DECISÃO (linha A2), não por limitação do parser: o agente não
    precisa dele, e lista branca curta é lista branca que se consegue defender. Procuramos
    `exp.SetOperation`, que cobre UNION, INTERSECT e EXCEPT de uma vez.
    """
    if not isinstance(raiz, exp.Query):
        return Veredito(
            False,
            "R1",
            f"É um comando {type(raiz).__name__.upper()}, não uma consulta de leitura. "
            "O agente só faz SELECT.",
        )

    if raiz.find(exp.SetOperation) is not None:
        return Veredito(
            False,
            "R1",
            "UNION, INTERSECT e EXCEPT não são permitidos; reescreva como um SELECT só.",
        )

    return None


# ---------------------------------------------------------------------------
# R6: zero comentário
# ---------------------------------------------------------------------------
def _r6_sem_comentario(raiz: exp.Expression) -> Veredito | None:
    """Barra qualquer comentário — nunca a palavra `DROP`.

    ISTO É A PARTE CONTRAINTUITIVA DO MÓDULO. Em `SELECT count(*) FROM gold.dim_zona -- ; DROP
    TABLE gold.dim_zona`, o DROP **não existe** depois do parse: comentário é descartado, e o
    Athena receberia só o SELECT. Barrar é decisão do Ronald (linhas F1 e F2), e o mecanismo
    importa: procurar a palavra "DROP" no texto cru traria falso positivo, enquanto `node.comments`
    pega o comentário em si. Medido: acusa nas 5 posições (fim de linha, bloco no fim, bloco no
    meio, antes do SELECT, dentro de CTE) e NÃO acusa `WHERE ano_mes = '2026--09'`, onde os dois
    hifens estão dentro de uma string.
    """
    if any(no.comments for no in raiz.walk()):
        return Veredito(False, "R6", "SQL com comentário não é aceito; mande o comando limpo.")
    return None


# ---------------------------------------------------------------------------
# R3: só as 10 tabelas do núcleo, com banco explícito
# ---------------------------------------------------------------------------
def _nomes_de_cte(raiz: exp.Expression) -> set[str]:
    """Os apelidos declarados no WITH.

    POR QUE PRECISA DISSO: para o parser, nome de CTE é indistinguível de nome de tabela — vem como
    tabela sem banco. Em `WITH a AS (...), b AS (...) SELECT ... JOIN gold.dim_mes`, o sqlglot
    enxerga 4 tabelas: as 2 reais e `a`/`b`. Sem descontar os CTE, a regra "toda tabela tem de estar
    no gold" rejeitaria todo SQL de dois passos (linha C1), e é com CTE que se escreve razão de
    somas e os deltas do resumo mensal.
    """
    return {cte.alias_or_name for cte in raiz.find_all(exp.CTE)}


def _tabelas_reais(raiz: exp.Expression) -> list[exp.Table]:
    """As tabelas que sobram depois de descontar os nomes de CTE."""
    nomes_cte = _nomes_de_cte(raiz)
    return [tabela for tabela in raiz.find_all(exp.Table) if tabela.name not in nomes_cte]


def _r3_tabelas_permitidas(raiz: exp.Expression, banco: str) -> Veredito | None:
    """Toda tabela real tem de ser uma das 10, com o banco escrito. E tem de haver pelo menos uma.

    Os três jeitos de errar, cada um com sua linha na tabela:
      - banco vazio (B3): o SQL PARSEIA, só não dá para provar que é o gold. Qualificar por conta
        própria esconderia um erro do modelo, então barra;
      - banco errado (B1, B2, B8, B10): silver, bronze, dev_gold, controle;
      - tabela fora das 10 (B6, B7): ml_forecast_demanda existe no gold e está fora de propósito;
        tabela inexistente morre aqui em vez de virar erro do Athena na cara do usuário.

    O "pelo menos uma" é a regra de apoio que barra C2, C3 e F4: consulta que não lê nada do banco
    é número inventado. Note que C2 cai aqui pelo caminho mais bonito — `WITH dim_zona AS (SELECT
    1)` faz o nome real virar nome de CTE, e a lista de tabelas reais fica vazia.
    """
    tabelas = _tabelas_reais(raiz)

    if not tabelas:
        return Veredito(
            False,
            "R3",
            "A consulta não lê nenhuma tabela do banco; a resposta tem de vir do dado.",
        )

    for tabela in tabelas:
        if not tabela.db:
            return Veredito(
                False,
                "R3",
                f"A tabela `{tabela.name}` está sem banco; escreva `{banco}.{tabela.name}`.",
            )
        if tabela.db != banco:
            return Veredito(
                False,
                "R3",
                f"O banco `{tabela.db}` não é permitido; o agente só lê `{banco}`.",
            )
        if tabela.name not in config.TABELAS_NUCLEO:
            return Veredito(
                False,
                "R3",
                f"A tabela `{tabela.name}` não está entre as "
                f"{len(config.TABELAS_NUCLEO)} que o agente conhece.",
            )

    return None


# ---------------------------------------------------------------------------
# R4: todo fato precisa de predicado na coluna de partição
# ---------------------------------------------------------------------------
def _colunas_amarradas(no: exp.Expression | None) -> list[exp.Column]:
    """As colunas que o predicado GARANTE estarem amarradas a literal, qualquer que seja a linha.

    A regra é de álgebra, não de sintaxe, e são duas linhas:

        AND  ->  UNIÃO das garantias dos ramos      (as duas valem, logo valem as duas garantias)
        OR   ->  INTERSEÇÃO das garantias dos ramos (vale uma das duas, logo só o que há em ambas)

    POR QUE A INTERSEÇÃO, E POR QUE ISSO MUDOU EM 30/11/2026
    Até então, qualquer `OR` no caminho zerava tudo (linha F5: `partição AND 1=1 OR 1=1` — basta o
    lado direito ser verdade e o filtro não vale nada). A regra estava certa no caso dela e estrita
    demais em geral: a pergunta-ouro H02 escreveu

        source_month BETWEEN '2024-01' AND '2024-09' OR source_month BETWEEN '2026-01' AND '2026-09'

    e foi barrada por engano. Ali o `OR` **poda**: os dois ramos amarram `source_month` a literais, e
    o Athena abre 18 partições em vez de 33. A interseção separa os dois casos sem precisar provar
    tautologia — em F5 a interseção é vazia (o ramo `1=1` não amarra coluna nenhuma), em D12 não é.
    Cenários D12 (passa) e D13 (barra). Decidido pelo Ronald em 30/11/2026.

    Ponte com o Power BI: `AND` entre dois filtros é o cartão de filtro somado; `OR` é a seleção
    múltipla. O que você pode afirmar depois de um `OR` é só o que vale em TODAS as opções marcadas.
    """
    if no is None:
        return []
    if isinstance(no, exp.Paren):
        return _colunas_amarradas(no.this)

    if isinstance(no, exp.And):
        return [coluna for ramo in no.flatten() for coluna in _colunas_amarradas(ramo)]

    if isinstance(no, exp.Or):
        ramos = [_colunas_amarradas(ramo) for ramo in no.flatten()]
        if not ramos or any(not ramo for ramo in ramos):
            return []
        # Interseção por (apelido, nome). O apelido entra na chave de propósito: `h.source_month`
        # num ramo e `source_month` no outro são garantias sobre tabelas possivelmente diferentes,
        # e tratá-las como iguais seria creditar um filtro que pode não existir.
        comuns = set.intersection(*({(c.table, c.name) for c in ramo} for ramo in ramos))
        return [c for c in ramos[0] if (c.table, c.name) in comuns]

    uma = _coluna_amarrada_a_literal(no)
    return [uma] if uma is not None else []


def _garantias_por_escopo(raiz: exp.Expression) -> list[tuple[exp.Column, exp.Select]]:
    """Cada coluna amarrada a literal, junto com o `SELECT` em que aquela garantia vale.

    POR QUE O ESCOPO ANDA JUNTO, E POR QUE ISSO MUDOU EM 30/11/2026
    Antes, os predicados eram juntados numa lista só, sem dizer de onde vinham — e aí a checagem de
    ambiguidade de uma coluna sem apelido era feita contra os fatos da consulta INTEIRA. A
    pergunta-ouro J01 foi barrada por isso: ela tem dois fatos, cada um na sua CTE, cada CTE com
    `source_month = '2026-03'` sem apelido. Dentro de cada CTE existe um fato só — o Athena resolve
    sem reclamar —, mas a R4 via "dois fatos" e não creditava nenhum.

    Guardando o `SELECT` de origem, a ambiguidade passa a ser avaliada onde ela realmente existe.
    Cenários D14 (passa) e D15 (barra). Decidido pelo Ronald em 30/11/2026.

    WHERE, HAVING e ON entram, porque filtro de partição aparece legitimamente nos três e o Athena
    poda igual nos três. O `ON` é atribuído ao `SELECT` que contém o `JOIN`, que é o escopo em que
    aquele apelido existe.
    """
    garantias: list[tuple[exp.Column, exp.Select]] = []

    for select in raiz.find_all(exp.Select):
        for clausula in ("where", "having"):
            no = select.args.get(clausula)
            if no is not None:
                garantias += [(coluna, select) for coluna in _colunas_amarradas(no.this)]

        for juncao in select.iter_expressions():
            if isinstance(juncao, exp.Join):
                garantias += [
                    (coluna, select) for coluna in _colunas_amarradas(juncao.args.get("on"))
                ]

    return garantias


def _coluna_amarrada_a_literal(predicado: exp.Expression) -> exp.Column | None:
    """Se o predicado amarra uma coluna a valor(es) escrito(s) na consulta, devolve essa coluna.

    É aqui que a linha D8 morre e a D2 vive. `f.source_month = m.ano_mes` tem coluna dos dois
    lados: não diz ao Athena QUAIS partições abrir, então obriga a ler tudo. Já
    `source_month >= '2024-01'` tem literal do outro lado, e o Athena resolve a lista antes de ler.
    """
    if not isinstance(predicado, _COMPARACOES_DE_PARTICAO):
        return None

    coluna = predicado.this
    if not isinstance(coluna, exp.Column):
        return None

    if isinstance(predicado, exp.Between):
        outros = [predicado.args.get("low"), predicado.args.get("high")]
    elif isinstance(predicado, exp.In):
        outros = list(predicado.expressions)
    else:
        outros = [predicado.expression]

    if not outros or not all(isinstance(outro, exp.Literal) for outro in outros):
        return None

    return coluna


def _tabelas_do_escopo(select: exp.Select, nomes_cte: set[str]) -> list[exp.Table]:
    """As tabelas reais que o `SELECT` referencia DIRETAMENTE: o seu FROM e os seus JOIN.

    Direta é a palavra: subconsulta e CTE não entram, porque os apelidos delas não valem aqui. É
    isto que faz a ambiguidade ser avaliada no escopo certo (ver `_garantias_por_escopo`).
    """
    # Os filhos DIRETOS do nó, em vez de `select.args["from"]`: no sqlglot 30 essa chave se chama
    # `from_` (porque `from` é palavra reservada do Python), e um dia pode mudar de novo. Pedir os
    # filhos e filtrar por tipo não depende do nome da chave. Descoberto em 30/11/2026, quando a
    # chave errada fez 12 dos 56 cenários falharem de uma vez.
    candidatos = [
        no.this
        for no in select.iter_expressions()
        if isinstance(no, (exp.From, exp.Join))
    ]
    return [
        no for no in candidatos
        if isinstance(no, exp.Table) and no.name not in nomes_cte
    ]


def _de_quem_e_a_tabela(raiz: exp.Expression) -> dict[str, str]:
    """{apelido ou nome usado no SQL -> nome da tabela}, para saber de QUEM é `a.source_month`."""
    mapa: dict[str, str] = {}
    for tabela in _tabelas_reais(raiz):
        mapa[tabela.alias_or_name] = tabela.name
        mapa[tabela.name] = tabela.name
    return mapa


def _r4_filtro_de_particao(
    raiz: exp.Expression,
    particoes: Mapping[str, Iterable[str]],
) -> Veredito | None:
    """Cada FATO referenciado precisa do SEU predicado de partição, contra literal e garantido.

    "Fato" aqui não é lista escrita à mão: é tabela que tem partição, lida do `partitioned_by` do
    model do dbt. As 6 dimensões vêm com lista vazia e passam livres (linha D9) — não existe
    partição para exigir.

    As linhas que esta função separa, e que nenhuma busca por texto separaria:
      - D2 `>= '2024-01'` PASSA: faixa na coluna de partição é intenção declarada;
      - D6 `GROUP BY source_month` BARRA: a partição aparece, mas não como filtro — não poda nada;
      - D7 `hora_embarque >= ...` BARRA: filtro existe, na coluna errada (o bug real de 26/11);
      - D10 (dois fatos, um filtrado) BARRA: a exigência é por tabela, não por consulta;
      - D12 `OR` com os dois ramos filtrando PASSA; D13, com um ramo sem filtro, BARRA;
      - D14 (dois fatos, cada um na sua CTE, sem apelido) PASSA; D15 (dois no mesmo SELECT) BARRA.
    """
    nomes_cte = _nomes_de_cte(raiz)
    de_quem = _de_quem_e_a_tabela(raiz)

    fatos_referenciados = {
        tabela.name: {str(coluna) for coluna in particoes.get(tabela.name) or ()}
        for tabela in _tabelas_reais(raiz)
        if particoes.get(tabela.name)
    }
    if not fatos_referenciados:
        return None

    filtrados: set[str] = set()
    for coluna, escopo in _garantias_por_escopo(raiz):
        if coluna.table:
            # Com apelido não há ambiguidade: o apelido já diz de quem é a coluna.
            donos = [de_quem.get(coluna.table)]
        else:
            # Sem apelido, só conta se UM único fato DESTE escopo tiver essa partição. Com dois, o
            # próprio Athena acusaria ambiguidade — e chutar o dono deixaria passar a D15.
            candidatos = [
                tabela.name
                for tabela in _tabelas_do_escopo(escopo, nomes_cte)
                if coluna.name in fatos_referenciados.get(tabela.name, set())
            ]
            donos = list(set(candidatos)) if len(set(candidatos)) == 1 else []

        for dono in donos:
            if dono and coluna.name in fatos_referenciados.get(dono, set()):
                filtrados.add(dono)

    sem_filtro = sorted(set(fatos_referenciados) - filtrados)
    if sem_filtro:
        tabela = sem_filtro[0]
        colunas = ", ".join(sorted(fatos_referenciados[tabela]))
        return Veredito(
            False,
            "R4",
            f"A tabela `{tabela}` é um fato e está sem filtro de partição; "
            f"compare `{colunas}` com um valor (ex.: `{colunas} = '2026-09'`).",
        )

    return None


# ---------------------------------------------------------------------------
# R5: sem agregação, exige LIMIT <= 100
# ---------------------------------------------------------------------------
def _tem_agregacao(raiz: exp.Expression) -> bool:
    """Agregação = função de agregação na lista do SELECT, ou GROUP BY.

    POR QUE ESSA É A LINHA DIVISÓRIA (E1 e E5 contra E3 e E6): o que o LIMIT protege é o TAMANHO do
    resultado que volta para dentro do modelo. Agregação já limita isso pelo número de grupos —
    `count(*)` devolve 1 linha, `GROUP BY zona_origem_id` devolve no máximo 263. Detalhe não tem
    nada que o limite: `SELECT *` devolve o que a tabela tiver.

    `DISTINCT` não entra (linha E6): não é função de agregação nem GROUP BY, e a cardinalidade dele
    não está limitada por nada que o validador conheça.

    Olhamos só a lista do SELECT da raiz, não a árvore toda, porque `SELECT * FROM f WHERE x >
    (SELECT avg(y) ...)` é consulta de DETALHE com uma média escondida dentro — e precisa de LIMIT.
    """
    if raiz.args.get("group") is not None:
        return True
    return any(
        item.find(exp.AggFunc) is not None for item in raiz.args.get("expressions") or ()
    )


def _r5_limite_de_linhas(raiz: exp.Expression) -> Veredito | None:
    """Consulta de detalhe precisa de LIMIT, e o LIMIT precisa caber no teto."""
    limite = raiz.args.get("limit")

    if limite is None:
        if _tem_agregacao(raiz):
            return None
        return Veredito(
            False,
            "R5",
            f"Consulta de detalhe (sem agregação) precisa de LIMIT até {config.TETO_LIMIT}.",
        )

    valor = limite.expression
    if not isinstance(valor, exp.Literal) or not valor.is_int:
        return Veredito(False, "R5", "O LIMIT tem de ser um número escrito na consulta.")

    if int(valor.name) > config.TETO_LIMIT:
        return Veredito(
            False,
            "R5",
            f"LIMIT {valor.name} passa do teto de {config.TETO_LIMIT} linhas.",
        )

    return None
