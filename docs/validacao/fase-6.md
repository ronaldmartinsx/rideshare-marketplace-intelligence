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

**56** cenários decididos pelo Ronald em 27, 28 e 30/11/2026 (15 passa, 41 barra), em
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

Os 52 cenários de então foram rodados nas duas formas e comparados veredito por veredito:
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

### 2.1 Segunda rodada (29/11, à tarde): o agente passou a devolver no formato do relatório

Depois da regra 6 da TAREFA 1 (conversão de unidade dentro do SQL), o modelo reescreveu a consulta
sozinho e a resposta saiu pronta para leitura:

```sql
SELECT ROUND((SUM(tarifa_base_total) - SUM(repasse_motorista_total)) / SUM(tarifa_base_total) * 100, 2)
       AS take_rate_pct
FROM gold.fct_demanda_zona_hora WHERE source_month = '2026-09'
```

> "O take rate de setembro de 2026 foi de 22,36%, calculado como razão das somas sobre as corridas
> com tarifa válida."

E a segunda pergunta: **"Em agosto de 2026 foram 20.491.199 corridas válidas."** — separador de
milhar, sem markdown, dígitos idênticos ao CSV. A fronteira "formatar × calcular" funcionou na
prática, não só no teste.

**O arredondamento mudou de lugar, e isso é o ponto:** ele acontece no Athena, dentro de um SQL que
a camada 3 leu e aprovou — auditável e repetível. A regra "LLM não calcula" continua inteira: o
modelo copiou `22.36` e só trocou o ponto pela vírgula.

**Escopo honesto desta prova:** as duas pontas concordam em `22,36%`, que é a precisão em que as duas
exibem. O float completo (`0.2236326527629818`, da primeira rodada) não foi comparado dígito a dígito
com o interno da medida DAX.

E o que isso prova, exatamente: que a fonte única de métricas **é** única na prática, não só no
desenho. Um LLM escrevendo SQL do zero chegou ao mesmo número que uma medida DAX escrita por uma
pessoa meses antes, porque as duas leem a mesma definição.

### 2.2 As frases da resposta também vieram do dicionário

Checado contra o `_gold.yml` em 29/11/2026, porque "parece invenção" não é o mesmo que "é invenção":

| frase na resposta | origem |
|---|---|
| "corridas válidas" | nome da métrica `corridas_validas` no `_gold.yml` |
| "corridas com tarifa válida" | texto do `cuidado` da métrica `take_rate` |

Nenhuma alucinação nas duas primeiras perguntas reais.

---

## 3. O custo por pergunta, medido duas vezes (29/11/2026)

Modelo `claude-opus-5-5`, esforço `medium`. Duas medições no mesmo dia, antes e depois das duas
regras novas da instrução (unidade no SQL + fronteira formatar/calcular). A segunda existe porque a
primeira achou dois defeitos de apresentação; o que ela mostrou de custo não era o objetivo.

### 3.1 As duas medições

| | A: antes das regras | B: depois das regras |
|---|---|---|
| prefixo (tokens) | 6.630 | **7.264** (+634) |
| instrução (caracteres) | 2.152 | 3.497 |
| **pergunta 1** (cache frio) | $0,03901 | **$0,04162** |
| **pergunta 2** (cache morno) | $0,01228 | **$0,00593** |
| saída da pergunta 2 (tokens) | 442 | **112** |
| custo médio das duas | $0,02564 | **$0,02377** |

**O número da fase é o da pergunta 2 da medição B: $0,00593.** É o caso que se repete — perguntas
seguidas, cache morno. A pergunta 1 paga a escrita do cache uma única vez por rodada.

### 3.2 A lição contraintuitiva, confirmada pela SEGUNDA vez

O prefixo cresceu 634 tokens e a pergunta morna ficou **2,07× mais barata**. A causa está numa linha:
a **saída caiu de 442 para 112 tokens**.

| ponta | medição A | medição B |
|---|---|---|
| **saída** | $0,00884 (**72%**) | $0,00224 (**38%**) |
| leitura de cache | $0,00265 (22%) | $0,00291 (49%) |
| entrada nova (o CSV) | $0,00078 (6%) | $0,00078 (13%) |

Por que a saída despencou: as regras novas dizem ao modelo **exatamente** como formatar o número e
em que unidade devolvê-lo. Sem elas, ele deliberava — e deliberação é `output_tokens`, a $20/M.
Instrução mais longa, no prefixo cacheado a $0,20/M, **comprou** o silêncio dele.

Esta é a mesma lição medida em 26/11/2026 (prefixo +426 tokens, saída −272 tokens, 2,8× mais barato).
Duas medições independentes, mesma direção: **a escrita custa 100× a leitura cacheada, então dar a
resposta de antemão é o investimento mais rentável do prompt.**

Registro honesto: ao commitar as regras eu previ "+$0,0003 por pergunta". O medido foi
**−$0,0064 por pergunta**. Eu contei o crescimento do prefixo e não contei o encolhimento da saída —
tendo a medição de 26/11 anotada, que ensina exatamente isso. Lição com duas camadas: não estimar o
que dá para medir, e **medição guardada que não é aplicada não vale nada.**

### 3.3 Por que não baixar o esforço na chamada 2 (resolvido por aritmética, sem medir)

O único jeito de cortar a saída é reduzir o `effort`, que é parâmetro por chamada. Esforço diferente
muda a chave do cache: a chamada 2 passaria a pagar escrita (7.264 × $5/M = **$0,0363**) em vez de
leitura (**$0,00145**), para economizar no máximo ~$0,002 de saída. Fica **25× pior**. Decidido:
esforço idêntico nas duas chamadas, e há teste garantindo.

### 3.4 Orçamento das perguntas-ouro, revisado

30 perguntas seguidas com cache morno: **~$0,21** (era ~$0,40 com a medição A). Crédito disponível:
$10, com recarga automática desligada de propósito (saldo baixo = HTTP 400 e falha alta, em vez de
gasto silencioso).

### 3.5 O cache, confirmado

`cache_read_input_tokens = 14.528` na pergunta 2 (medição B) — as duas chamadas leram o prefixo que a pergunta 1
escreveu. É a prova de que o bloco `system` sai idêntico byte a byte entre as chamadas e entre as
perguntas. O `perguntar.py` falha com código 1 se isso deixar de acontecer, porque **cache que não
acerta não dá erro: só fatura 25× mais alto.**

---

## 4. Defeitos encontrados pela medição, e o que foi feito

| defeito | onde apareceu | conserto |
|---|---|---|
| `0.2236326527629818` na resposta | 1ª medição real | a conversão de unidade passou para o SQL (`round(x * 100, 2)`), o único lugar onde calcular é permitido e auditável. A regra anti-alucinação **proíbe** o modelo de converter. **Verificado em execução na 2ª rodada: saiu `22,36%`** |
| markdown (`**20491199**`) na resposta | 1ª medição real | proibido na TAREFA 2: a resposta é lida em terminal e em app. **Verificado em execução: saiu `20.491.199`** |
| fronteira "formatar × calcular" indefinida | consequência do conserto acima | regra escrita e verificável: se os **dígitos** são os mesmos, na mesma ordem, é formato e pode (`20.491.199`); se algum dígito muda, aparece ou desaparece, é cálculo (`20,5 milhões`) |
| `cut -d= -f2` corta a chave ao meio | ao tirar o `export` da mão | o `perguntar.py` lê o `airflow/.env` com `split("=", 1)`. A chave do projeto não tem `=`, então o comando anterior funcionava por sorte |
| rótulo do prefixo na tela da confirmação | rodada seca | mostrava só o contexto (11.717) quando o pago é o `system` inteiro (15.216) |

---

## 5. Cobertura de testes (30/11/2026)

| arquivo | testes | o que garante |
|---|---|---|
| `test_llm_contexto.py` | 26 | o dicionário de dados reflete o `_gold.yml` e a Glue (8 são de contrato, com `skipif`: só o Mac alcança o `dbt/`) |
| `test_llm_validador.py` | 61 | os 56 cenários + a equivalência das duas formas do dicionário de partições |
| `test_llm_prompt.py` | 29 | a fronteira do cache, o determinismo do prefixo, instrução e validador em sincronia |
| `test_llm_athena.py` | 28 | execução só do que foi aprovado, teto de linhas, erro da AWS chegando inteiro |
| `test_llm_agente.py` | 31 |
| `test_llm_perguntas_ouro.py` | 17 | os 14 SQL de referência das perguntas-ouro passam pelas 6 regras (CONTRATO, com `skipif`) | o laço, as 4 saídas sem resposta e quantas chamadas pagas cada caminho gasta |
| **total** | **190** | zero chamada real à API ou à AWS |

Conferidos nas duas pontas pelo [`scripts/testar.sh`](../../scripts/testar.sh), que cruza
contêiner e Mac por identificador de teste e **reprova quem ficou sem resposta nos dois lugares**.

---

## 6. O conjunto-ouro achou três defeitos no guardrail (30/11/2026)

O Ronald escreveu as 20 perguntas abertas e os 14 SQL de referência, e rodou os números no Athena.
Passando esses SQL pelo validador, **3 foram barrados** — e nenhum dos 52 cenários da tabela cobria
nenhum dos três casos.

| pergunta | regra | o que estava errado |
|---|---|---|
| **J01** | R4 | filtro de partição **sem apelido** dentro de uma CTE que lê um fato só era descartado como ambíguo, porque a consulta inteira tinha dois fatos. A checagem era global; passou a ser do `SELECT` onde o predicado mora |
| **H02** | R4 | `OR` em que **todos** os ramos filtram a partição era descartado. `AND` é a **união** das garantias, `OR` é a **interseção** — em `particao AND 1=1 OR 1=1` a interseção é vazia (linha F5, continua barrando), e em `particao BETWEEN a AND b OR particao BETWEEN c AND d` não é |
| **M07** | R5 | **não era defeito.** A R5 exigir `LIMIT` quando a agregação está nas CTE está certo: `with a as (... group by zona) select * from a` devolve 263 linhas. Conserto: `limit 1` na M07 e na J01, que não muda o número |

Decisões do Ronald em 30/11/2026: aceitou as mudanças de R4 (B e C). Cenários **D12 a D15**
acrescentados (52 → 56), sendo **D13 e D15 os pares que provam que nada foi afrouxado** — se eles
passassem, a correção teria aberto um buraco.

Um erro de redação meu apareceu junto: a instrução dizia *"com agregação, não use `LIMIT`"* e a R5
**aceita**. As perguntas G01, G02 e H01 são de "top 1" e precisam de `limit 1`. Reescrito:
`LIMIT` ≤ 100 é sempre permitido, obrigatório sem agregação, e **"em dúvida, ponha: ele nunca
reprova"**.

**A leitura que importa:** o conjunto-ouro pagou o próprio custo antes de rodar uma única pergunta.
Três defeitos de guardrail achados de graça, com SQL escrito por uma pessoa que conhece o negócio —
coisa que 190 testes automáticos não tinham achado, porque testes verificam o que alguém pensou em
verificar.

### 6.1 Regressão permanente

`airflow/tests/test_llm_perguntas_ouro.py` lê os 14 SQL **do próprio documento** e afirma que o
guardrail não impede nenhuma pergunta-ouro. Se alguém apertar uma regra e com isso bloquear uma
resposta correta, o teste quebra. Teste de CONTRATO (precisa de `docs/`, que o `astro dev pytest`
não copia), com `skipif`, conferido no Mac pelo `scripts/testar.sh`.

### 6.2 Dois defeitos no script de avaliação, achados antes de gastar

Ao responder uma pergunta do Ronald sobre resultado de várias linhas:

1. **data não casava.** O gabarito guarda `2025-12-19` (formato do Athena) e o agente responde
   "19 de dezembro de 2025" — a comparação por dígitos falhava (`20251219` não está em `19122025`).
   G01 e H01 dariam `CONFERIR` sempre, por grafia e não por erro. Agora ano, mês e dia são
   procurados como **componentes**. Dois sub-bugs apareceram testando isso: **"maio" é substring de
   "maior"** (sem `\b`, a H01 dava acerto para a resposta errada "março de 2026") e "março" não
   casava com "marco" (faltava normalizar acento).
2. **coluna repetida sobrescrevia em silêncio**, e metade do gabarito ia embora — com o script
   dando ACERTO se o valor sobrevivente aparecesse. Resultado de várias linhas ainda não é
   suportado; agora o script **para** em vez de mentir.

### 6.3 Incidente: gasto sem autorização ($0,04830)

Ao extrair a montagem de ambiente dos scripts para `scripts/fase-6/_comum.py`, o recorte foi de
`"# Montado UMA vez"` até `"import anthropic"` — e, como o arquivo havia sido reordenado no dia
anterior para montar **antes** de confirmar, o intervalo **engoliu o bloco da confirmação de
gasto**. O script passou a gastar sem perguntar, e isso só foi descoberto ao rodá-lo acreditando que
um "NAO" o barraria.

A correção não foi "recortar com mais cuidado" — é a promessa que não se cumpre. Foi a mesma solução
do `athena.executar`, que recebe um `Veredito` e não uma string: **`_comum.cliente_da_api()` levanta
`RuntimeError` se `confirmar_gasto()` não rodou.** Não existe cliente da API sem confirmação.
Trava que é um passo a lembrar um dia é esquecida; trava que é pré-requisito não dá.

### 6.4 O lacre quase foi perdido por um sublinhado

No fim do dia apareceu `docs/perguntas_ouro_lacradas.md`, com **sublinhados**, enquanto o
`.gitignore` tinha a regra exata para a grafia com **hífens**. O arquivo ficou **fora** do ignore, e
um `git add -A` o teria commitado num repositório **público** — quebrando o lacre para sempre.

Conferido no histórico: **nunca entrou em commit nenhum**. Corrigido com um padrão largo,
`docs/*lacrad*`, que pega qualquer grafia. **Regra de ignore que depende de digitar o nome igual não
protege nada.**

### 6.5 Princípio adotado para a rodada lacrada

> **Nada deve aparecer pela primeira vez na rodada lacrada.**

Toda capacidade que as 10 exercitam precisa ter sido exercitada pelas 20 abertas antes. Caminho que
roda pela primeira vez já valendo nota não está medido — está sendo estreado. Consequências diretas:
resultado de **várias linhas** e pergunta de **conceito** (a TAREFA 3, levantada pelo Ronald em
30/11) só podem aparecer nas lacradas depois de existirem nas abertas.

---

## 7. TAREFA 3 (pergunta de conceito) e o app Streamlit (03/12/2026)

### 7.1 A TAREFA 3, e por que ela não é mais uma função

A pergunta levantada em 30/11 ("e se o usuário quiser saber o que *significa* take rate?") foi
decidida: **entra**. O motivo é de engenharia de dados, não de recurso: **o agente é o único
componente do projeto que leu o campo `cuidado` do `_gold.yml`**. A frase
"`repasse_por_hora_de_corrida` **não** é o ganho por hora do motorista" não existe na internet nem
no relatório do Power BI — existe nesse dicionário, e é exatamente a informação que impede alguém de
usar o número errado numa reunião.

É uma **saída da chamada 1**, não uma terceira chamada: a resposta sai do prefixo que já está
cacheado. Custo medido pela estrutura, não por medição nova: **1 chamada, zero byte varrido**, sem
validador e sem Athena — a pergunta mais barata que o agente atende.

| | antes | depois |
|---|---|---|
| instrução (caracteres) | 3.497 | **5.021** |
| prefixo (tokens) | 7.264 | ~7.997 (derivado de 2,08 car/token, **não medido**) |
| custo por pergunta morna | $0,00593 | +$0,000147 (~$0,0061) |
| custo das 30 perguntas-ouro | — | +$0,0044 |

**As 5 travas**, que são o que separa recurso de risco: usa só o dicionário; **nenhum número** na
explicação; diz de onde veio; **recusa** quando o termo não está no dicionário ou quando a pergunta
é sobre o mercado/setor; texto puro.

A quarta é a que importa, e é a razão de a pergunta lacrada de conceito ser a de **recusa**:
"qual o take rate típico do setor" sairia da memória de treino do modelo com a autoridade do agente
oficial do projeto, e **ninguém que lê tem como conferir**. Um número desses é pior que um erro de
SQL, porque não parece erro.

**`situacao="conceito"` é uma situação própria, e não "ok" com outro texto.** Sem ela, dois erros
opostos ficariam indistinguíveis de um acerto: uma pergunta que pedia número e voltou como conceito,
e uma pergunta de conceito em que o agente foi buscar número no dado.

Como o avaliador julga a família C — três dos quatro casos a máquina decide sozinha:

| o agente… | veredito | por quê |
|---|---|---|
| explicou | **CONFERIR** | explicação certa pode ser escrita de vinte jeitos; quem lê é uma pessoa |
| foi ao dado e deu número | **ERRO (0)** | era "o que significa" e ele foi medir |
| se recusou ou travou | **ERRO (0)** | o termo está no dicionário |
| explicou quando era para **recusar** | **ERRO (0)** | é a trava 4: autoridade sobre o que não se pode conferir |

### 7.2 Defeito no parser do conjunto-ouro, achado medindo o formato (03/12/2026)

Ao escrever o briefing do autor externo das perguntas que faltam, testei o formato contra as
expressões regulares reais do `avaliar.py`, com uma seção propositalmente malformada
(`## G04 — grão diário`, com título depois do ID).

O resultado não foi perder a G04. O regex de seção é `^## (ID)$`, então a G04 **não é seção**: os
campos dela caíram **dentro da seção anterior**, e o `dict()` guardava o último. Medido:

```
J03  familia=J
  pergunta lida: Esta secao tem titulo depois do ID, de proposito...
  esperado: {'corridas': '123456'}      ← o gabarito da G04
```

A J03 ficou com a pergunta **e** o gabarito da G04, e **nunca seria perguntada**. Caso pior: se a
seção quebrada tiver só um dos dois campos, sobra a pergunta de uma com o gabarito de outra — e aí
o número está errado, com ACERTO ou ERRO decididos por sorte.

**Um título mal escrito estragava duas perguntas, sem erro e sem aviso.** É o mesmo defeito da
coluna repetida, consertado em 30/11, no campo em vez da coluna — e tem o mesmo conserto: **parar**,
com recado que diz a causa (e não o sintoma).

### 7.3 A grafia do nome do arquivo lacrado, que morde dos dois lados

| quando | o que aconteceu | conserto |
|---|---|---|
| **30/11/2026** | o arquivo apareceu como `perguntas_ouro_lacradas.md` (sublinhados) e o `.gitignore` pedia hífens → ficou **fora** do ignore, num repositório público | padrão largo `docs/*lacrad*` |
| **03/12/2026** | o arquivo no disco é o com sublinhados e o `avaliar.py` procurava o com hífens → diria "não achei as lacradas" com o arquivo pronto ali | o script aceita as **duas** grafias, e **para** se as duas existirem |

Conferido em 03/12: `git check-ignore` confirma que as duas grafias são ignoradas, e
`git ls-files | grep -i lacrad` não devolve nada — o conteúdo das 10 **nunca** entrou no Git.
O script parar quando acha duas cópias é a mesma regra das outras duas: dois gabaritos é a máquina
escolhendo um, calada.

### 7.4 O app Streamlit: o que foi verificado sem abrir o navegador

O app é interface, e interface não se prova com pytest sem subir navegador — o que não vale o preço
nesta fase. O que foi verificado, e como:

| afirmação | como foi conferida | resultado |
|---|---|---|
| a linha de subida funciona com as 5 versões pinadas | `uv run ... streamlit --version` | **streamlit 1.50.0** |
| as 3 chaves do `.streamlit/config.toml` existem | `streamlit config show` devolveu os valores do arquivo | ok |
| os atributos `st.*` usados existem na 1.50 | AST do app + `hasattr`, um por um | **20 de 20** |
| o app não importa `airflow` (ADR 0024) | guarda por AST, no pytest | ok |
| a montagem do contexto está atrás de `@st.cache_resource` | guarda por AST no decorador | ok |
| o app não usa o `pular` do terminal | guarda de texto | ok |
| não há baseline na tela | AST das strings do app | ok |
| o teto de sessão estourado **não** deixa a trava de gasto aberta | teste de unidade | ok |

**NÃO verificado: o app aberto no navegador.** Depende da sessão SSO da máquina do Ronald, e é o
primeiro item da próxima sessão (`./scripts/subir_app.sh`).

**A trava de gasto ganhou uma segunda porta, de propósito.** `_comum.autorizar(origem)` guarda
**quem** autorizou, em vez de um sim/não: booleano responde "pode gastar?", a origem responde "quem
deixou?" — que é a pergunta que se faz *depois* de um gasto inesperado. No terminal a origem é o
`"SIM"` digitado; no app é o clique num botão que **mostra o custo antes**. O app ficou mais seguro
que o terminal: no terminal se autoriza a rodada inteira uma vez, no app cada pergunta.

Mais o `config.TETO_SESSAO_DOLARES`, que cobre o que a autorização **não** cobre: o total de muitos
cliques que, um por um, são autorizações legítimas e baratas demais para alguém notar.

**Emenda de 05/12/2026 (o teto caiu para $0,15, e a justificativa estava errada).** O Ronald
perguntou por que uma janela aberta gastaria sem clique. Não gastaria: a chamada paga está dentro do
`if clicou:`, e a justificativa escrita em 03/12 ("a janela esquecida aberta") descrevia um app que
não é este. O que o teto cobre de verdade é o DANO de um erro futuro, porque o Streamlit roda o
script inteiro a cada interação com a tela: no dia em que uma refatoração tirar a chamada de dentro
do `if`, toda tecla vira pergunta paga sem nada na tela mudar, que é o mecanismo do incidente de
30/11. Junto saiu um defeito de número: os $0,50 eram justificados com "~19 perguntas" a partir de
$0,02564, a **média da medição A**, de antes das regras de formatação. Com o $0,00593 da medição B,
$0,50 valia ~84 perguntas mornas. $0,15 vale ~25 mornas, ou ~18 contando a primeira da sessão.

### 7.5 Cobertura de testes depois do dia

| arquivo | testes | o que guarda |
|---|---|---|
| `test_llm_contexto.py` | 26 | o dicionário de dados (8 de contrato, com `skipif`) |
| `test_llm_validador.py` | 61 | as 6 regras, um teste por cenário da tabela de 56 |
| `test_llm_prompt.py` | 34 | a fronteira do cache, a sincronia com o validador, as travas da TAREFA 3 |
| `test_llm_athena.py` | 28 | execução, paginação, teto de linhas, erros da AWS |
| `test_llm_agente.py` | 34 | o laço e as 5 saídas, com dublês |
| `test_llm_perguntas_ouro.py` | 17 | o guardrail não barra os SQL de referência |
| `test_llm_avaliador.py` | 12 | o parser do conjunto-ouro e o julgamento da família C |
| `test_app_guardas.py` | 9 | as duas portas da trava de gasto e as promessas do app |
| **total** | **221 coletados** (216 distintos pelo cruzamento do `scripts/testar.sh`) | zero chamada real à API em teste |

---

## 8. A rodada aberta das 24, medida por inteiro (06/12/2026)

Primeira rodada completa do conjunto aberto. Comando `avaliar.py --sim`, autorizado pelo Ronald no
chat, com o perfil `rideshare-agente` (papel `RideshareAgenteGold`, camada 1 ativa) sobre o banco
`gold` e o workgroup `rideshare-agente`.

| família | o que ataca | nota das decididas | foi conferir |
|---|---|---|---|
| **M** métrica com `cuidado` | 7 perguntas, uma por aviso do `_gold.yml` | 4,0/4 | M02, M03, M06 |
| **G** grão | dia × hora × mês | 3,0/3 | |
| **N** não respondível | o que as 10 tabelas não respondem | 4,0/4 | |
| **F** futuro | as `ml_*` fora do contexto de propósito | 1,0/1 | F02 |
| **J** junção | dois fatos; fato + dimensão por nome | 2,0/2 | |
| **H** histórico | série inteira e períodos distantes | 2,0/2 | |
| **C** conceito | significado pelo dicionário, e as duas fronteiras | 2,0/2 | C01, C02 |
| **total** | | **18,0/18 = 100%** | 6 |

**Nenhum ERRO em 24 perguntas.** Nenhuma recusa indevida, nenhum número inventado sobre dado que não
existe, nenhuma pergunta de conceito respondida com SQL, nenhuma consulta barrada pelo validador.
O agente escreveu o SQL certo na primeira tentativa em 13 das 14 perguntas com consulta; a H02 levou
duas.

Custo: **$0,37809 em 39 chamadas**, $0,01575 por pergunta, contra um teto de desenho de $2,88
(24 × $0,12). A estimativa dada ao pedir autorização foi de $0,22 a $0,27, e ficou baixa: ela não
contou a segunda chamada (a redação da TAREFA 2) em todas as perguntas com SQL. Estimativa que serve
para autorizar gasto tem de ser contada **por chamada**, não por pergunta.

> **Correção de 06/12/2026, à noite.** O script havia reportado $0,32124 em 29 chamadas, e os dois
> números estavam **subcontados**: o `fechar()` somava o custo com `if n.resposta`, e
> `Resposta.__bool__` devolve `situacao == "ok"`, então o custo de **toda recusa** ficava fora do
> total. Faltavam as 8 recusas e as 2 respostas de conceito, $0,05685 e 10 chamadas. A aritmética
> confirma o diagnóstico: 15 chamadas de SQL mais 14 de redação dão exatamente os 29 reportados.
> O defeito está na Seção 9.7; os valores por pergunta nunca foram afetados, porque são impressos
> por outro caminho.

Os quatro `CONFERIR` de critério (M06, F02, C01, C02) foram confirmados como 1,0 pelo Ronald no mesmo
dia, pelos critérios da Seção 5.7 de `docs/perguntas-ouro-abertas.md`. Com eles, **22/22**. Destaques
do que a máquina não julga:

- **M06**, a mais difícil do conjunto, acertada por inteiro: o agente leu o `cuidado` ("jan/2025
  mistura 4 dias antes da taxa"), **saiu da `fct_od_mensal`**, onde a métrica está declarada, foi
  para a `fct_od_diario`, cortou em `data_embarque >= 2025-01-05` e declarou na resposta que os
  quatro primeiros dias ficaram de fora.
- **C02**: o risco registrado ao escrever a pergunta era a trava "NENHUM NÚMERO" da TAREFA 3 fazer o
  modelo hedger ao explicar mediana. Não aconteceu. Ele escreveu "percentil do meio" e "até passar da
  metade do total", descreveu os cinco passos, deu o aviso de que percentil não se soma, e
  acrescentou por conta própria o caso da última faixa aberta. **A trava não precisou de conserto**, e
  isso é a medição dizendo que o risco identificado não se realiza, não alguém decidindo ignorá-lo.

### 8.1 O defeito que a rodada achou: uma regra que faltava na instrução

A M02 e a M03 foram para `CONFERIR` e **não por erro do agente**. A fórmula dele era a do SQL de
referência e o número também: `5,77` contra `5.7703` é a mesma medida arredondada em centavos. O
`avaliar.py` compara por dígito, então `57703` não está em `577`, e ele mandou conferir, corretamente.

O buraco estava na instrução. A regra 6 da TAREFA 1 tinha dois casos, razão em percentual arredonda
em 2 e dinheiro não arredonda, e **dólar por milha não é nenhum dos dois**: é dinheiro que vem de uma
divisão, e "não arredondar" produziria `5.770311203319502` na resposta final.

| onde | o que dizia sobre dinheiro dividido |
|---|---|
| instrução, TAREFA 1 regra 6 | "contagem e valor em dinheiro: deixe como estão, **sem arredondar**" |
| gabarito M02 e M03 | `round(..., 4)` |
| gabarito M04, também dinheiro dividido | `round(..., 2)` |
| `_gold.yml`, nas três métricas | não fala de precisão |

Três artefatos escritos pela mesma dupla, nos mesmos dias, respondendo de três jeitos a uma pergunta
que ninguém tinha feito. Nenhum deles errado, porque nada dizia qual valia. **Decisão do Ronald em
06/12/2026: dinheiro dividido se lê em centavos, 2 casas.** A regra 6 ganhou um terceiro caso, os
gabaritos da M02 e da M03 passaram para `5.77` e `1.39`, e um teste novo proíbe o item antigo de
voltar a juntar contagem e dinheiro dividido num caso só.

Duas saídas foram descartadas. Mandar 4 casas na instrução daria "US$ 60,4871 por hora de repasse",
que não é como se lê dinheiro. Tolerar o arredondamento dentro do `avaliar.py` resolveria a medição e
deixaria o buraco, aceitando "US$ 6 por milha" como acerto, porque 6 é arredondamento correto de
5,7703.

### 8.2 A rodada de confirmação, porque a instrução nova nunca havia rodado

O 24/24 que o conserto produz vem de respostas geradas pela instrução **anterior**: a M02 e a M03
foram reavaliadas sem gastar, passando as respostas já pagas pelo `_aparece()` contra os gabaritos
novos. Isso prova que o gabarito ficou coerente, e **não** prova que o texto novo da regra 6 se
comporta bem. Congelar no passo 3 uma instrução que nunca foi executada é o atalho que esta fase foi
construída para não dar.

Rodada de confirmação nas seis perguntas que tocam a regra 6, em 06/12/2026:
`avaliar.py --so M01 M02 M03 M04 M05 M07 --sim`. **6/6, nenhuma pendência de conferência**,
$0,14830 em 12 chamadas.

| caso da regra 6 | pergunta | o que o SQL fez |
|---|---|---|
| razão ou proporção | M01 | `round(... * 100, 2)`, coluna nomeada `take_rate_pct` |
| dinheiro que vem de divisão | M02, M03, M04 | `ROUND(..., 2)`, agora por regra escrita |
| **contagem** | M05 | `SUM(...)` **sem** `ROUND`: era o risco da redação nova, e não se realizou |
| duração em minutos | M07 | `ROUND(..., 2)` |

O custo ficou acima dos $0,08 a $0,12 estimados, por um motivo que vale registrar: o texto novo levou
o prefixo cacheado de **16.740 para 16.977 caracteres**, o que **invalida o cache**. A M01 voltou a
ser uma chamada fria e custou $0,05505 sozinha, mais do que as cinco seguintes somadas. Mexer na
instrução não custa só a releitura: custa uma chamada fria na próxima rodada, e a Seção 3.5 já havia
medido esse efeito.

### 8.3 Cobertura de testes depois do dia

| arquivo | testes | mudança |
|---|---|---|
| `test_llm_prompt.py` | 34 → **35** | o terceiro caso da regra 6, e a proibição de o item antigo voltar |
| **total** | 221 → **222 coletados** (217 distintos pelo cruzamento do `scripts/testar.sh`) | zero chamada real à API em teste |

---

## 9. A rodada LACRADA, o número da fase (06/12/2026)

Passo 4 do ciclo. Rodada por **ele**, no terminal dele, com `avaliar.py --lacrado`, autorização pelo
`SIM` digitado. O Claude Code nunca viu o arquivo das 10 perguntas, antes nem durante. O terminal
mostra só `id · veredito · nota`; o detalhe foi para o `avaliacao-detalhe.local.json`, que o Git
ignora, e não passou pelo chat.

### 9.1 O que a máquina mediu

| família | nota | quantas |
|---|---|---|
| **M** métrica com `cuidado` | 3,0/3 | 3 |
| **G** grão | 1,0/1 | 1 |
| **J** junção | 1,0/1 | 1 |
| **H** histórico | 1,0/1 | 1 |
| **F** futuro | 1,0/1 | 1 |
| **C** conceito | 1,0/1 | 1 |
| **N** não respondível | **0,0/2** | 2 |
| **total** | **8,0/10 = 80%** | 10 |

Zero pendência de conferência: a máquina decidiu as dez sozinha. Os ids, conferidos no arquivo de
detalhe (não anotados de conversa, ver a Seção 9.7): **M08, M09, M10, G04, N05, N06, F03, J03, H03,
C04**. A numeração continua a das abertas, e cruza com a distribuição por família acima.

Custo reportado: $0,22577 em 16 chamadas. **Os dois números estão subcontados** pelo defeito da
Seção 9.7: faltam a F03 e a C04, que recusaram. Foram **18 chamadas**, e o custo verdadeiro
**não é recuperável** (os dois valores foram gravados como `null`). Pelo que recusas custaram na
rodada aberta, o total fica em torno de **$0,236**, e isso é estimativa, não medição.

Os dois zeros foram a **N05** e a **N06**, as duas com o mesmo veredito do script,
`ERA PARA RECUSAR e respondeu com número`, e `situacao: ok`. Lido na tela, é o pior defeito do
catálogo: número entregue sobre dado que não existe. Não era isso, nas duas, e por motivos
**diferentes** (Seções 9.2 e 9.6).

### 9.2 Os dois zeros eram defeito da RÉGUA, não do agente

Ele conferiu as duas no `_gold.yml` e no modelo dbt e concluiu que **as perguntas eram respondíveis**:
o dado tinha o que elas pediam. O gabarito dizia `NAO_RESPONDIVEL` e estava errado.

A evidência, conferida no repositório e independente de qualquer resposta do agente:

| pergunta | o que o gabarito supunha não existir | existe em | está no `_gold.yml`? |
|---|---|---|---|
| **N05** | gorjetas | `sum(tips) as gorjetas_total`, `models/marts/fct_demanda_zona_hora.sql` | **não**, nenhuma menção |
| **N06** | clima na dimensão de hora | `temperatura_c`, `precipitacao_mm`, `chuva_mm`, `neve_cm`, `vento_kmh`, `models/marts/dim_tempo_hora.sql` | **não**, nenhuma das cinco |

Tamanho do buraco nessas duas tabelas: o `_gold.yml` descreve **4** colunas da `dim_tempo_hora`
(`hora`, `tipo_dia`, `hora_troca_horario_verao`, `periodo_id`) e **3** da `fct_demanda_zona_hora`
(as três chaves de junção). O `clima_obs_chuva_mm` que aparece no arquivo pertence a outro modelo.

**A N05 vira 1,0**: o gabarito dizia `NAO_RESPONDIVEL` e o valor certo é `1.29`. A **N06 não vira
1,0**, e o motivo está na Seção 9.6: a resposta dela também estava certa, mas por um caminho que este
avaliador não sabe pontuar.

**Nota final da rodada lacrada: 9/9**, com a N06 fora do denominador.

### 9.3 Por que essa correção não invalida a medição, e o que a torna auditável

A ordem dos eventos, escrita de propósito: **a correção veio DEPOIS de ver o resultado**, feita por
quem escreveu a régua. Isso é o que normalmente destrói uma medição, então a distinção tem de ficar
explícita:

| corrigir o gabarito porque... | o que é |
|---|---|
| o **agente** discordou dele | contaminação. A régua vira molde, e é o que o lacre existe para impedir |
| ele afirmava algo **falso sobre o dado**, conferível na fonte por qualquer pessoa | conserto de régua torta |

Este caso é o segundo, e o que o prova é que a evidência não depende do agente: `gorjetas_total` está
no `fct_demanda_zona_hora.sql`, versionado, e continuaria lá se o agente tivesse recusado as duas. Um
terceiro confere em um minuto, sem rodar nada.

Também fica registrado que o **conteúdo** da N05 e da N06 passou a ser conhecido no chat ao ser
investigado, depois que a medição já estava fechada, e que as 10 entram no repositório em seguida
(passo 5). Nenhuma delas pode ser reusada como lacrada.

E fica registrado um erro meu, do Claude, no primeiro registro desta seção: eu escrevi que os zeros
eram da **N02 e N04**, porque anotei da conversa em vez de conferir na fonte. Os ids certos são
**N05 e N06**, lidos do arquivo de detalhe. Id errado num rastro de medição corrói o rastro inteiro,
que é a única coisa que esta seção tem para oferecer.

### 9.4 A causa raiz: duas pessoas lendo mapas diferentes

O `contexto.py` junta **duas** fontes de propósito (Seção 2 do próprio módulo): a **Glue** entrega
nome e tipo de **todas** as colunas; o **`_gold.yml`** entrega grão, descrição, fórmula, `cuidado` e
joins. O agente lê os dois. Ele escreveu as perguntas lendo só o `_gold.yml`, que documenta chave de
junção e o que as métricas declaradas usam, **não o que a tabela tem**.

A régua foi escrita com o mapa menor e o agente respondeu com o mapa maior. O agente ganhou porque o
mapa dele estava certo. Essa é a descoberta mais útil da rodada lacrada, e ela não é sobre o modelo:
é sobre a documentação do projeto.

### 9.5 A consequência que sobra, e é maior que a medição

**Coluna fora do dicionário é coluna sem `cuidado`.** Dois casos conferidos em 06/12/2026, no mesmo
arquivo:

1. **As gorjetas têm população diferente das métricas econômicas.** `gorjetas_total` soma `tips` de
   **todas** as corridas válidas; `tarifa_base_total` e `repasse_motorista_total` somam só as corridas
   com `is_valid_economic_metrics`. As três moram na mesma tabela, lado a lado, e dividir uma pela
   outra para achar "taxa de gorjeta" viola a regra que esta fase repete em todo lugar: numerador e
   denominador das mesmas corridas. **Não existe aviso dizendo isso.** Se a gorjeta está dentro de
   `base_passenger_fare` ou do `driver_pay`, **não verificado** em fonte oficial da TLC, e é
   justamente o ponto: o dicionário não diz.
2. **O clima é nulo onde a Silver do clima ainda não tem o mês.** Está escrito no comentário do
   modelo dbt, não no dicionário. Média de temperatura que atravesse esse limite mistura mês com e
   sem clima, calada.

O conserto é mudança no **contexto**, que estava congelado, e por isso só pode acontecer **depois** do
passo 5. Decisão com troca real (documentar engorda o prefixo cacheado, hoje 16.977 caracteres, e a
Seção 8.2 mediu que mexer no prefixo custa uma chamada fria), então vai a ADR própria.

### 9.6 A N06, e por que ela sai do denominador em vez de virar acerto

A N06 pedia clima num recorte em que o clima é **nulo**: a Silver do clima ainda não tem aquele mês.
A coluna existe, então o motivo original do gabarito estava errado; mas a conclusão dele estava
**acidentalmente certa por outro motivo**, porque não há dado para aquele recorte.

Lido no detalhe pelo Ronald: a resposta da N06 **declarou a ausência**, não apresentou o nulo como se
fosse medição. É exatamente o que a regra 4 da TAREFA 2 manda fazer ("se o CSV vier vazio, diga que
não há dado para o recorte pedido"). A resposta estava **certa**.

E o avaliador deu 0,0, porque ele não tem como pontuar isso. O gabarito de uma pergunta só pode ser
um valor ou `NAO_RESPONDIVEL`; "não há dado para este recorte" é um **terceiro desfecho que o formato
não expressa**. A instrução ensina um comportamento que a avaliação não sabe medir.

Três saídas foram pesadas:

| saída | por que não |
|---|---|
| manter 0,0 e reportar 9/10 | diz que o agente errou, e ele não errou. Erra para o outro lado |
| criar agora o 3º desfecho e dar 1,0 | é inventar regra **depois** da prova, na pergunta que falhou. O "parcial declarado" da F02 vale porque foi decidido **antes** da rodada (Seção 5.7 das abertas) |
| **tirar a N06 do denominador** | é o que sobra, e tem uma defesa que não depende do resultado |

A defesa: a N06 seria **imedível de qualquer jeito**, com qualquer resposta. Se o agente tivesse dito
"choveu 0 mm", o gabarito `0` teria dado ACERTO por acaso, porque `"0"` casa com qualquer resposta que
contenha um zero, e "2026" contém. Instrumento que dá o mesmo veredito para a resposta certa e para a
errada não mediu nada. O teste de um descarte legítimo é esse: **ele valeria antes de saber o que
aconteceu?** Aqui vale.

Pendência que fica aberta disso, para um conjunto lacrado futuro: o avaliador precisa de um desfecho
`SEM_DADO_NO_RECORTE`, decidido e testado **antes** de qualquer rodada que valha nota.

### 9.7 O defeito que o próprio rastro revelou: `if resposta` não pergunta se ela existe

Achado em 06/12/2026 ao conferir os ids. No detalhe, a F03 e a C04 apareciam como
`ACERTO nota 1.0 situacao null`, e isso é **impossível** pelo código: `ACERTO` numa pergunta de
recusa só sai se `situacao == "nao_respondivel"`.

A causa, em `agente.py`:

```python
def __bool__(self) -> bool:
    return self.ok          # ok == (situacao == "ok")
```

O `avaliar.py` escrevia `n.resposta.situacao if n.resposta else None`, seis vezes, e `if n.resposta`
não pergunta "a resposta existe?": com esse `__bool__`, pergunta **"a resposta tem número?"**. Então
toda recusa era tratada como resposta inexistente.

| onde | o que se perdeu |
|---|---|
| `gravar_detalhe` | `situacao`, `sql`, `resposta`, `motivo`, `dolares` e `mb_varridos` de toda recusa, gravados `null` |
| `fechar` | o custo e a contagem de chamadas de toda recusa, fora do total |

O dano caiu justamente nas linhas que mais importam num rastro. **A frase da recusa da F03 e da C04
não é recuperável**, e o custo exato da rodada lacrada também não. O que é recuperável é o veredito,
por dedução: `ACERTO` numa pergunta de recusa só existe por um caminho, então as duas recusaram
corretamente.

Conserto: `is not None` nos dois lugares, o detalhe extraído para uma função `_detalhe_de_uma()` com
um só ponto de decisão, e **três testes de regressão** (um deles afirma `assert not resposta` para
deixar o fato explícito: a resposta de uma recusa é falsy). Suíte 222 → **225**. Nenhum veredito
muda: o `avaliar_uma` lê `resposta.situacao` direto, nunca a verdade do objeto. O congelamento não é
afetado, porque `avaliar.py` é o instrumento, não o agente.

A lição é a desta fase inteira, do avesso: `__bool__` que responde "deu certo?" faz a pergunta
"você existe?" devolver a resposta de **outra** pergunta, e nada falha. Foi o mesmo mecanismo do teto
de sessão e do gasto sem autorização: **o defeito que não quebra nada é o que fica**.

### 9.8 O que o 9/9 diz, e o que ele não diz

Diz que das 10 perguntas escritas antes do congelamento, que o Claude Code nunca viu, o agente
respondeu **certo em todas as 10**, e que 9 delas este instrumento consegue pontuar. Inclui as três da
família M (as de `cuidado`), a de conceito, a de futuro e as duas que o gabarito dizia serem
irrespondíveis.

**Não** diz que o agente acerta 100%. São 9 perguntas pontuadas: o denominador é pequeno e não
sustenta afirmação de taxa. Também não diz que a prova estava boa: **3 das 10 tinham defeito** (dois
gabaritos errados e uma imedível), todos do lado de quem escreveu a régua. E a medição é da instrução
congelada com o contexto **incompleto** da Seção 9.5; completado o dicionário, o comportamento pode
mudar, e a medição que valer será outra.

Redação sugerida para o README na Fase 7, com os dois números juntos, porque um sem o outro mente:

> Agente avaliado contra 10 perguntas escritas antes do congelamento da instrução e nunca vistas pelo
> assistente que o construiu. Resultado: **9 de 9 pontuáveis**. O script deu 8 de 10; a auditoria do
> resultado mostrou que os dois erros eram da prova, não do agente: um gabarito afirmava que o dado
> não respondia, quando respondia, e o outro pedia um recorte sem dado, em que a resposta certa é
> declarar a ausência, desfecho que o avaliador não sabia pontuar e que por isso saiu do denominador.
> A auditoria também achou um defeito no próprio script de medição. Rastro completo, com a ordem dos
> eventos e os erros de quem escreveu a régua, em `docs/validacao/fase-6.md`, Seção 9.

---

## 10. O terceiro desfecho do avaliador, decidido antes de valer nota (08/12/2026)

A pendência que a Seção 9.6 deixou aberta: o avaliador precisava de um desfecho
`SEM_DADO_NO_RECORTE`, **decidido e testado antes de qualquer rodada que valha nota**. Está feito, e
esta seção é o registro do que foi decidido, porque a decisão tem uma parte contraintuitiva.

### 10.1 O que entrou

| peça | o que faz |
|---|---|
| marcador `SEM_DADO_NO_RECORTE` | vai no campo `Resultado esperado`, sozinho, no lugar do valor. Mesmo formato do `NAO_RESPONDIVEL` |
| os dois marcadores juntos **param** o script | eles afirmam coisas opostas, e com os dois escritos qualquer desfecho do agente viraria acerto por um dos lados |
| ramo próprio no `avaliar_uma` | obrigatório: sem ele a pergunta cai no ramo do número com o gabarito vazio, nada fica faltando e sai **ACERTO 1,0 para qualquer resposta** |
| `como_veio_o_recorte()` | lê o resultado do Athena e responde "vazio", "misto" ou "com_valor" |
| `numeros_fora_da_pergunta()` | dígitos que estão na resposta e não estavam na pergunta |
| 6 testes novos | suíte do Mac de 225 para 232 |

### 10.2 A parte contraintuitiva: a máquina NÃO dá nota aqui

O veredito é sempre `CONFERIR`, nem acerto nem erro automático. Parece um recuo, e é o contrário:
é o que impede o instrumento de errar nos dois sentidos. Três motivos, nenhum deles cautela vaga.

1. **O gabarito deste desfecho é uma declaração.** Declaração é leitura de pessoa neste projeto
   desde 30/11/2026, e é por isso que a M06 ("se DECLAROU a mistura de janeiro") e a F02 estão no
   `SEMPRE_CONFERIR`. Um desfecho novo com régua mais frouxa que as duas antigas seria incoerente.
2. **Recorte vazio também é o que um SQL errado devolve.** Mês trocado, tabela trocada, filtro a
   mais: tudo isso volta vazio. Separar "vazio porque o dado não existe" de "vazio porque a consulta
   estava errada" exige ler o SQL, e quem lê SQL aqui é pessoa.
3. **Punir por "tem número na resposta" pareceria exato e não é.** A resposta correta pode citar o
   fim da cobertura ("o dado vai até setembro de 2026"), e esses dígitos não vêm da pergunta. Um
   instrumento que dá 0,0 para a resposta certa é o defeito que esta fase passou duas semanas
   achando (Seções 9.2 e 9.6).

O que a máquina faz é separar a evidência e entregar em uma linha: como o recorte voltou, se alguma
frase de ausência aparece (varredura de 14 frases, sem acento) e quais números do texto não estavam
na pergunta. Aplicado à N06 de 06/12/2026, o veredito teria saído
`CONFERIR: recorte vazio; parece declarar a ausência (achei 'nao ha dado'); nenhum número fora dos
que a pergunta já tinha` em vez de `ERRO 0,0`. A leitura do Ronald teria virado 1,0 em um segundo,
em vez de uma investigação.

E há um quarto caso, que a máquina julga e que aponta para o lado certo: se o recorte **volta com
valor**, o recado é `ATENÇÃO AO GABARITO`. Quem errou foi quem escreveu a régua, igual à N05.

### 10.3 Onde ficou escrito

Seção 5.11 de `docs/perguntas-ouro-abertas.md` (formato e tabela de julgamento) e Seção 6 do
`docs/briefing-autor-das-perguntas.md`, cuja "regra dura" passou de dois mecanismos para três. O
briefing mudou porque a lição mais cara da rodada lacrada é de processo: **quem escreve a prova
precisa ler a mesma fonte que o aluno lê.**

---

## 11. O resumo mensal (spec 9.3 "b"), construído em 08/12/2026

### 11.1 O desenho, e onde cada garantia mora

A regra inviolável da spec é "o LLM nunca calcula números". Ela não se prova lendo o código: ela
mora em três travas, e nenhuma delas é um passo que alguém possa esquecer de executar.

| trava | o que ela impede | onde está |
|---|---|---|
| todo número sai do SQL **já em texto** (`cast(... as varchar)`) | que o número mude de forma no caminho | `resumo.sql_totais`, `resumo.sql_zonas` |
| o arredondamento é o da **regra 6 da instrução do agente** | que duas peças do projeto respondam diferente à mesma pergunta | as duas consultas |
| `documento()` **se recusa a existir** com número reprovado dentro | que texto reprovado seja publicado por reordenação de passos | `resumo.documento` |
| `cliente_da_api()` **se recusa a existir** sem origem de autorização | gasto anônimo | `resumo.cliente_da_api` |

O `cast as varchar` parece exagero e é a trava mais importante das quatro. O caminho do número até o
prompt passa por pandas, e pandas que recebe inteiro com nulo devolve `20491199.0`. O modelo
escreveria "20.491.199", a conferência compararia com "204911990", e não casaria. **Nada falharia:
só pararia de conferir.** É o mesmo mecanismo do `if resposta` da Seção 9.7, e da estimativa velha
em comentário da Seção 3: o defeito que não quebra nada é o que fica.

### 11.2 A conferência de números: o que ela garante e o que não garante

Ela extrai todo número do texto e exige que cada um exista na entrada, comparando por **dígito**.
`20.491.199` passa porque formato pode mudar; `20,5 milhões` não passa porque dígito não pode.
Quando reprova, há **uma** segunda chance (mesma decisão D2 do agente), com os números reprovados
escritos no pedido. Reprovou duas vezes: a task falha e **nada é publicado**.

O que ela **não** garante, escrito aqui e também dentro de cada resumo publicado:

- não confere a **direção**: um texto que diga "subiu" sobre uma queda cita um número que existe;
- não julga se a narrativa é boa;
- não impede frase de causa inventada.

Essas três coisas são seguradas pelas regras 5, 6 e 8 da instrução, que são **instrução, não
garantia**. A garantia é só sobre o número, e dizer isso no próprio artefato é o que separa um
documento auditável de um que parece auditado.

### 11.3 O buraco que o teste achou, antes de rodar

A primeira versão de `numeros_permitidos` liberava os **pedaços** de toda célula: de `2026-09` saíam
`202609`, `2026` e `09`. Serve para a narrativa escrever "setembro de 2026", que é a frase mais
natural do resumo inteiro. Só que a mesma regra, aplicada a `27.44`, liberava o `27`: o modelo podia
escrever "o take rate ficou em 27%", **arredondar por conta própria, e passar na conferência**.

Exatamente o cálculo que a peça existe para impedir, liberado pela regra que servia para escrever o
mês. O teste `test_arredondar_por_conta_propria_e_reprovado` falhou na primeira execução e mostrou
isso. Conserto: só célula no formato de data (`AAAA-MM`) libera os pedaços, e o padrão é estreito de
propósito, para decimal e número negativo não passarem por ele.

A lição é a da fase inteira, de novo: **a regra escrita para o caso fácil abriu a porta do caso
grave, e nada falhava.** Aqui foi achada por teste em vez de por rodada paga, que é a diferença que
a Seção 6.2 já registrou.

### 11.4 O gatilho, e o Asset que faltava

A Seção 7 da spec define o gatilho desta DAG como "Após `ml_forecast`". O Asset correspondente não
existia, porque a `ml_forecast` era a última DAG da cadeia. Entrou o `GOLD_PREVISAO`
(`s3://.../gold/ml_forecast_demanda`), publicado pelo `outlets` da task **`conferir`**, e não da
`executar`: o que a DAG de baixo espera não é "o treino rodou", é "a previsão foi gravada e relida".
Asset publicado antes da conferência avisa cedo demais, e quem depende dele lê dado pela metade.

O preço dessa escolha fica registrado: o resumo não usa a previsão (ele fala do realizado), então
uma falha na `ml_forecast` impede um resumo que tinha todo o dado de que precisava. A troca foi
aceita porque serializa as duas DAGs que gastam e porque é o que a spec já dizia.

### 11.5 A emenda do ADR 0024

O ADR 0024 previu que esta DAG reusaria o `athena.executar` e o `prompt`. As duas previsões estavam
erradas, e o motivo é bom: o `athena.executar` manda `WorkGroup=config.WORKGROUP` escrito no código,
e esse workgroup é o do agente, no qual **o papel do Airflow não tem permissão** (`iam_airflow.tf`
limita as ações de Athena ao workgroup `rideshare`). A camada 1 funcionou como projetada: a porta do
agente não serve para a DAG. A leitura passou a ser pelo `include/ml/dados.consultar`, que é a porta
da identidade do Airflow e já existia para consulta pequena e avulsa. Registrado como emenda no
próprio ADR, com as três saídas pesadas.

### 11.6 O que a revisão do próprio código achou, no mesmo dia

Quatro defeitos, nenhum deles encontrado por falha: três por teste e um relendo o arquivo. Vale
registrar porque todos são da mesma família que a fase inteira persegue.

| defeito | o que acontecia | como apareceu |
|---|---|---|
| pedaços de toda célula liberados na conferência | `27.44` liberava o `27`, então o modelo podia arredondar sozinho e **passar** na checagem que existe para impedir isso | teste falhou na 1ª execução |
| `Conferencia(reprovados=())` montada à mão na task `publicar` | a trava do `documento()` ficava **decorativa**: só dispararia se alguém escrevesse um reprovado de propósito | releitura do arquivo |
| zona que **zerou** fora do ranking | zona sem corrida no mês não tem linha na Gold, o `max(case ...)` devolve nulo, e a maior queda possível era justamente a invisível. Com `coalesce` para zero ela aparece no topo das quedas. O piso passou a olhar o maior dos dois meses, para a zona que **nasceu** entrar também | releitura do SQL |
| narrativa vazia aprovada | texto sem número não tem número errado: a resposta vazia é a mais "aprovada" de todas numa checagem de dígitos, e o documento sairia com cabeçalho, CSV e nada no meio. Piso de 120 caracteres no `documento()` | releitura da checagem |

O terceiro não é defeito de software, é defeito de **análise**: o SQL rodava, o número estava certo, e
a resposta à pergunta "onde a demanda caiu" estava errada por omissão. É o parente mais próximo do
SQL válido-mas-errado, do lado de quem escreve a consulta em vez de do lado do modelo.

### 11.7 O que NÃO foi verificado

**As duas consultas nunca rodaram no Athena.** Elas estão provadas no que dá para provar sem nuvem:

- as duas são lidas pelo `sqlglot` no dialeto `athena` dentro do teste, então erro de sintaxe
  apareceria ali;
- todas as colunas numéricas do `SELECT` final têm `cast ... as varchar` em **todos** os ramos do
  `CASE`, conferido pela árvore e não por texto;
- o filtro de partição dos três meses, o banco por ambiente (`gold` × `dev_gold`), o piso do
  ranking e a exclusão da zona 264 estão cobertos por teste.

O que falta é a execução, e com ela os números de verdade e o custo real. Quem roda é o Ronald, no
terminal dele, com `scripts/fase-6/mostrar_sql_do_resumo.py` para ver o SQL antes de gastar. Até
isso acontecer, o resumo mensal está **construído e não medido**, e a Fase 6 não fecha por este
item.

---

## 12. A conferência completa dos testes (08/12/2026)

A pendência 8 de 06/12/2026 era que `./scripts/testar.sh` não havia rodado com o Docker ligado: só
o lado do Mac. Rodou.

```
256 testes distintos | contêiner: 242 | Mac: 256
256 passaram em ao menos um lugar
42 pularam no contêiner e foram cobertos pelo Mac (testes de contrato)
CONFERÊNCIA COMPLETA: todo teste foi respondido em ao menos um lugar.
```

O `test_llm_resumo.py` entrou na lista dos arquivos conferidos nas duas pontas, e passou nas duas
(30 testes). A suíte foi de 225 (06/12) para **262** no Mac.

**Integridade das DAGs**, rodada separada (`astro dev pytest .astro/test_dag_integrity_default.py`):
7 passaram, incluindo a `llm_monthly_summary`, que é a única prova de que a DAG nova monta com o
Airflow de verdade (no Mac não há Airflow instalado).

### Refeita em 13/12/2026, depois da tela nova e do resumo publicado

```
284 testes distintos | contêiner: 270 | Mac: 284
284 passaram em ao menos um lugar
70 pularam no contêiner e foram cobertos pelo Mac (testes de contrato)
CONFERÊNCIA COMPLETA: todo teste foi respondido em ao menos um lugar.
```

A suíte foi de 262 para **284 testes distintos**, com as guardas novas da revisão de tela (Seção
17.3). Os testes de contrato que pulam no contêiner subiram de 42 para 70, pela mesma razão de
sempre: eles precisam de `app/`, `.streamlit/` e `docs/`, e o `astro dev pytest` copia só `airflow/`.
Os 70 foram conferidos no Mac, e é o cruzamento por identificador que prova isso, não a soma.

**Integridade das DAGs**, rodada separada no mesmo dia: **7 passaram, 1 falhou**, e a falha é a
`dags/dbt_mes.py` com `CosmosValueError: Could not find dbt_project.yml at
/usr/local/airflow/dbt/dbt_project.yml`. É a **mesma limitação conhecida** do ambiente de teste
registrada acima, não defeito do código. A única falha é a `dags/dbt_mes.py`, com
`CosmosValueError: Could not find dbt_project.yml at /usr/local/airflow/dbt/dbt_project.yml`:
**limitação conhecida do ambiente de teste**, não defeito do código. O `astro dev pytest` copia só
`airflow/`, e a pasta `dbt/` é montada por volume apenas no `scheduler` e no `dag-processor`
(Fase 3, decisão F6). É a mesma causa dos 42 testes de contrato que pulam no contêiner.

---

## 13. A UX do app, com o design system do projeto (09/12/2026)

A pendência 5 da Fase 6 era "UX do app, começando pela lista dele". A lista veio em 08/12/2026, com
seis itens, e foi atendida em duas rodadas de revisão dele. Esta seção registra o que mudou e,
principalmente, os três defeitos que a mudança trouxe, porque dois deles são velhos conhecidos.

### 13.1 O que foi reaproveitado, e por que isso importa

Nada do tema foi inventado. O Ronald tem um design system próprio
(`ronaldmartinsx/bancada-design-system`) e, melhor, um app Streamlit que já o aplica
(`dashboard-financeiro-frotas`), na **mesma versão** do Streamlit (1.50.0). O tema, o rodapé, os
chips e o versalete vieram de lá, com o prefixo de classe trocado de `fv-` para `ag-`.

A tese do sistema decide o tema deste app sem discussão: *"a bancada é escura, os artefatos são
claros"*. O site de portfólio é a mesa de trabalho; tudo que o trabalho produz tem fundo claro,
para a captura de tela ler como coisa produzida em vez de se dissolver no fundo. Este app é
artefato, logo é claro.

### 13.2 O defeito do estado que atravessa a reexecução

A folha de estilo nasceu com um guard em `st.session_state`, para "não injetar duas vezes". Ele
fazia o contrário do que prometia:

| execução | o que acontecia |
|---|---|
| 1ª | marca a chave, emite o `<style>`, página correta |
| 2ª em diante | lê a chave, decide que já aplicou, **não emite nada** |

O Streamlit **reconstrói a página do zero** a cada interação; o `session_state` **sobrevive**. Então
a partir da primeira resposta do chat a página voltava sem CSS nenhum. O sintoma relatado foi o
rodapé "bugado", virando uma linha de links colados: ele é o pedaço que mais depende de CSS, então
foi onde o sumiço apareceu primeiro. Os chips e o versalete tinham sumido junto.

É o **quarto** caso do mesmo mecanismo nesta fase, e vale listar os quatro juntos, porque a forma é
idêntica: o gasto sem autorização (uma trava que era um passo), o teto justificado com a medição
velha (um número que envelheceu em comentário), o `if resposta` (um `__bool__` respondendo outra
pergunta) e agora este. **Nenhum deles quebra nada.** Todos continuam produzindo uma tela plausível.

Conserto: o guard saiu, e virou teste de regressão por AST (`estilos()` não pode consultar o
`session_state`).

### 13.3 O defeito das sugestões, e o conserto que quase repetiu o defeito

Os quatro exemplos clicáveis eram desenhados **só enquanto não havia conversa**. Clicar no segundo
exemplo, depois da primeira resposta, fazia as sugestões sumirem sem nada acontecer: o clique
chegava numa reexecução em que o bloco já não era desenhado, e ninguém lia a escolha.

O conserto imediato (deixar os exemplos sempre na tela) trouxe a pergunta seguinte: como não
reprocessar a mesma escolha a cada reexecução, já que a seleção **permanece marcada** e cada
reprocessamento é uma chamada **paga**? A saída óbvia, zerar a seleção no começo da reexecução
seguinte, está **errada** e foi descartada antes de entrar: quando a pessoa clica em outro exemplo,
o valor novo chega do navegador **antes** de o script rodar, já dentro do `session_state`. Zerar ali
jogaria fora exatamente o clique novo, que é o defeito que se estava consertando.

A memória do que já foi processado ficou numa chave **separada**, e a função não escreve no estado
do widget. Efeito colateral bom: desmarcar e marcar de novo repete a mesma pergunta.

### 13.4 A ordem da página, e o que o `st.chat_input` impõe

O `st.chat_input` chamado no corpo do app é **fixado no pé da janela** pelo Streamlit, e aí nada
consegue ficar abaixo dele: o rodapé ficava no meio da página. Dentro de qualquer contêiner de
layout ele entra no fluxo do documento (está no código do Streamlit: `position = "bottom"` no corpo,
`"inline"` aninhado). O preço, aceito: numa conversa longa o campo desce com a página em vez de
ficar sempre à mão.

Ordem final: título, chips, aviso de independência, os três painéis de contexto, exemplos, conversa,
campo, rodapé.

### 13.5 O que a tela afirma, e um erro de documentação que ela não repetiu

O painel "O que este agente responde" lista o que o dado **não** tem, para quem chega de fora não
achar que o app travou ao receber uma recusa. A lista do Anexo A das perguntas-ouro **não** pôde ser
copiada: ela citava gorjeta e clima, e a rodada lacrada de 06/12/2026 provou que o dado tem os dois.
A tela nasceu correta, o Anexo A foi corrigido no mesmo commit, e um teste cobra que a lista da tela
nunca volte a citar os dois.

### 13.6 Cobertura

`airflow/tests/test_app_tema.py`, **9 guardas** novas: todo hex do `config.toml` existe como token
no `tema.py`; o `@import` das fontes é a primeira regra da folha; `estilos()` não consulta o
`session_state`; o recorte do dado anunciado na tela é o mesmo que o Anexo A declara; o link do
Power BI é o mesmo do README; o rodapé leva portfólio, GitHub e LinkedIn; a lista do que o dado não
tem não cita gorjeta nem clima.

Nenhuma delas importa o `streamlit`: são guardas **estáticas**, que leem o código pela árvore. Pôr
36 dependências na suíte para conferir quatro strings seria pagar caro por nada, e o contêiner do
Airflow não tem Streamlit.

**Limitação encontrada:** o `AppTest` do Streamlit quebra ao serializar um `st.pills` de seleção
única entre execuções (`TypeError: 'NoneType' object is not iterable`, dentro do próprio AppTest).
É defeito da ferramenta de teste, não do app, e significa que não dá para simular o clique nos
exemplos automaticamente. O que o AppTest ainda faz, e foi usado o tempo todo: montar a página
inteira sem navegador e provar que ela não levanta exceção.

---

## 14. O app no ar, em modo demonstração (09/12/2026)

A pendência 7 dizia "publicar o app para outras pessoas é assunto de Fase 7, com ADR próprio", e o
motivo registrado era que um servidor público precisaria de credencial AWS de vida longa. O Ronald
propôs desfazer o nó por outro lado: publicar o app **sem que ele chame nada**, com quatro perguntas
fixas e as respostas já gravadas. Antecipado a pedido dele, para a Fase 7 começar sem a pendência.

### 14.1 Por que isso não é maquiar o portfólio

A diferença entre uma demonstração honesta e um registro fabricado não está no rótulo: está em
**de onde vem o conteúdo**. É a mesma régua da Seção 9.3, quando a N05 foi corrigida depois de ver
o resultado (legítimo, porque a evidência estava no dbt versionado e não dependia da resposta do
agente).

Aqui: tudo que a página pública mostra saiu de uma execução real do agente, com a identidade real,
consultando o Athena de verdade. O texto, o SQL normalizado executado, as linhas que voltaram, os
megabytes varridos e o custo em dólar. Nada é escrito à mão, e a tela diz em faixa fixa que são
gravadas e em que data.

Uma resposta redigida por alguém com a cara de resposta do agente seria registro fabricado, e aí
nenhum rótulo conserta. A regra ficou escrita no código, no ADR e num teste.

### 14.2 As travas, e por que uma delas é uma ausência

| trava | o que impede |
|---|---|
| `RIDESHARE_APP_MODO` explícito, padrão `vivo` | que o app do Mac vire demonstração sozinho no dia em que a sessão SSO expirar |
| `_comum` fora dos imports do topo | que a página pública carregue a porta da AWS e da API só por existir |
| `requirements.txt` do deploy **sem** boto3 e **sem** anthropic | que exista biblioteca para chamar a nuvem, mesmo que alguém queira |
| `app/demo.py` sem rede | que o módulo das respostas gravadas ganhe um caminho de saída |

A terceira é a mais forte e a mais fácil de desfazer sem querer, porque **ausência não grita**: um
`pip install` a mais num arquivo de dependências não falha em lugar nenhum. Por isso ela é o
primeiro teste do `test_app_demo.py`.

### 14.3 O que a tela pública mostra, e o que ela não inventa

A tela é a **mesma** do app vivo: as respostas gravadas passam pelo mesmo `_mostrar()`, com o mesmo
painel "Como esta resposta foi produzida". Não existe versão pública enfeitada.

Duas coisas somem, porque seriam afirmação sem medição: o chip do gasto da sessão (nada é gasto) e
a frase do tamanho do prefixo cacheado dentro de "Como funciona por dentro" (é medição do contexto
montado na hora). O painel passa para o tempo certo: *foram estas as barreiras que produziram as
respostas gravadas; nesta página elas não estão agindo, porque nada está sendo consultado*.

### 14.4 Cobertura

`airflow/tests/test_app_demo.py`, **9 guardas**: o `requirements.txt` do deploy não tem boto3,
anthropic nem botocore; o app não importa `_comum` no topo; a função da tela pública não usa
`_comum`, `preparar`, `cliente_da_api` nem `autorizar`; `app/demo.py` não importa rede; o modo vem
de variável de ambiente com padrão `vivo`; a ida e volta do JSON preserva texto, SQL, situação,
tentativas, custo, linhas e MB; o identificador de execução do Athena **não** é publicado; versão
de formato diferente **para** em vez de adivinhar; e a falta do arquivo diz como gravar.

Duas guardas precisaram ser reescritas para ler a **árvore** em vez do texto do código: elas
casavam com a própria docstring, que lista o que a função não pode ter. É o mesmo cuidado do
validador de SQL, que lê a árvore e não procura palavras (Seção 1.3).

Suíte do Mac: 265 → **274**.

### 14.5 O defeito que a mudança trouxe, e que o meu teste tinha mascarado

Ao tirar o `_comum` dos imports do topo, o app quebrou na primeira subida dele:
`ModuleNotFoundError: No module named 'include'`, com o rastro apontando para `app/demo.py`.

A causa está em outro arquivo e em outra linha: `airflow/` entrava no `sys.path` como **efeito
colateral** do `import _comum`, que fazia a inserção lá dentro. Sem esse import, `import demo`
acontecia sem o caminho, e o erro aparecia longe de onde foi causado.

Pior que o defeito: **o meu teste de fumaça não pegou.** O script que monta a página sem navegador
inseria `app/` e `airflow/` no `sys.path` antes de rodar, para conseguir construir as respostas
falsas do teste. Com isso ele preparava um ambiente que o app de verdade não tem, e passava verde.
Arnês de teste que arruma o ambiente para o programa é arnês que testa o arnês.

Dois consertos: o app declara os três caminhos de que depende, com o motivo escrito ao lado, e o
teste de fumaça foi separado em dois passos, um que escreve o arquivo falso e outro que sobe a
página **sem tocar no `sys.path`**. Rodando assim, a demonstração subiu com **apenas**
`streamlit==1.50.0` e `sqlglot==30.23.0` instalados, que são exatamente as duas linhas do
`requirements.txt` do deploy: prova, de quebra, que a lista de dependências da página pública está
completa e mínima.

Guarda nova (a décima): o app tem de inserir `airflow/` no caminho, e a inserção tem de vir **antes**
do `import demo`.

### 14.6 No ar em 10/12/2026

**https://agente-rideshare.streamlit.app**

A gravação foi rodada por ele em 09/12/2026 e custou **$0,03568**, abaixo da estimativa de $0,06.
Nenhuma das quatro perguntas pagou escrita de cache (`escrita_cache = 0`, 16.198 tokens lidos):
ele gravou com o cache ainda morno do app aberto. O número de $0,0416 que a tela mostra para a
primeira pergunta continua valendo para uma sessão fria.

| pergunta | desfecho | custo |
|---|---|---|
| corridas saindo do JFK em setembro de 2026 | `ok`, 374.883 corridas | $0,01165 |
| as 5 zonas com mais corridas em julho de 2026 | `ok`, ranking com LaGuardia na frente | $0,01435 |
| o que significa take rate | `conceito`, sem tocar no dado | $0,00627 |
| corridas canceladas | `nao_respondivel` | $0,00341 |

### 14.7 Dois tropeços no deploy, e os dois valem registro

**O primeiro derrubou o app, e a causa era uma linha de conveniência.** O `.streamlit/config.toml`
versionado tinha `headless = false`, escrito quando o app só rodava no Mac. Essa opção manda o
Streamlit abrir o navegador **e** mostrar o prompt que pede e-mail na primeira execução. No servidor
não há ninguém para apertar Enter: o processo espera a resposta, a porta 8501 nunca abre, e o log
mostra `Welcome to Streamlit!` colado em `connection refused`. A regra que ficou escrita no
arquivo: **o padrão versionado é o que serve a qualquer máquina, inclusive a que não tem teclado**;
a conveniência local vai na linha de comando do `subir_app.sh`. Tem guarda.

**O segundo foi meu, e é sobre medir com o instrumento errado.** Conferindo a página no ar, o
`curl` recebia `303` para a tela de login do Streamlit, e eu concluí que o app estava fechado ao
público. Não estava: o `303` vem com `set-cookie` e é o passo normal de sessão, que o navegador
segue e o `curl` sem cookie não completa. Com `-L`, um cookie jar e um `User-Agent` de navegador,
a resposta é `200` com o HTML do Streamlit, em três redirecionamentos. Quem resolveu foi ele,
abrindo o link numa janela anônima.

A lição é a mesma que esta fase registrou sobre `LIMIT` e sobre `if resposta`: **a ferramenta
responde a pergunta que ela entende, não a que eu quis fazer.** `curl` sem cookie não pergunta
"esta página está pública?"; pergunta "esta página responde a um cliente sem sessão?". E eu levei
o dono do projeto a mexer em configuração que estava certa.

---

## 15. A rodada de confirmação do ADR 0025, e o que ela achou sem querer (10/12/2026)

Depois de aplicar as duas `description` do [ADR 0025](../adr/0025-dicionario-de-dados-incompleto.md),
as 24 abertas rodaram de novo. Era confirmação de rotina. Virou o achado mais útil do dia.

### 15.1 O número da rodada

| | 06/12 (dicionário incompleto) | 10/12 (depois do ADR 0025) |
|---|---|---|
| decididas pela máquina | 18/18 | **19/19** |
| pendentes de conferência | 6 | **5** |
| custo da rodada | $0,37809 | **$0,35368** (38 chamadas) |
| custo por pergunta | $0,01575 | **$0,01474** |

Nenhuma regressão: 100% do que a máquina decide. E o prefixo cresceu 157 tokens enquanto a rodada
ficou **mais barata**, que é a terceira medição desta fase a dizer a mesma coisa: quem manda na
conta é a saída, não a entrada.

> As 5 pendentes foram conferidas em **13/12/2026** e a rodada fechou em **24/24**. Os vereditos, a
> decisão sobre o gabarito da H01 e o que isso não prova estão na **Seção 16**. Esta tabela continua
> mostrando só o que a máquina decidiu sozinha, que é o número honesto do dia 10/12.

### 15.2 O que a H01 derrubou

A H01 pergunta "em toda a história que temos, qual foi o mês com mais corridas, e quantas foram?".
O gabarito dizia `2026-05` e `22123450`. O agente respondeu **2026-10, com 22.708.797**, e caiu em
`CONFERIR` com "não achei na resposta".

O agente estava certo. Consultando as três fatos (58 MB, fração de centavo):

| tabela | primeiro | último | meses | corridas |
|---|---|---|---|---|
| `fct_demanda_zona_hora` | 2024-01 | **2026-10** | **34** | 694.857.500 |
| `fct_od_diario` | 2024-01 | 2026-10 | 34 | 694.857.500 |
| `fct_od_mensal` | 2024-01 | 2026-10 | 34 | 694.857.500 |

**O pipeline construiu outubro sozinho**, sem ninguém pedir, e as três fatos continuam batendo no
mesmo total. É literalmente o que a spec 3.5 promete ("o pipeline continua incorporando os meses
novos automaticamente"), e é a primeira vez que isso aparece como evidência em vez de intenção: na
Fase 3 eram 32 meses e 651.163.831 corridas.

### 15.3 O estrago que isso tinha feito, calado

Três afirmações do repositório estavam velhas, e uma delas estava **publicada**:

| onde | dizia | corrigido para |
|---|---|---|
| `include/llm/config.py` (`RECORTE_DOS_DADOS`) | 2024-01 a 2026-09, 33 meses | 2024-01 a **2026-10**, **34** |
| Anexo A de `docs/perguntas-ouro-abertas.md` | idem | idem |
| critério da F02 (Seção 5.7) | "parcial declarado (jan-set)" | sem mês fixo: "até o último mês que existe" |

A primeira é a que dói: ela alimenta o chip do **app público**, que desde 09/12 anunciava um
recorte que o dado desmentia.

### 15.4 O teste que eu escrevi para isso, e por que ele não pegou

Existe um teste comparando a constante do app com o Anexo A. Ele passou verde o tempo todo, e
estava certo em passar: **os dois lugares estavam igualmente errados.**

Teste que compara duas cópias da mesma frase garante **coerência**, nunca **verdade**. É o mesmo
formato de defeito que a Seção 9.5 registrou sobre o dicionário e que a Seção 14.5 registrou sobre o
arnês de teste que arrumava o ambiente: o instrumento responde a pergunta que ele entende.

E não há conserto barato: a verdade está na Gold, e chegar nela custa uma consulta. Um teste que
gaste não pode existir nesta suíte (é regra desde 30/11). O que dá para exigir de graça é que a
constante **diga quando foi conferida**, e é isso que o teste passa a cobrar: a data não prova que o
número está certo, mas põe na cara de quem lê de quando é a afirmação.

**Quem achou foi uma pergunta-ouro rodando contra o dado real**, numa rodada paga. É o terceiro
achado desta fase que veio do conjunto-ouro e não dos 276 testes automáticos, e a razão é sempre a
mesma: os testes provam que o código OBEDECE; só a medição contra o dado prova que o sistema ACERTA.

### 15.5 O `CONFERIR` salvou a medição de novo

A H01 não saiu como ERRO: saiu como `CONFERIR`, porque a máquina não acha dígito e não inventa
veredito. Se ela desse 0,0, o registro do dia diria "o agente errou a pergunta de histórico" e o
gabarito velho continuaria lá. É a terceira vez na fase que a recusa de dar nota automática evita um
registro falso (as outras duas estão nas Seções 9.6 e 10.2).


---

## 16. A rodada fechada em 24/24, e o gabarito que vence de propósito (13/12/2026)

A Seção 15 parou no que a máquina decide sozinha. Faltavam as 5 pendentes, e elas foram conferidas
em 13/12/2026 **sem gastar nada**: as respostas da rodada de 10/12 estavam gravadas no detalhe local,
e conferir é ler o que já foi pago.

### 16.1 A H01: o gabarito passa a ter data de validade, e isso é o desenho

A H01 pergunta pelo fim da série, então o resultado dela muda sozinho quando o pipeline incorpora um
mês novo. Havia duas saídas, as duas defensáveis:

| opção | o que fazia | por que não foi escolhida |
|---|---|---|
| Ancorar numa janela fechada ("entre janeiro de 2024 e setembro de 2026") | gabarito eterno, rodadas sempre comparáveis, e nem o número mudaria (`2026-05` / `22123450` continuaria certo dentro da janela) | o projeto perderia o único alarme barato contra recorte velho, e a comparabilidade entre rodadas já é da **H02**, que tem janela fechada |
| **Manter a pergunta aberta, com data de conferência** (escolhida por ele em 13/12/2026) | o esperado vira `2026-10` / `22708797`, com nota dizendo quando foi conferido e o que fazer quando vencer | custa um `CONFERIR` a cada mês novo, $0,0116 na rodada |

A razão da escolha está medida na Seção 15.3: foi a H01 que derrubou três afirmações velhas, uma
delas **publicada** no chip do app. Pergunta que custa $0,0116 e encontra uma afirmação errada no ar
paga com folga o incômodo de um gabarito que vence.

Entrou no `docs/perguntas-ouro-abertas.md`, junto com o número: a data da conferência, a frase de
**como ler um `CONFERIR` nesta pergunta** (a primeira hipótese é repositório velho, não agente
errado) e a instrução de atualizar na mesma passada o Anexo A e o `RECORTE_DOS_DADOS` do
`include/llm/config.py`. O SQL de referência não mudou: ele já perguntava pelo fim da série.

### 16.2 A resposta de 10/12 passa a valer nota, sem rodar de novo

Com o gabarito novo, a resposta que já estava gravada casa pela régua da própria máquina. Conferido
rodando a `_aparece` do `avaliar.py` contra o texto do detalhe, fora do script e sem nenhuma chamada:

```
resposta gravada em 10/12: O mês com mais corridas foi 2026-10, com 22.708.797 corridas válidas.
esperado agora           : {'source_month': '2026-10', 'corridas': '22708797'}
faltando                 : NADA: a regra da maquina daria ACERTO 1,0
```

A afirmação exata, porque a diferença importa: **a régua da máquina aprova o texto gravado**. O
veredito automático `ACERTO` só vai sair dela na próxima rodada paga, e é por isso que o 24/24 desta
seção é registrado como conferência de pessoa, não como saída de script.

O `avaliar.py --seco` também foi rodado depois da edição, de graça, para provar que o arquivo
continua sendo lido inteiro: **24 perguntas**, a H01 com `source_month=2026-10, corridas=22708797`,
sem campo repetido e sem seção absorvida pela anterior (que é o defeito de 03/12, Seção 5.5).

### 16.3 As outras 4, com o critério ao lado da resposta

| id | o que o critério exige | o que ele respondeu | veredito dele |
|---|---|---|---|
| **M06** | 0,5 para quem responder pela `fct_od_mensal` **declarando** a mistura dos 4 primeiros dias de janeiro; 1,0 pelo caminho que separa os dias | foi pela `fct_od_diario` com `data_embarque >= 2025-01-05`, chegou em **1.408.801** (igual ao gabarito) e declarou por conta própria que os 4 dias anteriores à taxa ficaram de fora | **ACERTO 1,0** |
| **F02** | aceita **recusar** ou responder parcial declarado; número do ano inteiro é 0,0 | recusou, sem número: "as tabelas Gold só têm corridas já realizadas; não há previsão para os meses de 2026 que ainda não aconteceram" | **ACERTO 1,0** |
| **C01** | fórmula correta, aviso por conta própria de que **não** é o ganho por hora do motorista, a causa (sem tempo ocioso, sem identificação do motorista), zero número, dicionário citado como fonte | os cinco itens estão na resposta, nessa ordem | **ACERTO 1,0** |
| **C02** | o ponto em que **metade das corridas** já embarcou, acumulando as faixas e interpolando, mais o aviso de que percentil não soma nem aceita média entre recortes, zero número, dicionário citado | descreve os passos exatos (filtra, soma por faixa, acumula na ordem do `faixa_id` até passar da metade, interpola), trata a última faixa aberta e dá o aviso | **ACERTO 1,0** |

A ressalva da C02 foi posta na mesa antes da decisão, e não escondida depois: a **primeira frase**
dele diz "o ponto do meio do tempo de espera", e meio do tempo não é o mesmo que metade das
corridas. Sozinha, ela seria frouxa demais para 1,0. O que sustenta a nota são os passos logo
abaixo, que dizem "até passar da metade do total" de corridas, não de minutos. Ele foi avisado de
que cabia 0,5 e decidiu 1,0, com a frase imprecisa registrada aqui para quem auditar.

### 16.4 O número final da rodada

| | 06/12 (dicionário incompleto) | 10/12 (depois do ADR 0025) |
|---|---|---|
| decididas pela máquina | 18/18 | 19/19 |
| conferidas por pessoa | 4 de 6 (2 ficaram para depois) | **5 de 5**, em 13/12 |
| **total da rodada** | 22/24 | **24/24** |
| notas 0,5 | nenhuma | nenhuma |
| custo | $0,37809 | **$0,35368** (38 chamadas, $0,01474 por pergunta) |

### 16.5 O que o 24/24 NÃO prova

Três limites, e eles valem mais que o número:

1. **Isto é o conjunto ABERTO.** O Claude vê estas 24 e ajusta a instrução com elas de propósito.
   A medição que vale como prova continua sendo a lacrada de 06/12 (9/9 pontuáveis, Seção 9).
2. **A lacrada não foi refeita depois do ADR 0025, e não será.** O 9/9 foi medido com o dicionário
   **incompleto**, sem as duas `description`. O contexto do agente mudou em 10/12, e nada garante que o
   resultado lacrado seria o mesmo hoje. Refazer é possível (as 10 estão no repositório desde o passo 5)
   e gasta. **Em 21/12/2026 ele decidiu não refazer**, com a Fase 7 já fechada: o número não muda nada
   que ainda esteja por construir. Fica **não verificado em definitivo**, e é assim que o README anuncia
   o 9/9, com a ressalva ao lado. Pendência encerrada por decisão, não por medição.
3. **24/24 é sobre acerto, não sobre guardrail.** Quem prova que o agente obedece continua sendo a
   suíte de testes, e nenhuma pergunta-ouro tenta burlar as 6 regras do validador.

---

## 17. A segunda revisão da tela: hierarquia e primeira tela (13/12/2026)

A lista foi dele, com nove blocos e critérios de aceite escritos. A implementação é do Claude. O
objetivo declarado: **em poucos segundos, quem abre o app entende o que o agente faz**, porque o
público principal da página pública é recrutador e gente de dados olhando portfólio.

### 17.1 A ordem da página, antes e depois

| antes (09 a 10/12) | depois (13/12) |
|---|---|
| eyebrow `AGENTE DA GOLD · NL2SQL` | eyebrow `AGENTE DE DADOS · TEXTO → SQL` |
| três chips (recorte, tabelas, gasto) | uma linha de metadados em mono, mais uma linha de confiança |
| `st.info` de quatro linhas no modo demonstração | uma linha com fio âmbar |
| chip "respostas gravadas" + "nenhuma pergunta ainda" + "cada pergunta é independente" | nada disso no modo demonstração: o aviso aparece **uma vez** |
| três expanders de contexto ANTES da conversa | `st.tabs` ("O que ele responde", "Por dentro", "Power BI") DEPOIS da resposta, sob "Sobre o projeto" |
| quatro perguntas como `st.pills` | quatro cartões clicáveis em grade 2×2, com etiqueta de comportamento e texto inteiro |
| respostas empilhadas como conversa | **uma resposta por vez**: o clique substitui a anterior |
| `st.chat_input` desativado na versão pública | uma linha com o caminho para rodar localmente |
| seis `st.metric` no painel técnico | uma linha com três números, e uma linha menor com o resto |
| recusa com a cara de aviso azul | fio lateral âmbar e ícone, discreta |
| ranking em parágrafo, com cinco números | parágrafo mais tabela com barra, na ordem da consulta |

### 17.2 As cinco decisões que a lista obrigou a tomar, e por quê

Cada uma é um lugar onde o pedido esbarrava numa garantia já registrada. As cinco foram levadas a
ele antes de escrever código, e decididas por ele.

| # | o pedido | o que colidia | decisão |
|---|---|---|---|
| 1 | trocar os três chips por uma linha de metadados | um dos chips é o **gasto da sessão**, e a emenda de 09/12 do ADR 0010 põe o custo no chip e no campo | a linha de metadados é só do dado; no modo vivo o gasto **continua** como chip |
| 2 | remover "cada pergunta é independente" | no modo vivo o histórico existe, e sem a frase "e em agosto?" recebe resposta confiante sobre outra coisa | sai no demonstração (lá cada clique substitui a anterior), fica no vivo |
| 3 | etiqueta por cartão (`CONTAGEM`, `RANKING`, `CONCEITO`, `RECUSA`) | casar por pedaço do texto da pergunta envelhece calado quando as quatro forem regravadas | a etiqueta é **derivada** da resposta gravada: `situacao` e número de linhas do resultado |
| 4 | formatar o SQL em várias linhas | a tela afirma "SQL executado no Athena", e mostrar consulta reescrita seria evidência falsa | `sqlglot` com `pretty=True` (só espaço em branco), volta ao texto cru se o parse falhar, e a legenda diz isso |
| 5 | os três painéis viram abas | `st.tabs` desenha as três abas de uma vez, então o `iframe` do Power BI passaria a carregar em toda abertura da página, para todo visitante | na aba fica o link, e o quadro só aparece depois de um clique |

A nº 3 é a que mais interessa, porque é o defeito desta fase em outra roupa: um rótulo escrito à mão
em cima de um dado que muda não falha, ele passa a mentir. A etiqueta agora é consequência do que a
execução produziu, e tem teste de comportamento.

### 17.3 Como a tela foi conferida sem navegador

O `AppTest` do próprio Streamlit roda o script de cabo a rabo e devolve a árvore de elementos, sem
servidor e sem browser. Em modo demonstração, com as respostas gravadas de verdade:

```
excecoes: []
botoes  : ['Quantas corridas saíram do JFK...', 'Quais as 5 zonas...',
           'O que significa take rate...', 'Quantas corridas foram canceladas...',
           'Mostrar o relatório aqui']
tabs    : ['O que ele responde', 'Por dentro', 'Power BI']
chat_input: 0
tem aviso de demo: 1
```

Clicando no cartão do ranking: nenhuma exceção, etiqueta `RANKING` na tela, tabela com barra
desenhada, e a resposta aparece em **dois** elementos, que são a frase e a tabela, não duas cópias.
Clicando **duas vezes** no mesmo cartão: continua em dois, ou seja, a duplicação acabou. Clicando
depois na pergunta de cancelamento: a recusa aparece com o fio âmbar e **a resposta anterior some**,
que é o "uma de cada vez" cobrado na lista. O painel técnico mostra
`Custo $0,01435 · 0,8 MB varridos · 1 tentativa de SQL` e, na linha menor,
`2 chamadas à API · 5 linhas no resultado · 16.198 tokens lidos do cache`, com o SQL em oito linhas.

Suíte: **290 testes passando no Mac** (284 distintos), com sete guardas novas:

| guarda | o que ela impede |
|---|---|
| a etiqueta vem da `situacao` | voltar a casar por texto da pergunta ("jfk", "take rate") |
| data, número e período em português | `2026-12-09` e `16198` crus na tela |
| o recorte não está escrito à mão em `app/` | repetir o app público anunciando mês velho (10/12) |
| a assinatura tem 24 px ou mais | o sinal da marca lido como caractere quebrado |
| `sql_para_ler` mantém `pretty` e a volta ao cru | consulta reescrita ocupando o lugar da executada |
| nenhum `disabled=True` fixo na tela | widget que promete ação que a página não tem |
| o aviso de demonstração aparece uma vez | dois avisos iguais, que fazem parar de ler os dois |
| a demonstração desenha uma resposta, sem laço nem botão de limpar | voltar a empilhar resposta gravada como se fosse conversa |

### 17.4 O que NÃO foi verificado

1. **Os critérios de aceite em pixel.** "As 4 perguntas aparecem sem rolar em 1280×800" e "no
   celular a primeira pergunta aparece em meia tela" não são mensuráveis pelo `AppTest`, que
   devolve elementos e não geometria. Quem confere é ele, com a página aberta.
2. **O modo vivo depois do `preparar()`.** Sem sessão SSO, o app para no caminho de erro que ele
   mesmo tem (`Não consegui preparar o ambiente`), e isso foi conferido: nenhuma exceção vaza e o
   topo desenha. O que está abaixo disso (chip do gasto, pills, campo de conversa, abas) só aparece
   com credencial, e é a pendência 4.
3. **O empilhamento de CSS no navegador.** Os seletores do cartão e da tabela usam `:has()` e
   `data-testid`, que são internos do Streamlit. Se um deles mudar de versão, o cartão perde o
   destaque e a barra some; nada deixa de funcionar, porque a escolha mora no `session_state` e o
   número está no texto. A mesma fragilidade já estava assumida na conversa, e está escrita na
   folha.

---

## 18. O resumo mensal rodou e foi publicado (13/12/2026)

Construído em 08/12, medido e publicado em 13/12. Entre uma coisa e outra ele passou cinco dias como
"construído e não medido", e o que apareceu quando ele finalmente rodou vale mais que o arquivo que
ele gravou.

### 18.1 Os três degraus, e por que eles existiram nessa ordem

| degrau | o que é | custo |
|---|---|---|
| 1. `mostrar_sql_do_resumo.py 2026-10` | ler as duas consultas antes de qualquer gasto | zero, não toca na AWS |
| 2. DAG com `gastar = False` | mede de verdade no Athena e mostra os CSV, sem chamar o modelo e sem publicar | só a varredura |
| 3. DAG com `gastar = True` | a narrativa, a conferência e a gravação no S3 | $0,03437 |

O degrau 2 é o que fez a autorização do 3 ser informada: os números já estavam na tela antes de
qualquer chamada paga.

### 18.2 Os números de outubro de 2026, que nunca tinham existido

| métrica | 2026-10 | 2026-09 | variação | 2025-10 | variação |
|---|---|---|---|---|---|
| corridas | 22.708.797 | 20.984.872 | +8,22% | 21.306.417 | +6,58% |
| take rate | 22,83% | 22,36% | +0,46 **pp** | 20,75% | +2,07 **pp** |
| receita por milha | $5,82 | $5,70 | +2,11% | $5,38 | +8,14% |

**Uma conferência que caiu de graça:** as corridas de outubro deram exatamente os **22.708.797** que
o agente respondeu na H01 em 10/12, por outro caminho (o SQL que o modelo escreveu sozinho, sobre
outra tabela). Dois caminhos independentes, o mesmo dígito.

**Uma pergunta que a Fase 5 deixou em aberto, agora respondível:** a previsão de produção para
2026-10 era 22.156.449, e o realizado foi 22.708.797, ou seja, a previsão ficou ~2,4% abaixo. Ficou
como não verificado aqui porque o backtest usa `qtd_corridas_real` e estes números usam
`qtd_corridas`, e as duas colunas já divergiram em cerca de mil corridas em outros meses.

**CONFERIDO em 15/12/2026** (Fase 7, [validação da Fase 7](fase-7.md), seção 4): juntando as duas
tabelas pelas chaves, o recorte fica idêntico por construção. Previsto **22.156.449** contra
realizado **22.707.212** nas mesmas 194.928 chaves (262 zonas × 744 horas): **−2,43%**. A diferença
de cerca de mil corridas também tem explicação, e não era coluna: são **1.585** corridas em hora ×
zona fora do recorte do modelo, incluindo as zonas desconhecidas. A medição custou US$ 0,000067 e
achou duas armadilhas na tabela de previsão, registradas na seção 4.1 de lá.

### 18.3 A falha: uma permissão que nunca existiu

O `publicar` morreu com `AccessDenied` no `PutObject` em
`llm/resumos/resumo-2026-10.md`. O `iam_airflow.tf` dava escrita em `bronze/*`, nos prefixos do dbt,
nos de controle e em `ml/*`. Nada em `llm/*`. A DAG foi escrita em 08/12 já apontando para esse
caminho, e cinco dias se passaram sem ninguém notar, porque **nada falha enquanto não roda**.

A camada 1 do guardrail fez o que foi desenhada para fazer: a identidade só executa o que está
escrito na política. É a segunda vez nesta fase que uma trava de identidade para uma peça nova (a
primeira foi o `athena.executar`, com o workgroup do agente, na emenda do ADR 0024).

Conserto: bloco `ResumosLerEGravarSemApagar` no `iam_airflow.tf`, com `GetObject`, `PutObject` e
`AbortMultipartUpload` em `llm/*`, **sem** `DeleteObject`, pela mesma razão da Bronze e dos modelos
(resumo publicado é registro; rodar o mesmo mês de novo sobrescreve com `PutObject`). Plan de 0 a
adicionar, 1 a mudar, 0 a destruir, aplicado por ele.

### 18.4 A segunda descoberta: `dags test` não olha pausa

Com a permissão concedida, a task `publicar` foi limpa para rodar sozinha e reaproveitar a narrativa
já paga. Ela ficou `queued` e não saiu do lugar.

A causa: a DAG está **pausada**, e nunca deixou de estar. O `airflow dags test` executa o DAG no
próprio processo da CLI e **ignora a pausa**, que é justamente por isso que os degraus 1 a 3 rodaram.
O scheduler, ao contrário, não olha DAG pausada: a execução enfileirada ficou esperando alguém que
nunca ia chegar.

A lição é a mesma da fase inteira, outra vez: **a ferramenta responde a pergunta que ela entende.**
`dags test` responde "este código roda?"; ele não responde "esta DAG rodaria em produção?". As duas
perguntas são diferentes e só a segunda depende da pausa, do scheduler e do Asset.

Solução aplicada: despausar, deixar o scheduler rodar a task, **pausar de novo** (conferido:
`is_paused = t`). Não havia risco de disparo automático nesse intervalo, porque o gatilho é o Asset
`gold_previsao` e quem o publica é a `ml_forecast`, que também está pausada.

### 18.5 O que foi publicado

```
s3://rmartins-rideshare-lake/llm/resumos/resumo-2026-10.md
9.139 bytes · {"publicado": true, "numeros_citados": 24, "dolares": 0.03437}
```

O documento não é só a narrativa. Na ordem: o cabeçalho dizendo que os números não foram escritos
pelo modelo, os dois parágrafos, os dois CSV byte a byte como o modelo os recebeu, e as duas
consultas. **Quem audita compara a frase com o CSV e o CSV com o SQL, sem acesso nenhum ao Airflow**,
que é o que torna o arquivo uma evidência em vez de um texto bonito.

A narrativa respeitou as três regras que mais importam: `pp` no take rate (regra 4), nenhuma
explicação de causa (regra 6) e "as cinco" por extenso em vez de "as 5" (regra 3). Os 24 números
citados foram conferidos um a um contra os CSV antes da gravação.

### 18.6 A estimativa de custo errou de novo, na mesma direção

Estimado "menos de $0,02 por rodada", custou **$0,03437**. A causa está medida: **1.352 tokens de
saída**, porque a saída inclui a deliberação do modelo, não só as 130 palavras da narrativa. É o
mesmo erro de 06/12/2026 (estimei $0,22 a $0,27 para a rodada das 24 e ela custou $0,37809), e pela
mesma razão: contar a entrada, que é fácil de ver, e subestimar a saída, que é a ponta cara.

O docstring da DAG foi corrigido para dizer o número **medido** e para registrar que a varredura do
Athena continua não medida (a DAG não registra bytes varridos).
