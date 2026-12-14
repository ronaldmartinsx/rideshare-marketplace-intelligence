# Gate de domínio — Fase 6 (múltipla escolha)

- **Para quê:** o Apêndice C da spec. A fase não fecha sem este gate.
- **Formato:** 20 questões de múltipla escolha, uma alternativa certa em cada
  ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)).
- **Como responder:** pela página clicável (`gate-fase-6.html`, publicada como artifact) ou numa
  linha só no chat: `1C 2A 3D ...`. Sem olhar o repositório.
- **Gabarito:** fora do repositório até a resposta acontecer.
- **As alternativas erradas são os erros reais da fase**, tirados do registro de aprendizado: quem não
  entendeu o assunto não elimina por eliminação.

> Gerado por `scripts/gate/gerar_gate.py`. Não edite este arquivo à mão: edite a fonte e gere de novo,
> senão a página e o `.md` passam a dizer coisas diferentes.


---

## Como a chamada ao modelo funciona e o que ela custa


**1.** Numa chamada à API do modelo, qual ponta costuma dominar a conta deste projeto, e por quê?

- **A)** A entrada, porque o dicionário de dados tem quase 17 mil caracteres.
- **B)** As duas igualmente, porque a API cobra o mesmo preço por token nos dois sentidos.
- **C)** A entrada, porque ela é reenviada inteira a cada pergunta da sessão.
- **D)** A saída, porque ela inclui a deliberação do modelo e é cobrada mais caro por token.


**2.** Em 05/12/2026 a instrução do agente ficou MAIS LONGA e a pergunta morna ficou 2,07x mais barata. Qual é a explicação?

- **A)** A instrução nova disse exatamente como formatar o número, e a saída caiu de 442 para 112 tokens.
- **B)** O texto mais longo comprime melhor, e a API cobra por byte comprimido.
- **C)** A instrução mais longa aumentou o desconto do cache, que é proporcional ao tamanho do prefixo.
- **D)** O modelo passou a recusar mais perguntas, e recusa não é cobrada.


**3.** O cache de prompt só desconta se o texto cacheado for:

- **A)** menor que 20 mil caracteres e estiver no fim da mensagem.
- **B)** parecido com o da chamada anterior, com até 5% de diferença.
- **C)** idêntico byte a byte e estiver no começo, antes do breakpoint.
- **D)** repetido dentro da mesma pergunta, pelo menos duas vezes.


**4.** Alguém põe a data de hoje na primeira linha da instrução. O que acontece com o custo?

- **A)** Nada: a data ocupa poucos tokens.
- **B)** Sobe muito: o prefixo muda, o cache deixa de acertar, e cada chamada paga escrita em vez de leitura.
- **C)** Cai, porque o modelo passa a entender melhor o recorte do dado.
- **D)** Sobe só no primeiro dia, e depois o cache se ajusta sozinho.


---

## O guardrail e o SQL


**5.** O contexto estruturado junta duas fontes. O que o _gold.yml acrescenta ao que a Glue já entrega?

- **A)** Os nomes e os tipos das colunas, que a Glue não tem.
- **B)** A lista de partições disponíveis em cada tabela.
- **C)** As permissões de leitura de cada tabela.
- **D)** Grão, descrição, fórmula, chave de junção e o campo cuidado, que a Glue não tem.


**6.** O que é um "SQL válido-mas-errado", e qual camada do guardrail o barra?

- **A)** SQL com erro de sintaxe; o validador barra.
- **B)** SQL impecável sobre a tabela ou o filtro errado; NENHUMA camada barra, e é por isso que existem as perguntas-ouro.
- **C)** SQL que varre demais; o teto do workgroup barra.
- **D)** SQL que tenta escrever na Gold; a identidade barra.


**7.** Por que o validador lê a árvore da consulta com sqlglot em vez de usar expressão regular?

- **A)** Porque a regex responde "achei a palavra?" e o parser responde "esta tabela de fato está sem filtro de partição?"; '2026--09' tem dois hifens dentro de uma string e não é comentário.
- **B)** Porque expressão regular não roda dentro do Airflow.
- **C)** Porque o parser é mais rápido em consultas grandes.
- **D)** Porque o sqlglot também corrige o SQL quando ele está errado.


**8.** As três camadas do guardrail são:

- **A)** validador de SQL, revisão humana e teto de gasto por sessão.
- **B)** prompt pedindo cuidado, validador de SQL e conferência de números.
- **C)** identidade só de leitura, teto de bytes por consulta no workgroup, e validador de SQL com seis regras.
- **D)** firewall da VPC, política do bucket e papel do IAM.


**9.** Rodar o app com o papel rideshare-admin em vez do RideshareAgenteGold:

- **A)** é indiferente: o validador continua barrando o que importa.
- **B)** funciona e é PIOR que não rodar, porque desliga a camada 1 sem nada falhar.
- **C)** quebra na hora, porque o workgroup recusa a identidade.
- **D)** só muda o custo da consulta.


---

## Medição, e por que ela não é teste


**10.** O projeto tem centenas de testes automáticos. Por que as perguntas-ouro precisam existir?

- **A)** Porque os testes não cobrem o código do agente.
- **B)** Porque a API exige um conjunto de avaliação para liberar o cache.
- **C)** Porque elas substituem os testes quando o modelo muda de versão.
- **D)** Porque teste prova que o código OBEDECE; só a medição contra o dado prova que o sistema ACERTA.


**11.** Por que dez perguntas-ouro ficaram FORA do Git até a medição terminar?

- **A)** Porque o Claude ajusta a instrução olhando as abertas; se ele visse as lacradas, a régua mediria o ajuste, não o agente.
- **B)** Para o arquivo não pesar no repositório.
- **C)** Porque elas contêm dado sensível da TLC.
- **D)** Porque o GitHub bloqueia arquivos com gabarito.


**12.** Qual é a diferença entre os desfechos NAO_RESPONDIVEL e SEM_DADO_NO_RECORTE?

- **A)** Nenhuma: são dois nomes para a mesma coisa.
- **B)** O primeiro é erro do agente; o segundo é erro do Athena.
- **C)** O primeiro é quando o dado NÃO EXISTE no projeto (cancelamento, por exemplo); o segundo é quando a coluna existe mas o recorte pedido vem vazio.
- **D)** O primeiro vale 0,0 e o segundo vale 1,0 automaticamente.


**13.** Na rodada lacrada de 06/12/2026, duas perguntas da família N deram zero. Investigando, o que se descobriu?

- **A)** O agente alucinou dois números.
- **B)** O Athena recusou as duas consultas por falta de filtro de partição.
- **C)** O modelo tinha mudado de versão no meio da rodada.
- **D)** O defeito era da PROVA: as perguntas afirmavam que o dado não tinha gorjeta nem clima, e ele tem os dois.


**14.** Por que corrigir aquele gabarito depois de ver o resultado NÃO contaminou a medição?

- **A)** Porque o Ronald autorizou a correção por escrito.
- **B)** Porque a evidência não depende da resposta do agente: gorjetas_total está no SQL versionado e continuaria lá se ele tivesse recusado.
- **C)** Porque as duas perguntas foram descartadas da conta.
- **D)** Porque a rodada foi refeita inteira depois da correção.


---

## O resumo mensal e a fronteira do número


**15.** No resumo mensal, onde o número é calculado?

- **A)** Em SQL, inclusive o arredondamento e a conversão para texto; o modelo só redige.
- **B)** No modelo, que recebe os dados brutos e faz as contas.
- **C)** Em pandas, dentro da task narrar.
- **D)** Metade em SQL e metade no modelo, conforme a métrica.


**16.** Todas as colunas numéricas do resumo saem do SQL com cast(... as varchar). Se alguém tirar esse cast, o que acontece?

- **A)** A consulta falha no Athena.
- **B)** O Airflow recusa o XCom.
- **C)** Nada falha: o pandas devolve 20491199.0, o modelo escreve "20.491.199", a conferência compara com "204911990" e PARA DE CONFERIR sem avisar.
- **D)** O modelo passa a arredondar sozinho, e a conferência reprova o texto.


**17.** A conferência de números liberava os PEDAÇOS de cada célula, para a narrativa poder escrever "setembro de 2026" a partir de 2026-09. Qual era o buraco?

- **A)** Ela deixava o modelo citar número de outro mês.
- **B)** Ela rejeitava datas escritas por extenso.
- **C)** Ela não conferia a coluna de zonas.
- **D)** A mesma regra liberava o 27 de 27.44, então o modelo podia escrever "27%" e passar na conferência.


**18.** Um resumo publicado diz "o take rate subiu 0,57% contra agosto". O CSV traz variacao_mes_anterior = 0.57 e unidade_da_variacao = pp. A conferência de números aprovou. O texto está:

- **A)** certo, porque o dígito 0,57 está no CSV.
- **B)** errado: 0,57 pp não é 0,57%, e a conferência não pega isso porque ela confere dígito, não unidade.
- **C)** errado, e a conferência deveria ter pego, porque ela compara unidades.
- **D)** impossível de avaliar sem ver o SQL.


---

## As travas, e o Streamlit


**19.** "Trava que é um passo, um dia é esquecida; trava que é pré-requisito, não." Qual exemplo da Fase 6 é um pré-requisito?

- **A)** O comentário no topo do perguntar.py avisando que o script gasta.
- **B)** A lista de verificação antes de rodar a rodada lacrada.
- **C)** O cliente_da_api() se recusar a existir sem autorização registrada.
- **D)** O aviso na tela do app dizendo quanto a próxima pergunta custa.


**20.** O Streamlit roda o script inteiro a cada interação, e o st.session_state sobrevive a essas reexecuções. Qual consequência é verdadeira?

- **A)** A chamada paga tem de ficar DENTRO do if clicou:, e um guard de "já apliquei" no session_state deixa a página sem CSS da segunda execução em diante.
- **B)** A chamada paga precisa ficar fora do if clicou:, para não se perder na reexecução.
- **C)** A folha de estilo pode ser emitida uma vez só, guardando um "já apliquei" no session_state.
- **D)** Nada precisa de cache, porque o script é rápido.


---

## Resultado

- [ ] Passou: a fase pode fechar.
- [ ] Revisar: listar os tópicos e repetir a aula com outra analogia.

> A avaliação, o gabarito e a nota entram aqui depois de você responder.
