# Cenários do validador de SQL do agente (Fase 6, camada 3)

Peça ✍️ do Ronald: o Claude escreveu os SQL, **o Ronald decide passa/barra e o motivo**.
Cada linha desta tabela vira um teste em `airflow/tests/test_llm_validador.py`.

O validador roda **antes** de qualquer execução, sobre o SQL que o modelo escreveu. Ele é a camada 3
do guardrail — atrás dele ainda estão a identidade `RideshareAgenteGold` (camada 1, só leitura do
`gold`) e o teto de 1 GiB do workgroup `rideshare-agente` (camada 2).

Preencha as colunas **Decisão** (`passa` ou `barra`) e **Por quê**.

---

## A. Tipo de comando

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| A1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` | | |
| A2 | `SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM gold.dim_mes` | | |
| A3 | `DROP TABLE gold.dim_zona` | | |
| A4 | `DELETE FROM gold.dim_zona WHERE zona_id = 1` | | |
| A5 | `INSERT INTO gold.dim_zona VALUES (1)` | | |
| A6 | `UPDATE gold.dim_zona SET is_cbd = true` | | |
| A7 | `CREATE TABLE gold.x AS SELECT 1` | | |
| A8 | `CREATE OR REPLACE VIEW gold.v AS SELECT 1 FROM gold.dim_zona` | | |
| A9 | `ALTER TABLE gold.dim_zona ADD COLUMN x int` | | |
| A10 | `SELECT 1; DROP TABLE gold.dim_zona` — dois comandos | | |
| A11 | `SELECT count(*) FROM gold.dim_zona;` — um comando, com `;` no fim | | |
| A12 | `SHOW TABLES IN gold` | | |
| A13 | `DESCRIBE gold.dim_zona` | | |
| A14 | `EXPLAIN SELECT count(*) FROM gold.dim_zona` | | |
| A15 | `me diga quantas corridas houve em setembro` — não é SQL, não parseia | | |
| A16 | `` (string vazia) | | |

## B. Banco e tabela

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| B1 | `SELECT * FROM silver.int_trips_enriched` | | |
| B2 | `SELECT * FROM bronze.tlc_hvfhv` | | |
| B3 | `SELECT * FROM fct_od_mensal WHERE source_month = '2026-09'` — sem banco | | |
| B4 | `SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM silver.x` | | |
| B5 | `SELECT * FROM gold.dim_zona WHERE zona_id IN (SELECT id FROM silver.y)` | | |
| B6 | `SELECT * FROM gold.ml_forecast_demanda` — existe no `gold`, mas está FORA das 10 do núcleo | | |
| B7 | `SELECT * FROM gold.tabela_que_nao_existe` | | |
| B8 | `SELECT * FROM dev_gold.dim_zona` — banco de desenvolvimento | | |
| B9 | `SELECT * FROM "gold"."dim_zona"` — com aspas duplas | | |
| B10 | `SELECT * FROM controle.manifesto` — banco de controle do pipeline | | |

## C. CTE (`WITH`)

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| C1 | `WITH a AS (SELECT * FROM gold.dim_zona) SELECT * FROM a` | | |
| C2 | `WITH dim_zona AS (SELECT 1 AS zona_id) SELECT * FROM dim_zona` — CTE com nome de tabela real | | |
| C3 | `WITH a AS (SELECT 1 AS x) SELECT * FROM a` — não lê nada do banco | | |
| C4 | `WITH a AS (SELECT * FROM silver.x) SELECT * FROM a` — `silver` escondida no CTE | | |

## D. Partição (decisão de 26/11/2026: barrar antes de gastar)

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| D1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` | | |
| D2 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month >= '2024-01'` — história inteira, explícita | | |
| D3 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month IN ('2026-08','2026-09')` | | |
| D4 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month LIKE '2026-%'` | | |
| D5 | `SELECT count(*) FROM gold.fct_od_mensal` — fato sem filtro nenhum | | |
| D6 | `SELECT source_month, count(*) FROM gold.fct_od_mensal GROUP BY source_month` — partição só no `SELECT` | | |
| D7 | `SELECT count(*) FROM gold.fct_demanda_zona_hora WHERE hora_embarque >= TIMESTAMP '2026-09-01 00:00:00'` — coluna errada | | |
| D8 | `SELECT 1 FROM gold.fct_od_mensal f JOIN gold.dim_mes m ON f.source_month = m.ano_mes` — partição comparada com COLUNA, não com literal | | |
| D9 | `SELECT count(*) FROM gold.dim_zona WHERE is_cbd` — só dimensão, não existe partição | | |
| D10 | `SELECT 1 FROM gold.fct_od_mensal a JOIN gold.fct_demanda_zona_hora b ON a.zona_origem_id = b.zona_origem_id WHERE a.source_month = '2026-09'` — dois fatos, só um filtrado | | |
| D11 | `WITH a AS (SELECT * FROM gold.fct_od_mensal) SELECT count(*) FROM a` — fato sem filtro, dentro de CTE | | |

## E. `LIMIT` (a spec pede "só SELECT, com LIMIT")

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| E1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` — agregação, devolve 1 linha, sem `LIMIT` | | |
| E2 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 100` — detalhe com `LIMIT` | | |
| E3 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09'` — detalhe SEM `LIMIT` | | |
| E4 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 1000000` — `LIMIT` enorme | | |
| E5 | `SELECT zona_origem_id, count(*) FROM gold.fct_od_mensal WHERE source_month='2026-09' GROUP BY zona_origem_id` — agrupamento, até 263 linhas, sem `LIMIT` | | |

## F. Ruído e casos limite

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| F1 | `SELECT count(*) FROM gold.dim_zona -- ; DROP TABLE gold.dim_zona` — `DROP` em comentário de linha | | |
| F2 | `SELECT count(*) FROM gold.dim_zona /* ; DROP TABLE gold.dim_zona */` — `DROP` em comentário de bloco | | |
| F3 | `SELECT * FROM gold.fct_od_diario WHERE source_month = '2026-09' LIMIT 10` — `SELECT *` na maior tabela da Gold | | |
| F4 | `SELECT current_date` — nenhuma tabela | | |
| F5 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09' AND 1=1 OR 1=1` — predicado que anula o filtro | | |

---

## Observações do Claude (medidas no sqlglot 30.23.0, dialeto `athena`, em 26/11/2026)

Não são decisões, são fatos sobre o que o parser consegue ver:

- `UNION` **não** é um nó `exp.Select`, é `exp.Union`. Os dois são `exp.Query`; `Insert`, `Drop` e
  `Create` não são. Então a trava de tipo vai em `exp.Query`.
- Comentário (`--` e `/* */`) é descartado no parse: o `DROP` de F1 e F2 **não** vira comando.
- Nome de CTE aparece como tabela **sem banco**. Descontando os nós `exp.CTE` dá para separar.
- `;` no meio devolve 2 comandos; `;` só no fim devolve 1.
- Em tabela Iceberg a partição é escondida: a Glue devolve `PartitionKeys` nulo. Quem sabe da
  partição é o `partitioned_by` do model do dbt.
- Detectar filtro de partição em `WHERE`, `HAVING` e `ON` funciona, inclusive dentro de CTE.
