# Gate de domínio — Fase 7 (múltipla escolha)

- **Para quê:** o Apêndice C da spec. A fase não fecha sem este gate.
- **Formato:** 20 questões de múltipla escolha, uma alternativa certa em cada
  ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)).
- **Como responder:** pela página clicável (`gate-fase-7.html`, publicada como artifact) ou numa
  linha só no chat: `1C 2A 3D ...`. Sem olhar o repositório.
- **Gabarito:** fora do repositório até a resposta acontecer.
- **As alternativas erradas são os erros reais da fase**, tirados do registro de aprendizado: quem não
  entendeu o assunto não elimina por eliminação.

> Gerado por `scripts/gate/gerar_gate.py`. Não edite este arquivo à mão: edite a fonte e gere de novo,
> senão a página e o `.md` passam a dizer coisas diferentes.


---

## O que o CI é, e o que o verde dele não prova


**1.** Os 388 testes da suíte rodam num runner limpo do GitHub, sem nenhuma credencial da AWS. Qual é a razão de isso ser possível?

- **A)** O GitHub guarda a credencial cifrada em Secrets, e o runner a recebe sem expor no log.
- **B)** O CI escolhe só os testes que não tocam na nuvem e deixa o resto para o contêiner do Astro.
- **C)** Nenhum teste do projeto fala com a AWS: todos usam dublê, porque o ADR 0024 cobrou que todo I/O entrasse por parâmetro.
- **D)** O runner herda a sessão SSO da máquina que abriu o pull request, com validade de 8 horas.


**2.** O CI está verde num pull request. O que esse verde NÃO autoriza ninguém a concluir?

- **A)** Que o dado da Gold está certo. Quem responde por isso são os testes do dbt rodando na nuvem, não o CI.
- **B)** Que o código passou nos testes que nós escrevemos.
- **C)** Que nenhum arquivo de DAG tem erro de sintaxe de Python.
- **D)** Que o projeto dbt resolve todo ref() e source() sem inconsistência.


**3.** Quatro testes do projeto ficam de fora do CI, os de airflow/tests/dags/. Por quê?

- **A)** Porque são lentos: sozinhos levam mais tempo que os outros 388 juntos.
- **B)** Porque precisam de credencial da AWS para ler o catálogo do Glue.
- **C)** Porque falham em Python 3.14 e o projeto ainda não corrigiu isso.
- **D)** Porque o Cosmos usa LoadMode.DBT_LS, ou seja, roda dbt ls na hora de montar a DAG, e isso exige Airflow, Cosmos e o projeto dbt montados no mesmo lugar.


**4.** CI é a máquina que não é a sua reconstruindo e testando a cada mudança; CD é ela publicando quando o teste passa. Onde o projeto já tinha CD antes de a Fase 7 começar?

- **A)** Nas DAGs do Airflow, que publicam a Gold todo dia de madrugada.
- **B)** No app público do Streamlit Cloud, que se reconstrói sozinho a cada merge na main.
- **C)** No Power BI, que atualiza o modelo semântico depois de cada execução da DAG.
- **D)** Em lugar nenhum: o projeto não tem CD, e o ADR 0028 registra isso como recusado.


---

## Os cinco jobs, um a um


**5.** O arquivo .github/workflows/ci.yml declara quatro blocos de job, mas a página do pull request mostra cinco execuções. De onde sai a quinta?

- **A)** Do strategy.matrix do job da suíte, que declara Python 3.13 e 3.14: um bloco, duas execuções.
- **B)** Do job do dbt, que o GitHub divide em dois porque tem dbt parse e slim CI.
- **C)** Do actions/checkout@v5, que o GitHub conta como job próprio em cada execução.
- **D)** Do job de lint, que roda uma vez no push e outra no pull request.


**6.** Alguém apaga a linha `working-directory: airflow` do último passo do job da suíte e deixa o resto igual. O que acontece na execução seguinte?

- **A)** Nada muda: o pytest procura testes recursivamente a partir da raiz e encontra airflow/tests do mesmo jeito.
- **B)** O pytest coleta os 388 testes normalmente, mas todos quebram no import, com No module named 'include'.
- **C)** O pytest para antes de coletar qualquer coisa, com file or directory not found: tests, porque não existe pasta tests na raiz do repositório.
- **D)** O pytest roda por engano os testes de dbt/tests e o job fica verde dizendo a coisa errada.


**7.** O job do dbt roda com AWS_PROFILE=perfil-que-nao-existe-de-proposito. O que essa linha é?

- **A)** Um descuido: ficou de um teste local e ninguém tirou antes de empurrar.
- **B)** Um valor temporário, a ser trocado pelo papel de OIDC quando o slim CI entrar.
- **C)** O jeito de o dbt usar acesso anônimo de leitura no Athena, que não cobra varredura.
- **D)** Uma guarda: se alguém puser ali uma chamada que precisa de nuvem, o job quebra na hora em vez de passar a depender de credencial sem ninguém perceber.


**8.** O job `sintaxe das DAGs` roda `python -m compileall -q airflow/dags`. O que exatamente ele prova?

- **A)** Que cada DAG importa e aparece no DagBag sem erro.
- **B)** Só que nenhum arquivo de DAG tem erro de sintaxe de Python. Ele não prova que a DAG importa, nem que as tasks têm o retry certo.
- **C)** Que as tasks do Cosmos foram montadas a partir do projeto dbt.
- **D)** Que as DAGs rodam em Python 3.14, que é o da imagem do Astro.


---

## Slim CI e estado versionado


**9.** O ADR 0028 afirmou que o slim CI dependia de publicar o manifesto no S3, de leitura por OIDC e de mexer na DAG. A medição de 15/12/2026 derrubou isso. O que de fato faltava?

- **A)** Uma versão mais nova do dbt, que passou a aceitar state:modified sem conexão.
- **B)** Trocar o adaptador do Athena por um que leia o catálogo sem assumir papel.
- **C)** Rodar o dbt deps antes do parse, que era o passo que exigia rede.
- **D)** Só ter com o que comparar. parse e ls são comandos de leitura de arquivo: resolvem ref() e source() lendo o projeto, não o catálogo.


**10.** O estado de referência podia ter ficado guardado como artefato de execução do CI, em vez de versionado em dbt/estado/. Por que essa alternativa foi recusada?

- **A)** Porque artefato de execução não pode ser lido por outro job do mesmo workflow.
- **B)** Porque artefato expira, 90 dias no padrão, e então não existe no primeiro pull request depois da expiração. Estado que some é estado que mente no pior dia.
- **C)** Porque o manifesto tem 1,2 MB e passa do limite de tamanho de artefato.
- **D)** Porque guardar artefato é cobrado por GB armazenado, e a fase inteira foi feita a custo zero.


**11.** O slim CI diz quais nós o pull request muda, mas não roda o SQL desses models. Por que essa parte ficou recusada por enquanto?

- **A)** Porque construir no CI seria dbt build --select state:modified+ --defer, e isso é varredura paga no Athena a cada pull request, mais papel por OIDC e escrita num schema de dev. Custo recorrente para um problema que ainda não existe.
- **B)** Porque o Athena não aceita duas sessões de escrita ao mesmo tempo, e a DAG já ocupa a dele.
- **C)** Porque tabela Iceberg não pode ser construída a partir de um runner de fora da conta.
- **D)** Porque o job do dbt roda em Python 3.13 e o --defer exige 3.14.


**12.** O estado versionado tem um risco que é o mais difícil de notar de todos. Qual?

- **A)** Ele quebra o CI quando alguém mexe num model sem atualizar o arquivo, e o pull request trava.
- **B)** Cada fotografia acrescenta 1,2 MB ao repositório, e o diff fica grande.
- **C)** Ele envelhece calado: se ninguém atualizar, o CI segue verde e passa a responder sobre um passado. Não quebra nada e informa errado.
- **D)** Ele guarda nome de perfil e bucket da AWS, e o repositório é público.


---

## Lint: forma, não resultado


**13.** Lint e suíte de testes são duas redes diferentes, e pegam peixes diferentes. O que cada uma cobra?

- **A)** O lint cobra resultado da conta e a suíte cobra forma do código; por isso o lint roda depois.
- **B)** O lint confere forma (import que sobrou, nome ambíguo, coisa fora de ordem) e não tem opinião nenhuma sobre o resultado da conta. Quem cobra resultado são os 388 testes.
- **C)** As duas conferem a mesma coisa, e o lint existe só para ser mais rápido que a suíte.
- **D)** O lint confere o SQL dos models e a suíte confere o Python.


**14.** A versão do ruff está fixada em 0.14.2 no workflow. Por quê?

- **A)** Para o runner não precisar baixar a versão mais nova a cada execução.
- **B)** Porque a 0.14.2 é a última que entende o formato do ruff.toml usado aqui.
- **C)** Porque o ADR 0028 exige que toda ferramenta do CI tenha versão travada, sem exceção.
- **D)** Porque lint que se atualiza sozinho reprova um pull request que não mudou nada: regra nova chegando sem aviso é CI instável, e CI instável deixa de ser lido.


**15.** O `ruff format` ficou de fora do projeto de propósito. Qual é o motivo escrito no ruff.toml?

- **A)** O repositório é material de estudo: os comentários longos, as tabelas em comentário e o alinhamento em coluna são conteúdo, e um formatador reescreveria tudo isso sem ler.
- **B)** O ruff format briga com o line-length de 110 e reformata o arquivo inteiro a cada execução.
- **C)** Formatar automaticamente apagaria os `# noqa` que o projeto usa como exceção.
- **D)** O formatador não entende f-string do Python 3.14, que é a versão da imagem do Astro.


---

## A medição de outubro e as duas armadilhas


**16.** A primeira consulta à ml_forecast_demanda devolveu 44.312.898 corridas previstas para outubro/2026, o dobro do esperado. Qual era a causa?

- **A)** A tabela guarda previsão por hora e por zona, e somar as duas colunas duplica o total.
- **B)** O filtro pegou tipo_rodada = 'producao' e também as rodadas de teste, que têm o mesmo volume.
- **C)** A tabela guarda duas execuções de produção para outubro, idênticas no total. Somar sem filtrar `execucao` soma as duas.
- **D)** O mês de outubro aparece em dois particionamentos, source_month e mes_alvo, e o JOIN multiplicou as linhas.


**17.** Na comparação previsão × realizado, 7.049 dos 194.928 pares hora × zona não têm linha no fato, porque não houve corrida nenhuma ali. Por que usar LEFT JOIN com coalesce(corridas, 0) em vez de JOIN?

- **A)** Porque o JOIN devolveria erro no Athena quando a chave da direita não existe.
- **B)** Porque o coalesce é mais barato: ele evita a varredura da tabela de fato nos pares vazios.
- **C)** Porque o LEFT JOIN preserva a ordem das zonas, e a previsão depende dessa ordem.
- **D)** Porque com JOIN esses pares saem da conta dos dois lados, e o modelo passa a parecer melhor do que é. A soma honesta conta a hora sem corrida como zero.


**18.** A Fase 6 registrou a mesma previsão de outubro (22.156.449) e um realizado parecido, mas marcou a comparação como NÃO VERIFICADA. O que a medição da Fase 7 mudou?

- **A)** Passou a juntar as duas tabelas pelas chaves, hora e zona, o que torna o recorte idêntico por construção: 262 zonas × 744 horas dos dois lados. Antes os dois números vinham de tabelas com grão diferente.
- **B)** Passou a usar o perfil rideshare-agente, que enxerga partições que o perfil anterior não enxergava.
- **C)** Esperou o mês de outubro fechar: na Fase 6 ainda faltavam dias de dado no fato.
- **D)** Trocou a métrica: em vez de comparar soma com soma, passou a comparar a média por hora.


---

## Gatilhos, permissão e concorrência


**19.** O workflow declara `permissions: contents: read`. O que isso faz?

- **A)** Libera a leitura do repositório para o runner, que sem essa linha não conseguiria fazer o checkout.
- **B)** Dá aos jobs a permissão mínima de que precisam, que é ler o repositório. Nada ali escreve no GitHub, publica pacote ou assume papel na AWS, então nada mais é concedido.
- **C)** Impede que um pull request vindo de um fork rode o workflow.
- **D)** Marca o repositório como público, que é o que permite o app ler a branch main.


**20.** O bloco `concurrency` com `cancel-in-progress: true` agrupa por `ci-${{ github.ref }}`. Qual é o efeito e o motivo?

- **A)** Dois pull requests nunca rodam ao mesmo tempo, o que evita dois jobs disputando o mesmo runner.
- **B)** Os cinco jobs passam a rodar em fila, um depois do outro, o que torna o log mais fácil de ler.
- **C)** Push em cima de push na mesma branch cancela a execução anterior, porque a resposta que interessa é a do último commit, e runner parado é fila para todo mundo.
- **D)** A execução anterior termina, mas o resultado dela não aparece no pull request, para não confundir quem revisa.


---

## Resultado

Este arquivo é **gerado** e só tem as perguntas. A resposta, o gabarito, a correção e a nota ficam em
`gate-fase-7-resultado.md`, escrito depois que ele responde.
