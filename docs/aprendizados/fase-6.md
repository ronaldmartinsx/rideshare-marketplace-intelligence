# Fase 6: Agente NL2SQL e resumo mensal (registro de aprendizado)

- **Período:** aberta em 23/11/2026, **em andamento** (este registro é parcial, de 06/12/2026).
- **Objetivo:** um agente que responde pergunta em português sobre a Gold, com guardrail provado, e
  o resumo mensal automático (spec 9.3).
- **Estado:** o agente responde, as três camadas do guardrail estão provadas, o app Streamlit existe,
  o conjunto-ouro está escrito, **a rodada aberta das 24 passou com 22/22 e a instrução foi
  congelada** (06/12/2026). O **resumo mensal ainda não foi construído**, a rodada lacrada ainda não
  rodou e o **gate de domínio não aconteceu**, então a fase não fechou.

> Este arquivo é o registro de **aprendizado**: o que cada tecnologia é, o que deu errado e quem
> escreveu o quê. A medição, com números e evidência, fica em
> [docs/validacao/fase-6.md](../validacao/fase-6.md), e não é repetida aqui.

---

## 1. O que foi construído até 06/12/2026

| Peça | O que é | Onde |
|---|---|---|
| Identidade só do agente | Permission set `RideshareAgenteGold`, sessão de 1 h, só leitura do `gold` (camada 1) | `terraform/` |
| Workgroup com teto | `rideshare-agente`, teto de 1 GiB por consulta (camada 2) | `terraform/` |
| Contexto estruturado | O `_gold.yml` virando texto para o modelo: grão, descrição, fórmula, `cuidado`, partições | `airflow/include/llm/contexto.py` |
| Validador de SQL | 6 regras sobre o SQL que o modelo escreveu, com `sqlglot` (camada 3) | `airflow/include/llm/validador.py` |
| O agente | 3 tarefas: escrever SQL, redigir a resposta, explicar conceito | `airflow/include/llm/agente.py`, `prompt.py` |
| Execução no Athena | Recebe um `Veredito`, não uma string: SQL não validado não tem como chegar lá | `airflow/include/llm/athena.py` |
| Interface | App Streamlit local, com o SQL e o custo à mostra ([ADR 0010](../adr/0010-interface-do-agente.md)) | `app/agente_streamlit.py` |
| Medição | `avaliar.py` sobre o conjunto-ouro, e `medir_chamada.py` para custo | `scripts/fase-6/` |
| Conjunto-ouro | 24 perguntas abertas e 10 lacradas, estas fora do Git até a medição terminar | `docs/perguntas-ouro-abertas.md` |

---

## 2. O que aprendi, por tecnologia

**`sqlglot` (parser de SQL).** A diferença entre ler SQL com expressão regular e com parser é a
mesma entre conferir uma nota fiscal pelo formato do papel e pelos campos dela. `'2026--09'` tem dois
hifens dentro de uma string e não é comentário; `split("--")` não sabe disso, o parser sabe. O
validador trabalha sobre a árvore da consulta, então ele responde "esta tabela de fato está sem
filtro de partição" em vez de "não achei a palavra `where`".

**Cache de prompt.** O modelo cobra barato para reler um pedaço de texto que já viu, desde que o
texto seja **idêntico byte a byte e esteja no começo**. Por isso a instrução e o dicionário vão num
bloco fixo, e qualquer coisa volátil ali (data, hora, contador) zeraria o desconto. A ponte que
funcionou: é o Power BI em modo Import contra o DirectQuery. A primeira pergunta da sessão paga a
importação; as seguintes leem o que já está carregado. Medido: $0,04162 na primeira, $0,00593 nas
seguintes.

**A ponta caríssima é a saída, não a entrada.** Medindo duas vezes no mesmo dia, o prefixo cresceu
634 tokens e a pergunta morna ficou **2,07x mais barata**. A causa: a saída caiu de 442 para 112
tokens, porque as regras novas diziam exatamente como formatar o número. Deliberação do modelo é
`output_tokens`, e é a ponta mais cara da conta. Instrução mais longa saiu mais barata, o contrário
do que eu esperava.

**Streamlit.** Ele roda o script **inteiro** a cada interação com a tela, de cima a baixo. Quem vem
do Power BI reconhece: é o relatório reimportando a tabela toda a cada clique no filtro. Daí o
`@st.cache_resource` para o que é caro de montar, e daí o cuidado de a chamada paga ficar dentro do
`if clicou:`, porque qualquer coisa fora desse `if` roda a cada tecla digitada.

**Identidade separada para o que escreve SQL.** O agente tem papel próprio, com sessão curta e só
leitura do `gold`. A DAG do resumo mensal vai seguir com a identidade do Airflow, porque o SQL dela
é fixo e revisado. A régua: quem decide a consulta em tempo de execução é um modelo, e esse caminho
merece uma identidade que não serve para mais nada.

---

## 3. Erros cometidos, e o que ensinaram

**Gasto sem autorização, $0,04830 (30/11/2026).** Refatorando o `perguntar.py`, o recorte que tirava
a montagem do contexto engoliu o bloco da confirmação. O script passou a gastar sem perguntar, e eu
só descobri rodando ele na confiança de que um "NAO" barraria. A lição não é "ter mais cuidado ao
recortar": é que **trava que é um passo, um dia é esquecida; trava que é pré-requisito, não**. Hoje
`cliente_da_api()` se recusa a existir sem autorização.

**O lacre quase perdido por um sublinhado, duas vezes (30/11 e 03/12/2026).** O `.gitignore` tinha a
grafia com hifens e o arquivo nasceu com sublinhados; na segunda vez foi o contrário, com o
`avaliar.py` procurando a grafia errada. Conserto: padrão largo `docs/*lacrad*` no ignore, e o script
aceita as duas grafias e **para** se encontrar as duas. Em repositório público, essa diferença de um
caractere era um commit de distância de publicar a prova.

**Um título mal escrito estragava duas perguntas, calado (03/12/2026).** `## G04 — grão diário` não
casa com o formato `## ID`, a seção desaparece, e os campos dela são absorvidos pela seção anterior,
sobrescrevendo pergunta e gabarito. Medido, não suposto. Conserto: campo repetido **para** o script,
com recado que diz a causa provável. Mesmo desenho do defeito da coluna repetida no gabarito.

**Número velho em comentário envelhece calado (05/12/2026).** O teto de sessão de $0,50 era
justificado com "~19 perguntas mornas" a partir de $0,02564, que é a **média da primeira medição**.
A segunda medição derrubou a pergunta morna para $0,00593 e ninguém voltou no comentário: o teto
estava valendo ~84 perguntas, não 19. Baixado para $0,15, e a justificativa reescrita. Quando um
número é a única defesa de uma decisão, ele precisa apontar para a medição que vale.

**Justificativa que descreve um sistema que não existe (05/12/2026).** O teto de sessão estava
escrito, em quatro lugares, como proteção contra "a janela esquecida aberta". O Ronald perguntou por
que uma janela aberta gastaria sem clique. Não gastaria. O que o teto cobre é o **dano** de uma
refatoração futura que tire a chamada paga de dentro do `if clicou:`, o **total** de muitos cliques
baratos demais para alguém sentir, e o caso em que o clique não é do dono do crédito. Explicação
errada que leva à decisão certa é mais difícil de achar do que erro de código, porque nada falha.

**A regra que faltava, e que cada um preencheu de um jeito (06/12/2026).** Na primeira rodada
completa das 24 abertas, a M02 e a M03 caíram em `CONFERIR`. Não por erro do agente: a fórmula dele
era a do gabarito e o número também, 5,77 contra 5,7703, a mesma coisa arredondada em centavos. O
buraco estava na instrução. A regra 6 tinha dois casos, razão em percentual arredonda em 2 e dinheiro
não arredonda, e dólar por milha não é nenhum dos dois: é dinheiro que vem de uma divisão, e "não
arredondar" daria `5.770311203319502` na resposta. Com nada dizendo qual era a regra, o agente
escolheu 2 casas, o gabarito da M02 tinha 4 e o da M04, também dinheiro dividido, tinha 2. Três
artefatos escritos pela mesma dupla, nos mesmos dias, respondendo de três jeitos a uma pergunta que
ninguém tinha feito. **Buraco de especificação não falha: ele se preenche sozinho, diferente em cada
lugar, e só aparece quando alguém compara os lugares.** É por isso que a rodada aberta roda inteira
antes do congelamento, e não por amostragem.

**A régua escrita com o mapa menor (06/12/2026).** A rodada lacrada deu 8/10, e os dois zeros foram
na família N, a mais grave: "era para recusar e respondeu com número". Investigando, os dois eram
defeito da **prova**, não do agente (N05 e N06): as perguntas eram respondíveis, e eu as escrevi
acreditando que o dado não tinha gorjeta nem clima. Tinha. O `contexto.py` junta duas fontes de propósito, e a Glue entrega
**todas** as colunas; o `_gold.yml` documenta chave de junção e o que as métricas declaradas usam,
não o que a tabela tem. Eu escrevi a régua lendo só o dicionário. O agente respondeu lendo os dois, e
ganhou porque o mapa dele estava certo.

Duas lições, e a segunda é mais difícil que a primeira. A primeira: **quem escreve a prova precisa ler
a mesma fonte que o aluno lê.** A segunda: corrigir gabarito depois de ver o resultado quase sempre é
contaminar a medição, e aqui não foi, porque a evidência não depende da resposta do agente
(`gorjetas_total` está no `fct_demanda_zona_hora.sql`, versionado, e continuaria lá se ele tivesse
recusado). A diferença entre conserto legítimo e molde é **de onde vem a evidência**, não de quem
ficou satisfeito com o número.

**`if resposta` não pergunta se ela existe (06/12/2026).** O `Resposta.__bool__` devolve
`situacao == "ok"`, uma conveniência para `if resposta:` ler como "deu certo?". O `avaliar.py`
escrevia `n.resposta.situacao if n.resposta else None` seis vezes, e com esse `__bool__` aquilo
significava "se a resposta TEM NÚMERO". Resultado: toda recusa foi gravada no rastro como se não
existisse, e o custo dela saiu do total. A frase da recusa da F03 e da C04 não é recuperável, e o
custo exato da rodada lacrada também não. **O defeito que não quebra nada é o que fica**: foi o mesmo
mecanismo do gasto sem autorização e do teto de sessão. Quando um objeto tem `__bool__` que responde
"deu certo?", perguntar a ele "você existe?" com `if` devolve a resposta de outra pergunta, e nada
falha. `is not None` pergunta o que se quis perguntar.

**Estimativa de custo dada baixa (06/12/2026).** Estimei $0,22 a $0,27 para a rodada das 24 e ela
custou $0,37809 (o script reportou $0,32124, subcontado pelo defeito acima). Faltou contar a segunda chamada, a da redação da TAREFA 2, em todas as perguntas com
SQL. O erro não teve consequência, porque o teto de desenho ($0,12 por pergunta) nunca esteve perto
de ser tocado, mas estimativa que serve para autorizar gasto precisa ser contada por chamada, não por
pergunta.

---

## 4. Quem escreveu o quê

| Peça | Quem | Quando |
|---|---|---|
| Tabela de cenários do validador (passa/barra e o motivo de cada um) | **Ronald** decidiu; o Claude escreveu os SQL | 27 e 28/11/2026 |
| As 20 primeiras perguntas-ouro abertas e os 14 SQL de referência | **Ronald** | 30/11/2026 |
| As 10 perguntas-ouro lacradas | **Ronald**, fora do Git. O Claude nunca as viu | 03/12/2026 |
| As 4 perguntas da família C (C01, C02, C03, C05) | **Claude**, a pedido dele, aceitas por ele no mesmo dia | 05/12/2026 |
| Código do `llm/` (contexto, validador, prompt, agente, athena) e os testes | **Claude**, a partir das regras decididas por ele, com explicação bloco a bloco | 25/11 a 03/12/2026 |
| App Streamlit, `avaliar.py`, `medir_chamada.py` | **Claude** | 29/11 a 03/12/2026 |
| `terraform apply` da identidade e do workgroup | **Ronald**, no terminal dele | 25/11/2026 |
| Decisão do arredondamento de dinheiro dividido (2 casas), e a confirmação das 4 notas de `CONFERIR` | **Ronald** decidiu; o Claude achou o conflito, propôs as 3 opções e escreveu a regra | 06/12/2026 |
| A rodada LACRADA, e a investigação dos dois zeros da família N | **Ronald** rodou, no terminal dele, e achou o defeito do próprio gabarito. O Claude conferiu a evidência no dbt e registrou | 06/12/2026 |
| O desfecho que falta no avaliador (`SEM_DADO_NO_RECORTE`) e o descarte da N06 | **Ronald** leu a resposta no detalhe e disse que ela declarou a ausência; o Claude pesou as três saídas e escreveu a defesa do descarte | 06/12/2026 |
| O defeito do `if resposta` no `avaliar.py`, achado pelo `situacao: null` da F03 | **Claude** achou, diagnosticou e consertou, com 3 testes de regressão | 06/12/2026 |

Sobre a família C ser do Claude: pergunta **aberta** pode ser, porque o conjunto aberto existe para
ajustar a instrução, e quem ajusta a instrução é o Claude. O que não pode é o Claude conhecer as
**lacradas**, que são a régua. A autoria das abertas muda quem aprendeu escrevendo, não a validade
da medição.

---

## 5. Decisões registradas

| ADR | O que decide |
|---|---|
| [0024](../adr/0024-agente-sem-dependencia-do-airflow.md) | O agente não depende do Airflow e recebe todo I/O de fora |
| [0010](../adr/0010-interface-do-agente.md) | A interface é um app Streamlit local, com SQL e custo à mostra. Emenda de 05/12/2026: o teto de sessão caiu para $0,15 e a justificativa foi refeita |

Princípio adotado em 30/11/2026, e que já custou trabalho para ser respeitado: **nada deve aparecer
pela primeira vez na rodada lacrada.** Foi por ele que a família C precisou existir em aberto antes
da medição, e por ele que a C05 foi escrita em 05/12, para que as duas variantes de recusa (termo
fora do dicionário e pergunta sobre o setor) rodassem em aberto primeiro.

---

## 6. Gate de domínio

**Não aconteceu.** A fase não fecha sem ele (Apêndice C da spec).

---

## 7. Pendências em 06/12/2026

1. **Passo 5: as 10 lacradas entram no repositório**, e isso é só do Ronald, porque o Claude Code
   nunca leu nem tocou o arquivo. Antes de entrar, duas edições dentro dele, as duas com o motivo
   escrito ao lado: a **N05** ganha o gabarito `1.29` (o dado responde, o gabarito dizia que não) e a
   **N06** sai da medição (a resposta certa é declarar a ausência, e o avaliador não tem desfecho para
   isso). Os passos 1 a 4 estão fechados: rodada aberta 22/22, instrução congelada no commit
   `611c2e7` (tag `fase-6-instrucao-congelada`), rodada lacrada **8/10 pela máquina e 9/9 depois da
   auditoria** (Seção 9 do relatório de validação).
2. **O desfecho `SEM_DADO_NO_RECORTE` no avaliador**, decidido e testado **antes** de qualquer
   rodada que valha nota. A instrução já manda declarar a ausência (regra 4 da TAREFA 2) e a
   avaliação não sabe pontuar isso: foi o que custou a N06.
3. **ADR do dicionário de dados incompleto.** O `_gold.yml` não documenta coluna que a tabela tem
   (gorjetas, as cinco de clima), e coluna fora do dicionário é coluna **sem `cuidado`**. Decisão com
   troca real: documentar engorda o prefixo cacheado e custa uma chamada fria por rodada. Só **depois**
   do passo 5, porque o `_gold.yml` é o contexto que estava congelado.
4. A DAG `llm_monthly_summary` (spec 9.3 "b"): SQL fixo calcula os deltas, o modelo só escreve a
   narrativa, e uma checagem confirma que todo número do texto existe na entrada.
5. O app nunca foi aberto no navegador: depende da sessão SSO. Primeiro comando, `./scripts/subir_app.sh`.
6. UX do app, por último, começando pela lista dele (combinado de 05/12/2026).
7. Publicar o app para outras pessoas é assunto de Fase 7, com ADR próprio. O problema não é o custo
   do modelo, é que um servidor público precisaria de credencial AWS de vida longa.
8. A conferência completa dos testes (`./scripts/testar.sh` com Docker ligado, Python 3.14 do Astro)
   não rodou em 06/12/2026: só o Mac. Fazer antes de fechar a fase.
