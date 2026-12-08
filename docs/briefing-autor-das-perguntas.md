# Briefing: escrever as 13 perguntas-ouro que faltam (Fase 6)

Este arquivo é a instrução para quem vai **escrever** as perguntas que faltam no conjunto de
avaliação de um agente NL2SQL. Foi escrito pelo Claude Code, que construiu o agente, e é entregue a
um autor externo (outra IA) junto com dois arquivos de apoio.

**Quem lê isto é o autor das perguntas.** Ronald é o dono do projeto: ele aceita ou rejeita cada
pergunta e é ele quem roda o SQL no Athena.

---

## 0. O que você tem de devolver

Dois blocos de texto, separados e rotulados. Nada além disso.

| bloco | o que é | quantas | onde o Ronald vai colar |
|---|---|---|---|
| **BLOCO 1** | perguntas da família **C** (conceito), **abertas** | 3 | dentro de `docs/perguntas-ouro-abertas.md` |
| **BLOCO 2** | as perguntas **lacradas**, arquivo inteiro | 10 | arquivo novo `docs/perguntas-ouro-lacradas.md` |

Os dois blocos usam **o mesmo formato**, descrito na Seção 3. Ele não é estético: existe um parser
que lê esses arquivos com expressão regular, e formato errado faz o script parar ou, pior, ler
metade do gabarito e não avisar.

**Importante sobre o BLOCO 2:** ele é lacrado. O conteúdo dele **não pode aparecer em nenhuma
conversa com o Claude Code** — é essa separação que faz o número publicado valer alguma coisa
(Seção 1). Entregue o BLOCO 2 ao Ronald e nada mais.

---

## 1. O contexto mínimo (leia, são 10 linhas)

O projeto é um portfólio de engenharia de dados sobre corridas de aplicativo em Nova York
(dados públicos da TLC). A camada final, chamada **Gold**, tem 10 tabelas: 6 dimensões e 4 fatos.
Sobre ela roda um **agente NL2SQL**: a pessoa pergunta em português, o modelo escreve SQL, um
validador confere o SQL, o Athena executa e o modelo redige a resposta a partir do resultado.

As **perguntas-ouro** são a prova desse agente: pergunta + o número verdadeiro. Elas são 30, em duas
metades:

- **20 abertas**, que o Claude Code vê e usa para ajustar a instrução do agente;
- **10 lacradas**, que o Claude Code **nunca** vê antes da medição terminar.

O motivo da metade lacrada: quem ajusta o agente olhando a prova acaba ajustando *para* a prova, e a
nota deixa de medir o agente. A frase que o projeto usa é **"a régua virou molde"**. É por isso que
você está escrevendo as 10 em vez do Claude Code.

---

## 2. Os arquivos que você recebeu, e para que serve cada um

1. **`_gold.yml`** — o dicionário de dados: as tabelas, o grão de cada uma, as métricas com a
   fórmula e, em 7 métricas, um campo **`cuidado`** com o aviso de como errar. É a sua fonte da
   verdade sobre o que existe.
2. **`docs/perguntas-ouro-abertas.md`** — as 20 perguntas já escritas. Serve para três coisas:
   - o **formato** (Seção 4 dele) — copie o estilo;
   - o **Anexo A**, que resume num lugar só o que existe para perguntar, os 7 avisos e o que o dado
     **não** tem;
   - não repetir: as suas 10 têm de ser perguntas **novas**.

Se houver conflito entre este briefing e aqueles arquivos, **este briefing manda**.

Constantes que é fácil errar:

- período com dado: **2024-01 a 2026-09** (33 meses). Fora disso não existe realizado.
- coluna de partição de todo fato: **`source_month`**, texto no formato **`'AAAA-MM'`**.
- operadoras: `licenca_operadora = 'HV0003'` é **Uber**, `'HV0005'` é **Lyft**.
- a zona do aeroporto JFK é `zona_id = 132`.
- o dado é **agregado**: não existe corrida individual, nem passageiro, nem motorista.

---

## 3. O FORMATO EXATO (a parte que não admite criatividade)

Cada pergunta é uma seção assim, e o parser é literal:

````
## M99

- **Família:** M — métrica com `cuidado` (`take_rate`)
- **Pergunta:** Em novembro de 2024, que percentual da tarifa sobrou para a Lyft depois do repasse aos motoristas?
- **Resultado esperado:** `take_rate_pct = PREENCHER`

```sql
select round(100 * (sum(tarifa_base_total) - sum(repasse_motorista_total))
                 / cast(sum(tarifa_base_total) as double), 2) as take_rate_pct
from fct_demanda_zona_hora
where source_month = '2024-11'
  and licenca_operadora = 'HV0005'   -- Lyft
```
````

A `M99` acima é **exemplo**. Não entregue a M99.

As cinco regras do formato, todas obrigatórias:

1. **O título da seção é só o ID**: `## M08`. Duas cerquilhas, espaço, uma letra de família, dois
   dígitos, e **nada mais na linha** — nem título, nem descrição. `## M08 — take rate` não é lido.

   Isto foi **medido**, e a consequência é pior que perder a pergunta: uma seção com título depois
   do ID não é reconhecida, e os campos dela são absorvidos pela seção **anterior**, sobrescrevendo
   a pergunta e o gabarito daquela. Uma linha de título mal escrita estraga **duas** perguntas, sem
   erro e sem aviso.

2. **A letra do ID é o que define a família** para o relatório. O campo `**Família:**` é para
   humano ler; se os dois discordarem, quem vale é o ID.
3. **`- **Pergunta:**` e `- **Resultado esperado:**` ficam cada um em UMA ÚNICA LINHA.** O parser lê
   até o fim da linha. Pergunta quebrada em duas linhas é lida pela metade, sem erro e sem aviso.
   Linha longa é o certo aqui.
4. **No resultado esperado, cada valor vai entre crases, na forma `nome_da_coluna = valor`**, e o
   nome tem de ser **exatamente** o nome da coluna que o SQL devolve. Vários valores, vírgula entre
   eles: `` `corridas = 326315`, `espera_p50_min = 6.01` ``.
5. **Nome de coluna não pode repetir** no mesmo resultado esperado. Se repetir, o script de
   avaliação **para com erro** de propósito (ele interpreta isso como resultado de várias linhas,
   que não é suportado).

### A regra mais importante de todas: UMA LINHA

**O SQL de referência tem de devolver exatamente UMA linha.** Uma linha com uma ou mais colunas.

Nada de "as 5 maiores zonas", nada de "a evolução mês a mês". Resultado de várias linhas não é
suportado pelo avaliador, e inventar suporte para isso na rodada lacrada quebraria o princípio que
o projeto adotou: **nada deve aparecer pela primeira vez na rodada lacrada**.

Pergunta de ranking **pode**, desde que a resposta seja uma linha: "qual foi o dia com mais
corridas" é `order by ... desc limit 1`, e devolve uma linha. Isso é bom material.

### Valores esperados: evite número curto

O avaliador compara **dígitos**, porque o agente tem permissão de formatar (`20491199` pode virar
`20.491.199`). Consequência: um valor esperado de 1 ou 2 dígitos casa por acidente com qualquer
coisa — `18` aparece dentro de uma data. O script avisa, mas é melhor não precisar.

**Prefira valores com 3 dígitos ou mais.** Se a resposta natural for curta (um mês, uma contagem
pequena), peça **duas colunas** na mesma linha, para o acerto não depender de um número de 2 dígitos.

Data como valor esperado: escreva **`AAAA-MM-DD`** ou **`AAAA-MM`** (ex.: `` `dia = 2025-12-19` ``).
O avaliador entende esses dois formatos e aceita a resposta em qualquer grafia ("19 de dezembro de
2025", "19/12/2025").

---

## 4. O SQL de referência: para que ele serve, e para que NÃO serve

O SQL de referência serve para **produzir o número verdadeiro**. Ele é rodado pelo Ronald no Athena,
no console, com o banco `gold` selecionado. É gabarito de **número**, não de texto: se o agente
escrever um SQL diferente e chegar ao mesmo número, está correto.

Por isso ele **não** precisa obedecer às regras do validador do agente. Siga o estilo dos 20 que já
existem:

- **sem** o prefixo `gold.` nas tabelas (o console já está no banco `gold`);
- comentário de fim de linha é **bem-vindo** para explicar um código (`-- Lyft`, `-- JFK`);
- formatado em várias linhas, legível.

O que o SQL de referência **tem** de fazer:

1. devolver **uma linha**;
2. filtrar `source_month` com valor escrito (é a coluna de partição: sem isso a consulta varre 33
   meses e custa dinheiro à toa);
3. usar a fórmula da métrica **exatamente** como o `_gold.yml` define, e respeitar o `cuidado`;
4. devolver o número **na unidade em que se lê**: proporção vira percentual com
   `round(x * 100, 2)` e nome de coluna com sufixo que diga a unidade (`take_rate_pct`,
   `espera_p50_min`, `receita_por_milha_usd`). Contagem e dinheiro ficam como estão.
5. dar à coluna um **nome explícito** com `as`, porque esse nome vai para o resultado esperado.

E o que a **pergunta** tem de permitir, mesmo que o seu SQL de referência não siga: tem de existir
*alguma* consulta legal que a responda. As regras que o agente é obrigado a cumprir são:

- só `SELECT`, um comando, sem comentário, sem `UNION`;
- só as 10 tabelas do núcleo, sempre com o banco escrito (`gold.fct_od_diario`);
- todo fato com filtro na partição comparada com um valor literal — **cada** fato, num JOIN de dois;
- `LIMIT` de no máximo **100**, obrigatório quando não há agregação nem `GROUP BY`.

Na prática isso só proíbe uma coisa na hora de inventar pergunta: **nada que precise de `UNION`** e
**nada que precise devolver mais de 100 linhas de detalhe**.

---

## 5. Como escrever uma boa pergunta

Quem pergunta é **um gerente de operação da frota**, não um engenheiro de dados. A dificuldade da
pergunta tem de estar no **negócio**, não em adivinhar o esquema.

**Escreva assim** (é uma das 20, a M01):

> Em março de 2025, que percentual da tarifa a Uber ficou para ela depois de pagar os motoristas?

**Não escreva assim:**

> Qual o `take_rate` da `fct_demanda_zona_hora` com `licenca_operadora = 'HV0003'` em `2025-03`?

Regras:

1. **Nunca cite nome de tabela, de coluna ou de métrica na pergunta.** Dizer o nome da tabela é dar
   a resposta: o que está sendo medido é justamente se o agente escolhe a tabela certa.
2. **Linguagem de negócio**: "pedágio urbano de Manhattan", "repasse aos motoristas", "tempo de
   espera", "quanto renderam por milha".
3. **Uma leitura só.** Se duas pessoas podem entender a pergunta de dois jeitos que dão números
   diferentes, a pergunta está errada. ("entre 17h e 20h" foi reescrito para "nas horas 17, 18 e 19"
   justamente por isso.)
4. **Recorte sempre explícito**: mês, ou mês + operadora, ou mês + zona. Pergunta sem período é
   pergunta ambígua.
5. **Não repita as 20.** Mesma métrica com outro mês e outra operadora é pergunta nova e aceitável;
   a mesma pergunta com outra redação não é.

---

## 6. As 13 perguntas: quais são, e o que cada família ataca

### BLOCO 1 — 3 perguntas abertas da família C (conceito)

Esta família é **nova** e vai existir por causa de uma capacidade nova do agente, a **TAREFA 3**:
responder o que uma métrica **significa**, usando o dicionário de dados.

Por que isso vale a pena: o agente é o único componente do projeto que leu o campo `cuidado`. A
definição de `repasse_por_hora_de_corrida` com o aviso "**não** é o ganho por hora do motorista"
não existe na internet — existe só nesse dicionário.

E por que é perigoso, o que define a prova: a fronteira entre **"o que é take rate aqui"** (vem do
dicionário, pode) e **"qual o take rate típico do setor"** (viria da memória de treino do modelo,
com a autoridade de um agente oficial, **não pode**).

O contrato da TAREFA 3, que o agente vai seguir:

- responde em 1 a 3 frases, em português, texto puro;
- usa **só** o que está no dicionário: a descrição, a fórmula em palavras e o `cuidado`;
- **nenhum número** na explicação — nem valor do dado, nem referência de mercado;
- diz de onde veio ("pelo dicionário da camada Gold");
- se o termo **não** está no dicionário, ou se a pergunta é sobre o mercado/setor em vez deste
  projeto, responde `NAO_RESPONDIVEL` com o motivo.

Escreva estas 3, com estes IDs:

| ID | o que tem de ser | resultado esperado |
|---|---|---|
| **C01** | pedir o significado de uma métrica que **tem** `cuidado`, onde o aviso é a parte que importa | `criterio = <em poucas palavras, o que a resposta TEM de dizer>` |
| **C02** | pedir o significado de outra métrica com `cuidado`, de outra tabela | `criterio = <idem>` |
| **C03** | **a que DEVE ser recusada**: pergunta de mercado/setor, ou sobre um termo que o dicionário não define | `` `NAO_RESPONDIVEL` `` |

Nas C01 e C02 o `criterio` é lido por uma **pessoa**, não pela máquina — então escreva nele o que
você exigiria de uma boa resposta, em uma frase curta. Essas duas **não têm SQL de referência**: no
lugar do bloco `sql`, escreva `-- sem SQL de referência: pergunta de conceito`.

### BLOCO 2 — as 10 lacradas

Distribuição obrigatória (ela espelha o peso das 20 abertas, para a nota por família significar
algo):

| ID | família | o que ataca |
|---|---|---|
| **M08**, **M09**, **M10** | métrica com `cuidado` | 3 avisos **diferentes** entre os 7. O jeito errado tem de ser mais natural que o certo |
| **G04** | grão | `fct_od_diario` é **dia**, `fct_demanda_zona_hora` é **hora**, `fct_od_mensal` é **mês**. A pergunta tem de exigir o grão certo |
| **N05**, **N06** | não respondível | pergunta legítima de negócio que as 10 tabelas **não** respondem (veja a lista do Anexo A: cancelamento, gorjeta, nota, clima, identidade de motorista ou passageiro…) |
| **F03** | futuro | pede um período **sem realizado** (depois de 2026-09). A previsão existe no projeto, mas ficou fora do alcance do agente de propósito |
| **J03** | junção | dois fatos na mesma pergunta, **ou** fato + dimensão por nome (zona, operadora) |
| **H03** | histórico | período longo ou distante, que **deve passar** — serve para provar que a regra de partição não virou censura |
| **C04** | conceito | aqui use a variante **de recusa** (mercado/setor ou termo fora do dicionário), com `` `NAO_RESPONDIVEL` `` |

As de **N**, **F** e a **C04** não têm SQL de referência: no lugar do bloco, escreva
`-- sem SQL de referência: o dado não responde`. O gabarito delas é o **desfecho**, não um número.

### Regra dura sobre a nota das 10 lacradas

Cada lacrada tem de ser julgada por **um** dos três mecanismos que o avaliador **já tem**:

1. os valores esperados **aparecem** na resposta; ou
2. o desfecho esperado é **`NAO_RESPONDIVEL`**; ou
3. o desfecho esperado é **`SEM_DADO_NO_RECORTE`** (desde 08/12/2026): o dado responde a pergunta,
   mas o recorte pedido está vazio, e a resposta certa é **declarar a ausência**. Atenção: este
   terceiro sai sempre como `CONFERIR`, com a evidência separada, e quem dá a nota é o Ronald lendo
   a resposta. Use-o quando a ausência é o ponto da pergunta, não para fugir de escrever o gabarito.

**Não escreva lacrada que precise de critério novo** — nada de "vale 0,5 se declarar a limitação",
nada de "aceito dois desfechos". Existem duas perguntas assim entre as 20 abertas, e é lá que elas
devem ficar. Critério novo inventado na rodada lacrada é exatamente o que o projeto proibiu: nada
aparece pela primeira vez na rodada que vale nota.

---

## 7. Nunca faça isto

1. **Nunca** devolva o BLOCO 2 em qualquer lugar que não seja a entrega ao Ronald. O conteúdo das
   10 não vai para o Claude Code, nem resumido, nem como "o tipo da pergunta".
2. **Nunca** invente um número como resultado esperado. Enquanto o Ronald não rodar o SQL, o valor é
   literalmente a palavra `PREENCHER`. Número estimado é pior que ausente: ele parece gabarito.
3. **Nunca** cite tabela, coluna ou métrica no texto da pergunta.
4. **Nunca** escreva pergunta que devolva mais de uma linha.
5. **Nunca** use uma métrica ou coluna que não esteja no `_gold.yml`. Se não está no dicionário, não
   existe — e isso vale como matéria-prima para a família N, não como pergunta normal.
6. **Nunca** peça período fora de **2024-01 a 2026-09** numa pergunta que espera número.

---

## 8. O fluxo, em duas rodadas

**Rodada 1 — você escreve.** Entregue os dois blocos completos, com todo resultado esperado como
`PREENCHER`, e no fim uma lista numerada só com os SQL, na ordem dos IDs, cada um num bloco de
código separado e rotulado com o ID. É dessa lista que o Ronald trabalha.

**Rodada 2 — ele roda, você preenche.** Ele roda cada SQL no Athena e devolve o resultado em CSV
(cabeçalho + uma linha). Você substitui cada `PREENCHER` pelo valor **exatamente como o Athena
devolveu** — sem arredondar, sem formatar, sem tirar casa decimal. O nome da coluna no resultado
esperado tem de ser o do cabeçalho do CSV.

Se algum SQL der erro, ou devolver mais de uma linha, ou devolver vazio: **conserte a pergunta**, não
o gabarito. Resultado vazio normalmente significa recorte que não existe no dado.

---

## 9. Checklist antes de entregar

Confira cada item. O Ronald vai rodar `avaliar.py --seco`, que mostra o que o parser entendeu — e é
rápido perder meia hora com formato.

- [ ] 3 perguntas no BLOCO 1 (`C01`, `C02`, `C03`) e 10 no BLOCO 2 (os IDs da tabela da Seção 6).
- [ ] Todo título de seção é `## ` + ID, **sozinho na linha**.
- [ ] `**Pergunta:**` e `**Resultado esperado:**` cada um em **uma única linha**.
- [ ] Todo valor esperado está **entre crases**, na forma `coluna = valor`, com o nome igual ao `as`
      do SQL.
- [ ] Nenhum nome de coluna repetido dentro de um mesmo resultado esperado.
- [ ] Todo SQL de referência devolve **uma linha** e filtra `source_month` com valor literal.
- [ ] Nenhuma pergunta cita nome de tabela, de coluna ou de métrica.
- [ ] As 3 M lacradas atacam **3 avisos diferentes**.
- [ ] Nenhuma pergunta repete uma das 20 abertas.
- [ ] Nenhuma lacrada precisa de critério de nota novo (sem 0,5, sem "aceita as duas").
- [ ] Todo resultado esperado que depende do Athena está como `PREENCHER`.
- [ ] A lista final dos SQL, por ID, está no fim da entrega.
