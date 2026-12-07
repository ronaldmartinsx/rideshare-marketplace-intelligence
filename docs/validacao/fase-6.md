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
