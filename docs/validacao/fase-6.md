# Validação — Fase 6 (agente NL2SQL e resumo mensal)

Evidências medidas ao longo da fase. Documento construído durante a fase, não no fim: número que
não foi medido na hora vira número estimado depois.

Regra desta fase, aprendida pagando: **não estimar o que dá para medir.** Quatro estimativas minhas
foram desmentidas por medição até 29/11/2026, e todas na mesma direção — otimistas.

---

## 1. As três camadas do guardrail, cada uma provada separadamente

A spec 1 "a" pede um agente NL2SQL "com guardrails". Guardrail não se prova lendo o código: se
prova tentando passar por ele. As três camadas foram verificadas em 29/11/2026, com a identidade do
agente (`AWSReservedSSO_RideshareAgenteGold_c44188b7ea35668e`), em chamadas de leitura sem custo.

### 1.1 Camada 1 — a identidade (`RideshareAgenteGold`)

| tentativa | resultado | o que prova |
|---|---|---|
| `glue get-database --name gold` | `gold` | o agente alcança a Gold |
| `glue get-database --name silver` | **`AccessDeniedException`** — "no identity-based policy allows the glue:GetDatabase action" | SQL que cite a Silver é negado pela AWS, **mesmo que o validador falhe** |
| `athena get-work-group rideshare-agente` | `rideshare-agente  1073741824` | o workgroup existe e o teto é 1 GiB **exato** |
| `athena get-work-group rideshare-bi` | **`AccessDeniedException`** | o agente não alcança o workgroup do Power BI; o teto de um não protege o outro |

Nuance importante, para a camada não ser confundida com outra: `glue get-tables --database-name gold`
devolve **16** tabelas, não 10. A política concede `table/gold/*`. **A restrição às 10 tabelas do
núcleo é da camada 3** (prompt e validador), não do IAM. As camadas não são cópias uma da outra.

### 1.2 Camada 2 — o teto de bytes do workgroup

Confirmado na AWS acima: `BytesScannedCutoffPerQuery = 1073741824` (1 GiB). Não exercitado contra
uma consulta de verdade até 29/11/2026 — exercitar exigiria escrever de propósito uma consulta que
varre mais de 1 GiB, o que é gasto deliberado. Fica anotado como **não verificado em execução**.

### 1.3 Camada 3 — o validador de SQL

52 cenários decididos pelo Ronald em 27 e 28/11/2026 (13 passa, 39 barra), em
[`docs/cenarios-validador-sql.md`](../cenarios-validador-sql.md), cada um virado em teste.

Evidência de que a camada 3 funciona em produção, não só em teste — os bytes varridos das duas
primeiras perguntas reais (29/11/2026):

| pergunta | tabela | MB varridos |
|---|---|---|
| take rate de setembro de 2026 | `fct_demanda_zona_hora` | **2,7 MB** |
| corridas de agosto de 2026 | `fct_demanda_zona_hora` | **0,4 MB** |

Comparar com o incidente de 26/11/2026, **antes** de a regra R4 existir: na primeira chamada real
da API, o modelo escreveu um take rate com a fórmula correta e filtrou por `hora_embarque` em vez
de `source_month` — SQL válido que abriu os 33 meses para responder sobre um. A R4 é a diferença
entre 2,7 MB e uma varredura da tabela inteira.

#### A forma do dicionário de partições em produção ≠ a do fixture

Descoberto em 29/11/2026, numa rodada seca do `perguntar.py`. O fixture dos testes tem **10**
chaves (as 6 dimensões com lista vazia); o `contexto.ler_particoes` devolve **4** em produção,
porque por desenho não inclui tabela sem `partitioned_by`.

Os 52 cenários foram rodados nas duas formas e comparados veredito por veredito:
**zero divergência**. "Dimensão com lista vazia" e "dimensão ausente do dicionário" significam a
mesma coisa para a R4. Agora com teste permanente, para que usar as chaves do dicionário como lista
de tabelas permitidas (trabalho da R3, pelo `config.TABELAS_NUCLEO`) não passe verde no teste e
barre as 6 dimensões em produção.

---

## 2. A conferência de números: o agente contra o Power BI (29/11/2026)

É a prova que mais importa da fase, e ela não é sobre o agente: é sobre **duas implementações
independentes da mesma fórmula chegarem ao mesmo número**.

| caminho | como calcula | resultado |
|---|---|---|
| **Power BI** (Fase 4) | medida DAX, escrita pelo Ronald a partir da fórmula do `_gold.yml` | **22,36%** |
| **Agente** (Fase 6) | SQL escrito pelo modelo, validado pela camada 3, executado no Athena | `0.2236326527629818` → **22,36%** |

As duas pontas saem da **fonte única** (spec 2.5): o bloco `metricas` do
`dbt/models/marts/_gold.yml`, na `fct_demanda_zona_hora`:

```yaml
take_rate:
  formula: "(sum(tarifa_base_total) - sum(repasse_motorista_total)) / sum(tarifa_base_total)"
  cuidado: "Razão das SOMAS, nunca média de take rates. Só corridas com tarifa > 0."
```

O SQL que o modelo escreveu é **idêntico à fórmula, caractere por caractere**, com o filtro de
partição que a R4 exige:

```sql
SELECT (SUM(tarifa_base_total) - SUM(repasse_motorista_total)) / SUM(tarifa_base_total) AS take_rate
FROM gold.fct_demanda_zona_hora WHERE source_month = '2026-09'
```

**Escopo honesto desta prova:** as duas pontas concordam até a precisão exibida (4 dígitos
significativos). O relatório mostra 22,36% arredondado e o agente devolveu o float completo; não
foi comparado dígito a dígito além disso.

E o que isso prova, exatamente: que a fonte única de métricas **é** única na prática, não só no
desenho. Um LLM escrevendo SQL do zero chegou ao mesmo número que uma medida DAX escrita por uma
pessoa meses antes, porque as duas leem a mesma definição.

### 2.1 As frases da resposta também vieram do dicionário

Checado contra o `_gold.yml` em 29/11/2026, porque "parece invenção" não é o mesmo que "é invenção":

| frase na resposta | origem |
|---|---|
| "corridas válidas" | nome da métrica `corridas_validas` no `_gold.yml` |
| "corridas com tarifa válida" | texto do `cuidado` da métrica `take_rate` |

Nenhuma alucinação nas duas primeiras perguntas reais.

---

## 3. O custo por pergunta, medido (29/11/2026)

Modelo `claude-opus-5-5`, esforço `medium`, prefixo de 15.216 caracteres (~6.630 tokens na medição;
~7.280 depois das duas regras novas de 29/11).

| | pergunta 1 (cache frio) | pergunta 2 (cache morno) |
|---|---|---|
| chamadas à API | 2 | 2 |
| entrada não cacheada | 229 | 196 |
| escrita de cache | 6.630 | 0 |
| **leitura de cache** | 6.630 | **13.260** |
| saída (inclui raciocínio) | 181 | 442 |
| **custo** | **$0,03901** | **$0,01228** |

**Custo por pergunta: $0,02564.** A estimativa anterior era ~$0,008 — errada por 3,2×.

### 3.1 Onde o dinheiro vai, no estado estável

Abrindo a pergunta 2, que é o caso que se repete:

| ponta | tokens | custo | fatia |
|---|---|---|---|
| **saída** | 442 | $0,00884 | **72%** |
| leitura de cache | 13.260 | $0,00265 | 22% |
| entrada nova (o CSV) | 196 | $0,00078 | 6% |

O erro da estimativa não foi no cache — o cache funcionou como projetado, e a pergunta 2 custou
**3,2× menos** que a 1. O erro foi em **qual ponta domina**: a saída custa $20/M, ou seja **100× o
preço da leitura de cache por token**. São 442 tokens de saída onde a resposta visível tem ~40; o
resto é raciocínio, numa tarefa cuja instrução diz "NÃO CALCULE NADA".

### 3.2 Por que não baixar o esforço na chamada 2 (resolvido por aritmética, sem medir)

O único jeito de cortar a saída é reduzir o `effort`, que é parâmetro por chamada. Esforço diferente
muda a chave do cache: a chamada 2 passaria a pagar escrita (6.630 × $5/M = **$0,0332**) em vez de
leitura (**$0,00133**), para economizar ~$0,006 de saída. Fica **5× pior**. Decidido: esforço
idêntico nas duas chamadas.

### 3.3 O cache, confirmado

`cache_read_input_tokens = 13.260` na pergunta 2 — as duas chamadas leram o prefixo que a pergunta 1
escreveu. É a prova de que o bloco `system` sai idêntico byte a byte entre as chamadas e entre as
perguntas. O `perguntar.py` falha com código 1 se isso deixar de acontecer, porque **cache que não
acerta não dá erro: só fatura 25× mais alto.**

### 3.4 Orçamento das perguntas-ouro

30 perguntas seguidas, com cache morno: ~**$0,40**. Crédito disponível: $10, com recarga automática
desligada de propósito (saldo baixo = HTTP 400 e falha alta, em vez de gasto silencioso).

---

## 4. Defeitos encontrados pela medição, e o que foi feito

| defeito | onde apareceu | conserto |
|---|---|---|
| `0.2236326527629818` na resposta | 1ª medição real | a conversão de unidade passou para o SQL (`round(x * 100, 2)`), que é o único lugar onde calcular é permitido e auditável. A regra anti-alucinação **proíbe** o modelo de converter |
| markdown (`**20491199**`) na resposta | 1ª medição real | proibido na TAREFA 2: a resposta é lida em terminal e em app |
| fronteira "formatar × calcular" indefinida | consequência do conserto acima | regra escrita e verificável: se os **dígitos** são os mesmos, na mesma ordem, é formato e pode (`20.491.199`); se algum dígito muda, aparece ou desaparece, é cálculo (`20,5 milhões`) |
| `cut -d= -f2` corta a chave ao meio | ao tirar o `export` da mão | o `perguntar.py` lê o `airflow/.env` com `split("=", 1)`. A chave do projeto não tem `=`, então o comando anterior funcionava por sorte |
| rótulo do prefixo na tela da confirmação | rodada seca | mostrava só o contexto (11.717) quando o pago é o `system` inteiro (15.216) |

---

## 5. Cobertura de testes (29/11/2026)

| arquivo | testes | o que garante |
|---|---|---|
| `test_llm_contexto.py` | 26 | o dicionário de dados reflete o `_gold.yml` e a Glue (8 são de contrato, com `skipif`: só o Mac alcança o `dbt/`) |
| `test_llm_validador.py` | 57 | os 52 cenários + a equivalência das duas formas do dicionário de partições |
| `test_llm_prompt.py` | 26 | a fronteira do cache, o determinismo do prefixo, instrução e validador em sincronia |
| `test_llm_athena.py` | 28 | execução só do que foi aprovado, teto de linhas, erro da AWS chegando inteiro |
| `test_llm_agente.py` | 31 | o laço, as 4 saídas sem resposta e quantas chamadas pagas cada caminho gasta |
| **total** | **168** | zero chamada real à API ou à AWS |

Conferidos nas duas pontas pelo [`scripts/testar.sh`](../../scripts/testar.sh), que cruza
contêiner e Mac por identificador de teste e **reprova quem ficou sem resposta nos dois lugares**.
