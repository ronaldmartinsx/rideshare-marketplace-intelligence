# Fase 6: Agente NL2SQL e resumo mensal (registro de aprendizado)

- **Período:** aberta em 23/11/2026, **em andamento** (este registro é parcial, de 13/12/2026).
- **Objetivo:** um agente que responde pergunta em português sobre a Gold, com guardrail provado, e
  o resumo mensal automático (spec 9.3).
- **Estado:** o agente responde, as três camadas do guardrail estão provadas, o conjunto-ouro está
  escrito e **inteiro no repositório** (passo 5, 10/12/2026), a instrução foi congelada e a **rodada
  lacrada deu 9/9 pontuáveis** (06/12/2026). O app está **no ar em modo demonstração**
  (https://agente-rideshare.streamlit.app, ADR 0026). O ADR 0025 foi aplicado e a rodada de
  confirmação das 24 abertas fechou em **24/24** (conferência das 5 pendentes em 13/12/2026, Seção 16
  do relatório de validação). O **resumo mensal** rodou e publicou em 13/12/2026 (Seção 18), o
  `./scripts/testar.sh` completo passou no mesmo dia (284 testes distintos, conferência completa) e o
  **gate passou com 18/20**. Falta só o **PR** para a main.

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
| Resumo mensal (08/12) | SQL fixo calcula tudo, o modelo só redige, e a conferência de números é pré-requisito da publicação | `airflow/include/llm/resumo.py`, `airflow/dags/llm_monthly_summary.py` |
| Terceiro desfecho (08/12) | `SEM_DADO_NO_RECORTE` no avaliador: o recorte vazio deixa de virar 0,0 | `scripts/fase-6/avaliar.py` |
| UX do app (09/12) | Tema do design system Bancada, conversa, painéis de contexto e rodapé do portfólio | `app/tema.py`, `app/componentes.py`, `.streamlit/config.toml` |
| Modo demonstração (09/12) | Quatro respostas gravadas de uma execução real, para o app ir ao ar sem credencial nenhuma | `app/demo.py`, [ADR 0026](../adr/0026-app-publico-em-modo-demonstracao.md) |
| Segunda revisão da tela (13/12) | Linha de metadados no lugar dos chips, cartões com etiqueta derivada da resposta, uma resposta por vez, abas no fim e nenhum elemento desativado | `app/componentes.py`, `app/tema.py`, Seção 17 do relatório |
| Resumo mensal publicado (13/12) | A DAG rodou de verdade pela primeira vez e gravou `resumo-2026-10.md` no S3, com os CSV e o SQL dentro do documento | `infra/terraform/iam_airflow.tf`, Seção 18 do relatório |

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

**O tipo de uma coluna é uma garantia barata.** No resumo mensal, toda coluna numérica sai do SQL
com `cast(... as varchar)`. Parece exagero, e é a trava mais importante da peça. O número vai do
Athena ao prompt passando por pandas, e pandas que recebe inteiro com nulo devolve `20491199.0`: o
modelo escreveria "20.491.199", a conferência compararia com "204911990", e não casaria. Nada
falharia, só pararia de conferir. A ponte: é a coluna do Power Query tipada como Texto de propósito,
para o CEP com zero à esquerda não virar número. Tipo errado no meio do caminho não dá erro, dá
resultado diferente.

**Asset do Airflow é contrato de dado pronto, não de task terminada.** O Asset `gold_previsao` é
publicado pelo `outlets` da task `conferir` da `ml_forecast`, não pela `executar`. O que a DAG de
baixo espera não é "o treino rodou": é "a previsão foi gravada e relida". Publicar no fim da
execução avisaria mais cedo e entregaria dado pela metade. A ponte com o Power BI: é a diferença
entre "a atualização começou" e "a atualização terminou com sucesso", e só a segunda serve para
disparar alguém.

**A porta que eu tinha dado como fechada.** Eu registrei, na pendência 7, que publicar o app
exigia credencial AWS de vida longa, e parei ali. O Ronald voltou com a pergunta certa: *e se o app
não precisasse consultar nada?* A restrição que eu tratei como propriedade do problema era
propriedade de **uma** solução, a de servir resposta nova a cada clique. Servindo resposta gravada,
as três travas caem de uma vez, porque não existe chamada. A lição não é sobre Streamlit: quando
uma decisão vira "não dá", vale conferir se o que não dá é o objetivo ou o caminho que eu escolhi
para ele.

**Streamlit, parte 2: o que sobrevive à reexecução e o que não.** A folha de estilo nasceu com
um guard em `st.session_state` para "não injetar duas vezes". Ela foi emitida na primeira execução
e nunca mais: o Streamlit **reconstrói a página do zero** a cada interação, e o `session_state`
**sobrevive**. Da segunda execução em diante, página sem CSS. A ponte que fecha a ideia: é a
diferença entre o que está no relatório e o que está no modelo. O relatório é redesenhado a cada
clique; o modelo continua carregado. Guardar no modelo a decisão de "já desenhei" é garantir que
na segunda vez não se desenha nada.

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

**A regra escrita para o caso fácil abriu a porta do caso grave (08/12/2026).** Na conferência de
números do resumo, a função que lista o que o modelo pode citar liberava os **pedaços** de toda
célula: de `2026-09` saem `202609`, `2026` e `09`, e é isso que permite a narrativa escrever
"setembro de 2026". A mesma regra, aplicada a `27.44`, liberava o `27`. Ou seja: o modelo podia
escrever "o take rate ficou em 27%", arredondar por conta própria, e **passar na conferência que
existe para impedir exatamente isso**. O teste falhou na primeira execução e mostrou. Conserto: só
célula no formato de data libera os pedaços. A lição não é nova, é a mesma de toda esta fase vista
de outro ângulo: a regra conveniente para o caso natural costuma ser larga demais para o caso
perigoso, e a largura não falha, ela aprova.

**Uma previsão minha num ADR estava errada, e o erro é informativo (08/12/2026).** O ADR 0024
terminava dizendo que a DAG do resumo reusaria o `athena.executar` e o `prompt`. As duas estavam
erradas. O `athena.executar` manda o workgroup do agente escrito no código, e o papel do Airflow não
tem permissão nele: a camada 1 do guardrail funcionou como projetada, e a porta do agente não serve
para a DAG. O `prompt` leva o dicionário de 16.977 caracteres, que num resumo só convidaria o modelo
a recalcular. Virou emenda no ADR, não correção silenciosa, porque a previsão errada ensina mais que
a decisão certa: eu previ reúso onde a separação de identidades proibia reúso, e foi a própria trava
que me parou.

**Nada falha enquanto não roda, e a trava certa é que avisa (13/12/2026).** A DAG do resumo foi
escrita em 08/12 apontando para `llm/resumos/` no S3. A política do Airflow dava escrita em
`bronze/*`, nos prefixos do dbt, nos de controle e em `ml/*`, e em nada mais. Durante cinco dias o
projeto teve uma peça pronta, com 30 testes verdes, que não tinha permissão de fazer a única coisa
que ela existe para fazer. Nenhum teste pegaria: teste não pede permissão à AWS, e a permissão é o
que faltava.

Duas lições, e a segunda eu não esperava. A primeira: **peça que grava fora do caminho já conhecido
precisa da política junto, no mesmo commit.** A segunda: foi a trava que avisou. A camada 1 do
guardrail (identidade que só faz o que está escrito) transformou um caminho não autorizado num erro
alto e claro, em vez de uma gravação silenciosa em lugar nenhum. É a segunda vez na fase que uma
separação de identidades para uma peça nova, e as duas vezes o aprendizado foi o mesmo: a trava que
incomoda é a que funciona.

**`dags test` responde a pergunta "este código roda?", não "esta DAG rodaria?" (13/12/2026).** Com a
permissão concedida, a task `publicar` foi limpa para rodar sozinha e ficou presa em `queued`. A DAG
estava pausada, e nunca tinha deixado de estar: o `dags test` executa no próprio processo da CLI e
ignora a pausa, enquanto o scheduler não olha DAG pausada. Os três degraus da medição rodaram por
causa disso, e eu li aquilo como "a DAG roda". Rodava o código; a DAG, não. Despausar, deixar o
scheduler trabalhar e pausar de novo resolveu, e a ponte com o Power BI é direta: executar a consulta
no Power Query não é o mesmo que a atualização agendada estar ligada.

**Afirmação sobre o fim da série envelhece calada (10 e 13/12/2026).** O pipeline construiu
2026-10 sozinho, como a spec 3.5 promete, e três lugares continuaram dizendo "2024-01 a 2026-09":
o Anexo A das perguntas-ouro, o `RECORTE_DOS_DADOS` do `include/llm/config.py` e, por causa dele, o
chip do app **público**. Quem derrubou foi a pergunta-ouro H01 numa rodada paga, não os 276 testes:
o teste que existia comparava a constante do app com o anexo, e os dois estavam igualmente velhos.
**Teste que compara duas cópias da mesma frase garante coerência, nunca verdade.**

A decisão de 13/12 é a parte que eu não teria tomado sozinho: em vez de ancorar a H01 numa janela
fechada e nunca mais mexer nela, ela **continua perguntando pelo fim da série**, com o gabarito
carregando a data em que foi conferido. O gabarito vence de propósito. O raciocínio: a comparabilidade
entre rodadas já é da H02, que tem janela fechada, e a H01 é o único alarme barato contra recorte
velho. Uma pergunta que custa $0,0116 e acha uma afirmação errada no ar vale mais que um gabarito
cômodo. A régua geral que fica: **quando um artefato afirma algo que o mundo pode mudar sozinho, ou
ele carrega a data da última conferência, ou ele mente em silêncio.**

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
| O desfecho `SEM_DADO_NO_RECORTE` no avaliador, com 6 testes | **Claude**, sozinho, a pedido dele de caminhar com as próprias pernas. A decisão de a máquina não dar nota ali é minha e precisa do OK dele | 08/12/2026 |
| `include/llm/resumo.py`, a DAG `llm_monthly_summary` e 30 testes | **Claude**, idem. As fórmulas são as do `_gold.yml`; nenhuma métrica nova foi inventada | 08/12/2026 |
| ADR 0025 (dicionário incompleto) e a emenda do ADR 0024 | **Claude** escreveu; os dois estão **propostos**, não aceitos | 08/12/2026 |
| A lista de ajustes da tela do app, em duas rodadas de revisão | **Ronald** olhou e listou; o Claude implementou e explicou cada troca | 08 e 09/12/2026 |
| Tema, componentes e conversa do app, com 9 guardas | **Claude**, portando o design system e o app de frotas que ele já tinha | 09/12/2026 |
| A ideia do modo demonstração, que destravou a publicação | **Ronald**. O Claude tinha fechado a porta ("precisa de credencial de vida longa") e não tinha visto a saída | 09/12/2026 |
| Código do modo demonstração, 9 guardas e o ADR 0026 | **Claude** | 09/12/2026 |
| A segunda revisão da tela (9 blocos, com critérios de aceite escritos) e a decisão dos 5 pontos de colisão | **Ronald** escreveu a lista e decidiu os 5; o Claude achou as colisões, propôs cada saída e implementou | 13/12/2026 |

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
| [0024](../adr/0024-agente-sem-dependencia-do-airflow.md), emenda de 08/12/2026 | A DAG do resumo **não** reusa o `athena.executar` (workgroup do agente, sem permissão para o Airflow) nem o `prompt` (dicionário que convidaria a recalcular) |
| [0025](../adr/0025-dicionario-de-dados-incompleto.md) | **Aceito e aplicado em 10/12/2026.** Coluna com armadilha ganha `description` no `_gold.yml`. Confirmado pela rodada das 24, fechada em 24/24 (Seção 16 do relatório) |
| [0025](../adr/0025-dicionario-de-dados-incompleto.md), decisão de 13/12/2026 | A H01 continua perguntando pelo fim da série, com gabarito datado que **vence de propósito**: é o único alarme do projeto contra recorte velho. A comparabilidade entre rodadas é da H02 |
| [0010](../adr/0010-interface-do-agente.md), emenda de 09/12/2026 | A tela virou conversa com o design system Bancada; o custo saiu do rótulo do botão e passou ao chip e ao campo, com a mesma porta de autorização |
| [0026](../adr/0026-app-publico-em-modo-demonstracao.md) | O app vai ao ar em modo demonstração, com respostas gravadas de execução real e sem caminho até a nuvem |
| [0010](../adr/0010-interface-do-agente.md), emenda de 13/12/2026 | A primeira tela é a ação: contexto vira duas linhas no topo, os três painéis descem para abas depois da resposta, e a versão pública mostra **uma** resposta por vez, sem nenhum elemento desativado |

Princípio adotado em 30/11/2026, e que já custou trabalho para ser respeitado: **nada deve aparecer
pela primeira vez na rodada lacrada.** Foi por ele que a família C precisou existir em aberto antes
da medição, e por ele que a C05 foi escrita em 05/12, para que as duas variantes de recusa (termo
fora do dicionário e pergunta sobre o setor) rodassem em aberto primeiro.

---

## 6. Gate de domínio

**Feito em 13/12/2026: 18 de 20, passou.** Formato novo, de múltipla escolha, decidido por ele no
mesmo dia ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)) porque um gate de 40 a 60
minutos atrasava o fechamento de cada fase.

As respostas, a correção dos dois erros e a ressalva sobre a nota de corte estão em
[docs/guias/gate-fase-6-resultado.md](../guias/gate-fase-6-resultado.md). Em uma linha: os dois erros
(questões 1 e 20) são do **mesmo tipo**, e nenhum é de código. Os dois são sobre **o que sobrevive e o
que é refeito**: o prefixo cacheado, na 1, e o `session_state`, na 20. É o tema da fase inteira visto
de outro ângulo.

O que o formato novo não prova está escrito no ADR 0027, e vale repetir aqui: múltipla escolha mede
reconhecimento, não explicação com as próprias palavras.

---

## 7. Pendências em 08/12/2026

O que mudou desde 06/12: a pendência 2 (desfecho do avaliador) está **feita**, a 3 (ADR do
dicionário) está **escrita e proposta**, a 4 (DAG do resumo) está **construída e não medida**, e a 8
(conferência completa dos testes) **passou**. Ficou assim:

| # | pendência | de quem | por quê |
|---|---|---|---|
| 1 | ~~Passo 5: as 10 lacradas entram no repositório~~ **FEITO em 10/12/2026**, commit `8b6c5be` | foi dele, como tinha de ser | o ciclo das perguntas-ouro fechou; o 9/9 agora é auditável por qualquer pessoa |
| 2 | ~~Rodar o resumo mensal de verdade~~ **FEITO em 13/12/2026**: rodou nos três degraus e publicou `resumo-2026-10.md` no S3 ($0,03437, 24 números conferidos). Achou duas coisas: a permissão de escrita que nunca existiu e a pausa que o `dags test` ignora | ele autorizou cada degrau e rodou o `terraform apply` | Seção 18 do relatório de validação |
| 3 | ~~Aplicar o ADR 0025 e confirmar com as 24 abertas~~ **FEITO**: as `description` em 10/12/2026 (+627 caracteres, ~157 tokens), a rodada no mesmo dia ($0,35368) e a conferência das 5 pendentes em **13/12/2026**, fechando **24/24** | rodada dele, conferência dos dois | o que se sabe do agente agora foi medido com o dicionário corrigido. A **lacrada**, não: o 9/9 segue medido com o dicionário incompleto (Seção 16.5) |
| 4 | **Abrir o app no navegador** (`./scripts/subir_app.sh`) | **Ronald** | depende da sessão SSO dele |
| 5 | ~~UX do app~~ **FEITA em 09/12/2026**, em duas rodadas de revisão dele | Ronald listou, Claude fez | Seção 13 do relatório de validação |
| 6 | ~~Gate de domínio~~ **FEITO em 13/12/2026: 18/20, passou** (Seção 6). O formato virou múltipla escolha, a pedido dele, por tempo ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)) | ele respondeu, o Claude corrigiu | a fase pode fechar |
| 7 | ~~Publicar o app~~ **NO AR em 10/12/2026**: https://agente-rideshare.streamlit.app | feito | gravação de $0,03568, [ADR 0026](../adr/0026-app-publico-em-modo-demonstracao.md), Seção 14 do relatório |

Os passos 1 a 4 da medição continuam fechados: rodada aberta 22/22, instrução congelada no commit
`611c2e7` (tag `fase-6-instrucao-congelada`), rodada lacrada **8/10 pela máquina e 9/9 depois da
auditoria** (Seção 9 do relatório de validação).

Duas coisas que precisam do OK dele, e que o Claude decidiu sozinho em 08/12/2026, por causa do
pedido de caminhar com as próprias pernas:

1. **A máquina não dá nota no desfecho `SEM_DADO_NO_RECORTE`** (sai sempre `CONFERIR`). Os três
   motivos estão na Seção 10.2 do relatório de validação. Se ele preferir nota automática no caso de
   recorte vazio com frase de ausência, é uma linha de código e um teste.
2. **O destino do resumo é o S3**, não `docs/resumos/`. A spec 9.3 "b" aceita os dois; o contêiner do
   Astro monta só a pasta `dbt/`, então um arquivo escrito em `docs/` pela DAG não existiria no Mac.
