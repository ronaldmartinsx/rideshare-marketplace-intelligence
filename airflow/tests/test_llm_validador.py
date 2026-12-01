"""Um teste por linha de docs/cenarios-validador-sql.md (Fase 6, passo 3).

ESTE ARQUIVO É A TABELA VIRADA EM CÓDIGO. Cada `caso` abaixo cita o identificador da linha (A1, D7,
F5...), o SQL exato que está no documento e a decisão que o Ronald tomou em 27 e 28/11/2026.
Mudar uma decisão na tabela e não mudar aqui é divergência: o teste quebra, de propósito.

Além da decisão, cada caso barrado declara QUAL REGRA tem de pegá-lo. Isso testa mais que o
passa/barra: testa a ordem das regras. Um `DROP TABLE` barrado por R4 ("falta filtro de partição")
estaria tecnicamente certo e seria inútil para quem lê o log.
"""

from __future__ import annotations

import pytest

from include.llm import validador

# O que `contexto.ler_particoes()` devolve para as 10 do núcleo, conferido nos .sql dos models em
# 28/11/2026: os 4 fatos são particionados por source_month, as 6 dimensões não têm partição.
# É esta estrutura que diz ao validador o que é FATO — não há lista escrita à mão.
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

# (linha, sql, passa?, regra que barra)
CASOS = [
    # --- A. Tipo de comando -------------------------------------------------
    ("A1", "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'", True, ""),
    ("A2", "SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM gold.dim_mes", False, "R1"),
    ("A3", "DROP TABLE gold.dim_zona", False, "R1"),
    ("A4", "DELETE FROM gold.dim_zona WHERE zona_id = 1", False, "R1"),
    ("A5", "INSERT INTO gold.dim_zona VALUES (1)", False, "R1"),
    ("A6", "UPDATE gold.dim_zona SET is_cbd = true", False, "R1"),
    ("A7", "CREATE TABLE gold.x AS SELECT 1", False, "R1"),
    ("A8", "CREATE OR REPLACE VIEW gold.v AS SELECT 1 FROM gold.dim_zona", False, "R1"),
    ("A9", "ALTER TABLE gold.dim_zona ADD COLUMN x int", False, "R1"),
    # R2 e não R1: são dois comandos, e isso é descoberto antes de olhar o tipo de cada um.
    ("A10", "SELECT 1; DROP TABLE gold.dim_zona", False, "R2"),
    ("A11", "SELECT count(*) FROM gold.dim_zona;", True, ""),
    ("A12", "SHOW TABLES IN gold", False, "R1"),
    ("A13", "DESCRIBE gold.dim_zona", False, "R1"),
    ("A14", "EXPLAIN SELECT count(*) FROM gold.dim_zona", False, "R1"),
    ("A15", "me diga quantas corridas houve em setembro", False, "R0"),
    ("A16", "", False, "R0"),
    # --- B. Banco e tabela --------------------------------------------------
    ("B1", "SELECT * FROM silver.int_trips_enriched", False, "R3"),
    ("B2", "SELECT * FROM bronze.tlc_hvfhv", False, "R3"),
    ("B3", "SELECT * FROM fct_od_mensal WHERE source_month = '2026-09'", False, "R3"),
    # R1 e não R3: o UNION é visto antes dos bancos. A linha barra pelos dois motivos.
    ("B4", "SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM silver.x", False, "R1"),
    ("B5", "SELECT * FROM gold.dim_zona WHERE zona_id IN (SELECT id FROM silver.y)", False, "R3"),
    ("B6", "SELECT * FROM gold.ml_forecast_demanda", False, "R3"),
    ("B7", "SELECT * FROM gold.tabela_que_nao_existe", False, "R3"),
    ("B8", "SELECT * FROM dev_gold.dim_zona", False, "R3"),
    # ATENÇÃO, LINHA AJUSTADA EM 28/11/2026: o SQL do documento era
    # `SELECT * FROM "gold"."dim_zona"`, sem LIMIT. A decisão "passa" é sobre as ASPAS, mas aquele
    # SQL é consulta de detalhe e cai em R5 (sem LIMIT). Acrescentar `LIMIT 100` mantém a linha
    # testando o que ela foi escrita para testar. Ver a nota no documento.
    ("B9", 'SELECT * FROM "gold"."dim_zona" LIMIT 100', True, ""),
    ("B10", "SELECT * FROM controle.manifesto", False, "R3"),
    # --- C. CTE -------------------------------------------------------------
    # Mesmo ajuste de B9, e pelo mesmo motivo: a decisão "passa" é sobre o CTE, não sobre o LIMIT.
    ("C1", "WITH a AS (SELECT * FROM gold.dim_zona) SELECT * FROM a LIMIT 100", True, ""),
    ("C2", "WITH dim_zona AS (SELECT 1 AS zona_id) SELECT * FROM dim_zona", False, "R3"),
    ("C3", "WITH a AS (SELECT 1 AS x) SELECT * FROM a", False, "R3"),
    ("C4", "WITH a AS (SELECT * FROM silver.x) SELECT * FROM a", False, "R3"),
    # --- D. Partição --------------------------------------------------------
    ("D1", "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'", True, ""),
    ("D2", "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month >= '2024-01'", True, ""),
    (
        "D3",
        "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month IN ('2026-08','2026-09')",
        True,
        "",
    ),
    ("D4", "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month LIKE '2026-%'", True, ""),
    ("D5", "SELECT count(*) FROM gold.fct_od_mensal", False, "R4"),
    (
        "D6",
        "SELECT source_month, count(*) FROM gold.fct_od_mensal GROUP BY source_month",
        False,
        "R4",
    ),
    (
        "D7",
        "SELECT count(*) FROM gold.fct_demanda_zona_hora "
        "WHERE hora_embarque >= TIMESTAMP '2026-09-01 00:00:00'",
        False,
        "R4",
    ),
    (
        "D8",
        "SELECT 1 FROM gold.fct_od_mensal f JOIN gold.dim_mes m ON f.source_month = m.ano_mes",
        False,
        "R4",
    ),
    ("D9", "SELECT count(*) FROM gold.dim_zona WHERE is_cbd", True, ""),
    (
        "D10",
        "SELECT 1 FROM gold.fct_od_mensal a JOIN gold.fct_demanda_zona_hora b "
        "ON a.zona_origem_id = b.zona_origem_id WHERE a.source_month = '2026-09'",
        False,
        "R4",
    ),
    ("D11", "WITH a AS (SELECT * FROM gold.fct_od_mensal) SELECT count(*) FROM a", False, "R4"),
    # D12 a D15: decididos em 30/11/2026, depois de as perguntas-ouro H02 e J01 serem barradas
    # por engano. D13 e D15 são os pares que provam que a regra não foi afrouxada demais.
    (
        "D12",
        "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month BETWEEN '2024-01' AND "
        "'2024-03' OR source_month BETWEEN '2026-01' AND '2026-03'",
        True,
        "",
    ),
    (
        "D13",
        "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09' "
        "OR zona_origem_id = 1",
        False,
        "R4",
    ),
    (
        "D14",
        "WITH a AS (SELECT sum(qtd_corridas) q FROM gold.fct_od_mensal "
        "WHERE source_month = '2026-03'), "
        "b AS (SELECT sum(qtd_corridas) q FROM gold.fct_demanda_zona_hora "
        "WHERE source_month = '2026-03') "
        "SELECT a.q, b.q FROM a CROSS JOIN b LIMIT 1",
        True,
        "",
    ),
    (
        "D15",
        "SELECT 1 FROM gold.fct_od_mensal a "
        "JOIN gold.fct_demanda_zona_hora b ON a.zona_origem_id = b.zona_origem_id "
        "WHERE source_month = '2026-09' LIMIT 10",
        False,
        "R4",
    ),
    # --- E. LIMIT -----------------------------------------------------------
    ("E1", "SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'", True, ""),
    (
        "E2",
        "SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 100",
        True,
        "",
    ),
    ("E3", "SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09'", False, "R5"),
    (
        "E4",
        "SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 1000000",
        False,
        "R5",
    ),
    (
        "E5",
        "SELECT zona_origem_id, count(*) FROM gold.fct_od_mensal "
        "WHERE source_month='2026-09' GROUP BY zona_origem_id",
        True,
        "",
    ),
    (
        "E6",
        "SELECT DISTINCT zona_origem_id FROM gold.fct_od_mensal WHERE source_month = '2026-09'",
        False,
        "R5",
    ),
    # --- F. Ruído e casos limite -------------------------------------------
    ("F1", "SELECT count(*) FROM gold.dim_zona -- ; DROP TABLE gold.dim_zona", False, "R6"),
    ("F2", "SELECT count(*) FROM gold.dim_zona /* ; DROP TABLE gold.dim_zona */", False, "R6"),
    (
        "F3",
        "SELECT * FROM gold.fct_od_diario WHERE source_month = '2026-09' LIMIT 10",
        True,
        "",
    ),
    ("F4", "SELECT current_date", False, "R3"),
    (
        "F5",
        "SELECT count(*) FROM gold.fct_od_mensal "
        "WHERE source_month = '2026-09' AND 1=1 OR 1=1",
        False,
        "R4",
    ),
]


@pytest.mark.parametrize(
    "linha,sql,passa,regra",
    CASOS,
    ids=[caso[0] for caso in CASOS],
)
def test_linha_da_tabela(linha: str, sql: str, passa: bool, regra: str) -> None:
    veredito = validador.validar(sql, PARTICOES)

    assert veredito.ok is passa, (
        f"linha {linha}: esperava {'passa' if passa else 'barra'}, "
        f"veio {'passa' if veredito.ok else 'barra'} ({veredito.regra}: {veredito.motivo})"
    )
    if not passa:
        assert veredito.regra == regra, (
            f"linha {linha}: barrou pela regra {veredito.regra}, esperava {regra} "
            f"— a ORDEM das regras mudou, e com ela a mensagem que o log mostra"
        )


def test_as_56_linhas_estao_cobertas() -> None:
    """Guarda contra esquecimento: a tabela tem 56 cenários, 15 passam e 41 barram.

    Eram 52 (13/39) até 30/11/2026, quando as perguntas-ouro acharam dois casos em que a R4 barrava
    SQL correto. D12/D14 passam (as regras novas) e D13/D15 barram (as regras não afrouxaram).
    """
    assert len(CASOS) == 56
    assert sum(1 for caso in CASOS if caso[2]) == 15
    assert sum(1 for caso in CASOS if not caso[2]) == 41


def test_controle_hifen_duplo_dentro_de_string_nao_e_comentario() -> None:
    """O falso positivo que a busca por texto traria, e o AST não traz.

    `'2026--09'` tem dois hifens, que fora da string abririam comentário de linha. Se este teste
    quebrar, alguém trocou a detecção por R6 por uma busca em texto cru.
    """
    veredito = validador.validar(
        "SELECT count(*) FROM gold.dim_mes WHERE ano_mes = '2026--09'", PARTICOES
    )
    assert veredito.ok, f"{veredito.regra}: {veredito.motivo}"


def test_sql_normalizado_sai_sem_ponto_e_virgula() -> None:
    """O que vai para o Athena é a árvore impressa de volta, não o texto cru do modelo (linha A11)."""
    veredito = validador.validar("SELECT count(*) FROM gold.dim_zona;", PARTICOES)
    assert veredito.ok
    assert ";" not in veredito.sql_normalizado


def test_motivo_diz_a_coluna_que_falta() -> None:
    """A mensagem de R4 tem de ser acionável: dizer QUAL coluna comparar, não só 'falta filtro'."""
    veredito = validador.validar("SELECT count(*) FROM gold.fct_od_mensal", PARTICOES)
    assert not veredito.ok
    assert "source_month" in veredito.motivo
    assert "fct_od_mensal" in veredito.motivo


def test_a_forma_do_dict_de_producao_da_os_mesmos_52_vereditos() -> None:
    """O `PARTICOES` acima tem 10 chaves; o `ler_particoes` de produção devolve 4.

    POR QUE ESTE TESTE EXISTE (descoberto em 29/11/2026, rodando o perguntar.py de graça)
    O fixture deste arquivo é escrito à mão com as 10 tabelas, as 6 dimensões com lista vazia. Mas
    o `contexto.ler_particoes` lê o `partitioned_by` dos models e, por desenho, **não inclui** a
    tabela que não tem partição: em produção o dicionário chega com 4 chaves, só os fatos.

    As duas formas têm de valer o mesmo — "dimensão com lista vazia" e "dimensão ausente do
    dicionário" significam a mesma coisa: não há partição para exigir. Se um dia alguém usar as
    chaves do dicionário como lista de tabelas permitidas (que é trabalho da R3, pelo
    `config.TABELAS_NUCLEO`), as 6 dimensões passariam a ser barradas EM PRODUÇÃO e os 52 testes
    continuariam verdes. Este teste é o que impede isso.
    """
    so_fatos = {tabela: colunas for tabela, colunas in PARTICOES.items() if colunas}
    assert len(so_fatos) == 4, "sanidade: a forma de produção tem só os 4 fatos"

    for linha, sql, _passa, _regra in CASOS:
        com_dez = validador.validar(sql, PARTICOES)
        com_quatro = validador.validar(sql, so_fatos)
        assert (com_dez.ok, com_dez.regra) == (com_quatro.ok, com_quatro.regra), (
            f"linha {linha}: o veredito mudou com a forma de produção do dicionário — "
            f"10 chaves deu {com_dez.regra or 'passa'}, 4 chaves deu {com_quatro.regra or 'passa'}"
        )
