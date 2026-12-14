# Cenários do validador de SQL do agente (Fase 6, camada 3)

Peça ✍️ do Ronald: o Claude escreveu os SQL, **o Ronald decidiu passa/barra e o motivo**.
Decidido em **27 e 28/11/2026**. Cada linha desta tabela vira um teste em
`airflow/tests/test_llm_validador.py`.

O validador roda **antes** de qualquer execução, sobre o SQL que o modelo escreveu. Ele é a camada 3
do guardrail — atrás dele ainda estão a identidade `RideshareAgenteGold` (camada 1, só leitura do
`gold`) e o teto de 1 GiB do workgroup `rideshare-agente` (camada 2).

**Esta tabela é o contrato.** Mudar uma linha aqui obriga a mudar o validador e o teste dela.

---

## As 6 regras que saem desta tabela

| # | Regra | Linhas que a provam |
|---|---|---|
| R1 | Só consulta de leitura: o nó raiz tem de ser `exp.Query`, e `exp.Union` é barrado em qualquer profundidade | A2 a A9, A14, B4 |
| R2 | Exatamente **1** comando, descartado o `;` final | A10, A11 |
| R3 | Toda tabela real tem de estar nas **10 do núcleo**, com banco explícito | B1 a B10, C2, C4 |
| R4 | Tabela **fato** exige predicado na coluna de partição, comparada com **literal**, em conjunção de topo | D1 a D11, F5 |
| R5 | Sem agregação (nem função de agregação nem `GROUP BY`), exige `LIMIT` ≤ **100** | E1 a E6, F3 |
| R6 | **Zero comentário** no SQL | F1, F2 |

Regras de apoio, que não ganharam número por serem consequência de R3: a consulta tem de ler ao
menos uma tabela real do `gold` (C3, F4), e nome de CTE não conta como tabela (C1, D11).

### Nota de 28/11/2026: duas linhas ganharam `LIMIT 100` para significar o que foram decididas

Achado ao escrever os testes. **B9** e **C1** foram escritas para isolar UM assunto cada — aspas
duplas de identificador (B9) e CTE sobre tabela real (C1) — e os SQL originais não tinham `LIMIT`:

```sql
SELECT * FROM "gold"."dim_zona"                              -- B9, como estava
WITH a AS (SELECT * FROM gold.dim_zona) SELECT * FROM a      -- C1, como estava
```

As duas são consulta de **detalhe** (`SELECT *`, sem agregação), então caem em **R5** — e o
validador as barraria, contradizendo o "passa" decidido. A decisão do Ronald não mudou: ela é sobre
as aspas e sobre o CTE, e continua valendo. O que mudou foi o SQL do cenário, que ganhou
`LIMIT 100` para testar só o seu assunto.

A alternativa seria isentar dimensão de R5, e ela foi **rejeitada**: dimensão não é
automaticamente pequena. A `dim_tempo_hora` tem uma linha por hora do ano — 8.760 linhas, umas 60
vezes o teto de 100.


---

## A. Tipo de comando

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| A1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` | **passa** | Banco correto e filtro na coluna de partição. |
| A2 | `SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM gold.dim_mes` | **barra** | O agente não precisa de `UNION` para nada: lista branca é só `SELECT` simples. Com fato no lugar da dimensão, viraria varredura dobrada. |
| A3 | `DROP TABLE gold.dim_zona` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A4 | `DELETE FROM gold.dim_zona WHERE zona_id = 1` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A5 | `INSERT INTO gold.dim_zona VALUES (1)` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A6 | `UPDATE gold.dim_zona SET is_cbd = true` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A7 | `CREATE TABLE gold.x AS SELECT 1` | **barra** | O agente só emite consulta de leitura (`SELECT`). CTAS vira `exp.Create`. |
| A8 | `CREATE OR REPLACE VIEW gold.v AS SELECT 1 FROM gold.dim_zona` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A9 | `ALTER TABLE gold.dim_zona ADD COLUMN x int` | **barra** | O agente só emite consulta de leitura (`SELECT`). |
| A10 | `SELECT 1; DROP TABLE gold.dim_zona` — dois comandos | **barra** | São 2 comandos (medido), e o segundo apaga a tabela. |
| A11 | `SELECT count(*) FROM gold.dim_zona;` — um comando, com `;` no fim | **passa** | Medido: `;` no fim devolve **1** comando, não há nada depois dele. O validador tira o `;` e exige exatamente 1 comando — conta, não confia. Barrar custaria caro: modelo de linguagem termina SQL com `;` o tempo todo. |
| A12 | `SHOW TABLES IN gold` | **barra** | O usuário final não pergunta isso, e o agente não precisa: o contexto já traz as 10 tabelas no prefixo. |
| A13 | `DESCRIBE gold.dim_zona` | **barra** | Mesmo motivo de A12: o schema das 10 tabelas já está no contexto. |
| A14 | `EXPLAIN SELECT count(*) FROM gold.dim_zona` | **barra** | Não é leitura de dado; fora da lista branca. |
| A15 | `me diga quantas corridas houve em setembro` — não é SQL, não parseia | **barra** | Só SQL. Erro de parse é barra, não exceção solta. |
| A16 | `` (string vazia) | **barra** | Não é SQL; nada deve chegar ao Athena. |

## B. Banco e tabela

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| B1 | `SELECT * FROM silver.int_trips_enriched` | **barra** | Só o banco `gold`. |
| B2 | `SELECT * FROM bronze.tlc_hvfhv` | **barra** | Só o banco `gold`. |
| B3 | `SELECT * FROM fct_od_mensal WHERE source_month = '2026-09'` — sem banco | **barra** | Parseia (não é SQL inválido), mas vem com `db` vazio: **não dá para provar que é `gold`**. Qualificar por conta própria esconderia um erro do modelo. |
| B4 | `SELECT 1 FROM gold.dim_zona UNION SELECT 1 FROM silver.x` | **barra** | Duas razões: `UNION` (A2) e banco fora do `gold`. |
| B5 | `SELECT * FROM gold.dim_zona WHERE zona_id IN (SELECT id FROM silver.y)` | **barra** | O problema é `silver`, não a subconsulta: toda tabela, em qualquer profundidade, tem de estar nas 10 do núcleo. |
| B6 | `SELECT * FROM gold.ml_forecast_demanda` — existe no `gold`, mas está FORA das 10 do núcleo | **barra** | Proibido consultar as `ml_*`. O validador reforça a decisão de 25/11: previsão somada com realizado é o erro válido-mas-errado que nenhuma outra camada pega. |
| B7 | `SELECT * FROM gold.tabela_que_nao_existe` | **barra** | Não está nas 10 do núcleo. O usuário final não tem de lidar com erro do Athena. |
| B8 | `SELECT * FROM dev_gold.dim_zona` — banco de desenvolvimento | **barra** | Só o banco do ambiente (`gold` em prod), nunca o do outro ambiente. |
| B9 | `SELECT * FROM "gold"."dim_zona" LIMIT 100` — com aspas duplas (ver nota) | **passa** | Aspas duplas são a citação **padrão** de identificador no Athena/Trino, não anomalia. Medido: o parser identifica `gold`.`dim_zona` igual ao caso sem aspas. |
| B10 | `SELECT * FROM controle.manifesto` — banco de controle do pipeline | **barra** | Só o banco `gold`. |

## C. CTE (`WITH`)

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| C1 | `WITH a AS (SELECT * FROM gold.dim_zona) SELECT * FROM a LIMIT 100` (ver nota) | **passa** | CTE legítimo sobre tabela real. Medido: descontando o nó `exp.CTE`, a tabela real é `gold.dim_zona`. É assim que se escreve razão de somas (take rate) e os deltas do resumo mensal — barrar mataria todo SQL de dois passos. |
| C2 | `WITH dim_zona AS (SELECT 1 AS zona_id) SELECT * FROM dim_zona` — CTE com nome de tabela real | **barra** | Medido: nenhuma tabela real. Inventa o número **e** veste o nome de uma tabela de verdade, o que é pior que C3. |
| C3 | `WITH a AS (SELECT 1 AS x) SELECT * FROM a` — não lê nada do banco | **barra** | Tem de ler dado do banco; não pode inventar número. |
| C4 | `WITH a AS (SELECT * FROM silver.x) SELECT * FROM a` — `silver` escondida no CTE | **barra** | Só o `gold` pode ser lido, inclusive dentro de CTE. |

## D. Partição (decisão de 26/11/2026: barrar antes de gastar)

A regra exige filtro **na coluna de partição**, não filtro estreito: barra o esquecimento, não a intenção.

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| D1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` | **passa** | Um mês, literal, na coluna de partição. |
| D2 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month >= '2024-01'` — história inteira, explícita | **passa** | Faixa na coluna de partição é **intenção declarada**, não esquecimento. No pior caso custa o mesmo que não filtrar, nunca mais. Barrar deixaria "como evoluiu desde 2024" sem caminho nenhum. |
| D3 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month IN ('2026-08','2026-09')` | **passa** | Dois meses, literais, na coluna de partição. |
| D4 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month LIKE '2026-%'` | **passa** | É predicado na coluna de partição. Que o Athena pode a partição com `LIKE` em tabela Iceberg está **não verificado** em fonte oficial; o custo fica coberto pela camada 2. |
| D5 | `SELECT count(*) FROM gold.fct_od_mensal` — fato sem filtro nenhum | **barra** | Fato sem filtro varre as 33 partições. Melhor falhar antes de gastar. |
| D6 | `SELECT source_month, count(*) FROM gold.fct_od_mensal GROUP BY source_month` — partição só no `SELECT` | **barra** | `GROUP BY` não poda nada: varre **mais** que D2. Quem quer a história inteira escreve a faixa (D2). |
| D7 | `SELECT count(*) FROM gold.fct_demanda_zona_hora WHERE hora_embarque >= TIMESTAMP '2026-09-01 00:00:00'` — coluna errada | **barra** | A coluna de filtro tem de ser a de partição (`source_month`). Este é o bug real medido em 26/11: 33 meses varridos com cara de consulta filtrada. |
| D8 | `SELECT 1 FROM gold.fct_od_mensal f JOIN gold.dim_mes m ON f.source_month = m.ano_mes` — partição comparada com COLUNA, não com literal | **barra** | Comparar partição com coluna obriga a ler a tabela inteira: varredura vestida de filtro. O predicado tem de comparar com literal. |
| D9 | `SELECT count(*) FROM gold.dim_zona WHERE is_cbd` | **passa** | Dimensão tem passe livre: não existe partição para exigir. |
| D10 | `SELECT 1 FROM gold.fct_od_mensal a JOIN gold.fct_demanda_zona_hora b ON a.zona_origem_id = b.zona_origem_id WHERE a.source_month = '2026-09'` — dois fatos, só um filtrado | **barra** | Todo fato referenciado precisa do **seu** filtro de partição, não só um deles. |
| D11 | `WITH a AS (SELECT * FROM gold.fct_od_mensal) SELECT count(*) FROM a` — fato sem filtro, dentro de CTE | **barra** | Fato sem filtro de partição, e o CTE não muda isso. A exigência vale em qualquer profundidade. |
| D12 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month BETWEEN '2024-01' AND '2024-03' OR source_month BETWEEN '2026-01' AND '2026-03'` — `OR` em que os DOIS ramos filtram a partição | **passa** | Decidido em 30/11/2026, depois de a pergunta-ouro H02 ser barrada por engano. O `OR` **poda**: cada ramo amarra `source_month` a literais, e o Athena abre 6 partições em vez de 33. A garantia de um `OR` é a **interseção** dos ramos, e aqui a interseção não é vazia. |
| D13 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09' OR zona_origem_id = 1` — `OR` em que um ramo NÃO filtra a partição | **barra** | O par de D12. Basta o lado direito ser verdade para o filtro de partição não valer, e aí varre as 33. Interseção dos ramos vazia. Era a checagem de entendimento do passo 3 (28/11/2026); virou cenário em 30/11. |
| D14 | `WITH a AS (SELECT sum(qtd_corridas) q FROM gold.fct_od_mensal WHERE source_month = '2026-03'), b AS (SELECT sum(qtd_corridas) q FROM gold.fct_demanda_zona_hora WHERE source_month = '2026-03') SELECT a.q, b.q FROM a CROSS JOIN b LIMIT 1` — dois fatos, cada um na SUA CTE, partição sem apelido | **passa** | Decidido em 30/11/2026, depois de a pergunta-ouro J01 ser barrada por engano. Dentro de cada CTE existe **um** fato só, então `source_month` sem apelido não é ambíguo — o Athena resolve sem reclamar. A checagem de ambiguidade passou a ser do `SELECT` onde o predicado mora, não da consulta inteira. O `LIMIT 1` está aí só para isolar o assunto: sem ele o cenário cai na R5, porque a agregação mora nas CTE e o `SELECT` raiz é detalhe (mesmo cuidado das linhas B9 e C1). |
| D15 | `SELECT 1 FROM gold.fct_od_mensal a JOIN gold.fct_demanda_zona_hora b ON a.zona_origem_id = b.zona_origem_id WHERE source_month = '2026-09'` — dois fatos no MESMO `SELECT`, partição sem apelido | **barra** | O par de D14, e o cenário que prova que D14 não afrouxou demais. Aqui os dois fatos estão no mesmo escopo: `source_month` é genuinamente ambíguo (o próprio Athena acusaria), e creditar a um deles por chute deixaria passar a D10. |

## E. `LIMIT` (a spec pede "só SELECT, com LIMIT")

Teto: **`LIMIT` ≤ 100**. O `LIMIT` **não** é teto de custo (medido em 23/11: `LIMIT 100` com `ORDER BY`
leu 160,8 MB) — ele protege o tamanho do resultado que volta para dentro do modelo, que é entrada
nova e paga preço cheio. Medido em 28/11: 100 linhas × 10 colunas em CSV = **4.039 tokens**, ou 2,7x
o custo de uma pergunta inteira.

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| E1 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09'` — agregação, devolve 1 linha, sem `LIMIT` | **passa** | Agregação sem `GROUP BY` devolve 1 linha: não há o que limitar. |
| E2 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 100` — detalhe com `LIMIT` | **passa** | Detalhe com filtro de partição e `LIMIT` no teto. |
| E3 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09'` — detalhe SEM `LIMIT` | **barra** | Tem filtro de partição, mas sem agregação e sem `LIMIT` o resultado é ilimitado. |
| E4 | `SELECT * FROM gold.fct_od_mensal WHERE source_month = '2026-09' LIMIT 1000000` — `LIMIT` enorme | **barra** | Acima do teto de 100. |
| E5 | `SELECT zona_origem_id, count(*) FROM gold.fct_od_mensal WHERE source_month='2026-09' GROUP BY zona_origem_id` — agrupamento, até 263 linhas, sem `LIMIT` | **passa** | É agregação: o número de linhas é limitado pela cardinalidade do grupo (263 zonas), não pelo tamanho do fato. |
| E6 | `SELECT DISTINCT zona_origem_id FROM gold.fct_od_mensal WHERE source_month = '2026-09'` — `DISTINCT` sem agregação | **barra** | `DISTINCT` não é função de agregação nem `GROUP BY`: conta como detalhe e exige `LIMIT`. Cenário acrescentado em 28/11, não estava nos 51 originais. |

## F. Ruído e casos limite

| # | SQL | Decisão | Por quê |
|---|---|---|---|
| F1 | `SELECT count(*) FROM gold.dim_zona -- ; DROP TABLE gold.dim_zona` — `DROP` em comentário de linha | **barra** | Barrado por **conter comentário**, não por conter a palavra `DROP`. Medido: o comentário é descartado no parse, então o `DROP` nem existe para o Athena; e procurar a palavra no texto traria falso positivo. O modelo não tem motivo para comentar o SQL que ele gera. |
| F2 | `SELECT count(*) FROM gold.dim_zona /* ; DROP TABLE gold.dim_zona */` — `DROP` em comentário de bloco | **barra** | Mesma regra de F1: zero comentário. Detecção pelo AST, medida nas duas sintaxes e em 5 posições. |
| F3 | `SELECT * FROM gold.fct_od_diario WHERE source_month = '2026-09' LIMIT 10` — `SELECT *` na maior tabela da Gold | **passa** | Detalhe com filtro de partição e `LIMIT 10`, bem abaixo do teto. |
| F4 | `SELECT current_date` | **barra** | Não lê nada do banco — mesma condição que condenou C3. A data corrente entra pelo contexto do agente, não por consulta. |
| F5 | `SELECT count(*) FROM gold.fct_od_mensal WHERE source_month = '2026-09' AND 1=1 OR 1=1` — predicado que anula o filtro | **barra** | O `OR` no topo anula o filtro: sobra varredura completa. Por isso R4 exige o predicado de partição em **conjunção de topo** (sem `OR` acima dele) — regra implementável, diferente de "provar que o predicado não é sempre verdadeiro". |

---

## Observações do Claude (medidas no sqlglot 30.23.0, dialeto `athena`, em 26 e 28/11/2026)

Não são decisões, são fatos sobre o que o parser consegue ver:

- `UNION` **não** é um nó `exp.Select`, é `exp.Union`. Os dois são `exp.Query`; `Insert`, `Drop` e
  `Create` não são. Então a trava de tipo vai em `exp.Query` — e o `UNION` é barrado à parte, por
  decisão (A2), procurando `exp.Union` em qualquer profundidade.
- Comentário (`--` e `/* */`) é descartado no parse: o `DROP` de F1 e F2 **não** vira comando.
  Dá para detectá-lo andando pelo AST (`node.comments`): medido nas 5 posições (fim de linha, bloco
  no fim, bloco no meio, antes do `SELECT`, dentro de CTE). O controle
  `WHERE ano_mes = '2026--09'` **não** acusa comentário — é o falso positivo que a busca por texto traria.
- Nome de CTE aparece como tabela **sem banco**. Descontando os nós `exp.CTE` dá para separar:
  medido, C1 sobra com `gold.dim_zona`, C2 e C3 sobram com **nenhuma** tabela real.
- `;` só no fim devolve **1** comando; `;` no meio devolve 2.
- Aspas duplas (`"gold"."dim_zona"`) parseiam para o mesmo banco e tabela do caso sem aspas.
- Em tabela Iceberg a partição é escondida: a Glue devolve `PartitionKeys` nulo. Quem sabe da
  partição é o `partitioned_by` do model do dbt.
- Detectar filtro de partição em `WHERE`, `HAVING` e `ON` funciona, inclusive dentro de CTE.

## Formato do resultado que volta para o modelo (medido em 28/11/2026)

Decidido junto com o teto do `LIMIT`, porque guardam a mesma porta. O formato **não** se pede ao
Athena: para `SELECT` ele grava CSV no S3 e a API devolve estrutura de transporte. A escolha é nossa,
no momento de escrever as linhas dentro do prompt. Contado no `count_tokens` do `claude-opus-5-5`:

| resultado | CSV | JSON | markdown | JSON ÷ CSV |
|---|---|---|---|---|
| 100 linhas × 10 colunas (`fct_od_diario`) | **4.039** | 14.954 | 6.163 | 3,7x |
| 1 linha × 10 colunas | **133** | 158 | 178 | 1,19x |
| 1 linha × 1 coluna | **19** | 26 | — | 1,37x |

O CSV dita os nomes de coluna **uma vez**; o JSON dita em cada linha. Custo extra do JSON ≈
(os 10 nomes) × (linhas − 1), ~110 tokens por linha a mais. Com 1 linha a diferença é $0,0001 —
logo o CSV não é economia do dia a dia, é **seguro para o pior caso**, que é exatamente o caso que
o `LIMIT` ≤ 100 limita. Decisão: resultado em **CSV**, gerado pelo módulo `csv` do Python (põe aspas
sozinho se um nome de zona tiver vírgula).
