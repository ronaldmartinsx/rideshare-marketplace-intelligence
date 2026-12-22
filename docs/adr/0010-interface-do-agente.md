# ADR 0010: A interface do agente é um app Streamlit, rodando local

- **Status:** Decidido em 15/10/2026 (Fase 1, antecipado); escrito e aplicado na Fase 6, 03/12/2026
- **Atenção ao ler:** o corpo abaixo afirma, em três lugares, que o app **não é publicado**. Isso valeu até 10/12/2026 e foi revisto pelo [ADR 0026](0026-app-publico-em-modo-demonstracao.md): existe uma versão pública em modo demonstração, que serve respostas gravadas e não tem caminho até a AWS nem até a API. O app com pergunta livre, credencial e teto de gasto continua só no Mac. As emendas estão no fim do arquivo
- **Data:** 15/10/2026 (decisão) · 03/12/2026 (registro e implementação)
- **Fase:** 1 (decisão) · 6 (aplicação)
- **Relacionado:** spec 9.1 "a" (Interface), spec 11.1, ADR 0024 (agente sem dependência do
  Airflow), ADR 0018 (identidade de leitura do Power BI), ADR 0019 (relatório de página única)
- **Não decide:** *onde o agente mora* (ADR 0022) nem *como ele funciona* (ADR 0024). Este ADR
  trata só da porta de entrada da pessoa

## Contexto

A spec deixou isto aberto, com data marcada: *"**Interface:** CLI ou Streamlit simples. ⚠️ Decidir
na Fase 6."* A decisão foi antecipada em 15/10/2026, quando ficou claro que o Power BI não poderia
ser a interface do agente, e nunca foi escrita — o `docs/adr/` saltava de 0009 para 0011.

Ao fim do passo 4 da Fase 6 o agente já funcionava ponta a ponta, mas só pelo terminal:

```
uv run --no-project --with "sqlglot==30.23.0" --with "PyYAML==6.0.3" \
    --with "anthropic==2.14.0" --with boto3 python scripts/fase-6/perguntar.py
```

Para o Ronald isso basta. Para qualquer outra pessoa — um recrutador, um colega, o amigo que
ajudou com as perguntas-ouro — é uma barreira de três itens: Python com `uv`, perfil SSO
configurado e disposição para colar uma linha de quatro quebras. E a spec pede explicitamente que a
saída mostre *"a resposta, o número e **o SQL usado**, para dar transparência"*: o SQL ao lado da
resposta é mais convincente numa tela que num terminal rolando.

**Por que o Power BI não serve, mesmo existindo e já lendo a Gold:** o relatório da Fase 4 importa o
dado (Import mode, ADR 0018) e não tem como fazer uma chamada HTTP a um modelo por pergunta. Mesmo
se tivesse, seria a ferramenta errada: o Power BI responde pergunta **prevista**, com medida DAX
escrita de antemão; o agente existe para a pergunta **não prevista**. São papéis diferentes, e o
Power BI segue como o dashboard de negócio do projeto.

## Decisão

**Um app Streamlit, em `app/agente_streamlit.py`, rodando local pelo `scripts/subir_app.sh`.
Sem publicação e sem login.**

Cinco pontos que fazem parte da decisão, e não são detalhe de implementação:

1. **O app é consumidor, não módulo.** Nenhuma regra mora nele: contexto, instrução, validador,
   execução e laço continuam em `airflow/include/llm/`. É o que o ADR 0024 comprou ao exigir que
   todo I/O entre por parâmetro — o agente não sabe que existe uma tela. Por isso o app ficou em
   `app/` na raiz, e não em `airflow/include/`: nenhuma DAG o importa.
2. **O Streamlit não entra no `airflow/requirements.txt`.** Ele não roda no contêiner. São 36
   pacotes a mais na imagem do Airflow, com zero uso em produção. As versões vivem pinadas no
   `scripts/subir_app.sh` (`streamlit==1.50.0`, conferido em 03/12/2026).
3. **A trava de gasto ganhou uma segunda porta, e não um desvio.** `_comum.cliente_da_api()` se
   recusa a existir sem autorização desde o incidente de 30/11/2026. No terminal a autorização é o
   `"SIM"` digitado; num app web não existe terminal, e o caminho preguiçoso seria
   `confirmar_gasto(pular=True)` — que é desarmar a trava. Em vez disso existe agora
   `_comum.autorizar(origem)`, uma porta só, que **registra quem autorizou**. No app a origem é o
   clique num botão **que mostra o custo antes**. O app ficou mais seguro que o terminal: no
   terminal se autoriza a rodada inteira uma vez, no app cada pergunta.
4. **Teto por sessão:** `config.TETO_SESSAO_DOLARES`. O que ele cobre não é o gasto autorizado, são
   os cliques distraídos, que são autorizações legítimas uma por uma.

   **Emenda de 05/12/2026.** O valor caiu de `0.50` para `0.15`, e a justificativa mudou. Escrito em
   03/12, o item dizia que o teto cobria "a janela esquecida aberta"; o Ronald observou que uma
   janela aberta sem clique não gasta nada, e está certo, porque a chamada paga está dentro do
   `if clicou:`. O teto cobre, na ordem: o **dano** de uma refatoração futura que tire a chamada de
   dentro do `if` (no Streamlit o script roda inteiro a cada interação, e a tela não muda de cara),
   o **total** de muitos cliques baratos demais para alguém sentir, e o caso em que o clique não é
   do dono do crédito (Fase 7). O número velho vinha de $0,02564, que é a média da medição A e não o
   custo de uma pergunta morna: com o $0,00593 medido, $0,50 valia ~84 perguntas. $0,15 vale ~25.
   A decisão de ter teto por sessão não mudou, só o valor e o porquê, então isto é emenda e não ADR
   novo.
5. **Sem botão de baseline e sem seletor dev/prod.** Baseline (contexto desligado) é o comparador
   da fase, instrumento de medição; na tela, convidaria a publicar como número do agente uma rodada
   feita sem o dicionário. Quem mede é `scripts/fase-6/avaliar.py --baseline`.

**O app recusa identidade errada.** Se o papel ativo não for `RideshareAgenteGold`, ele para e
explica. Rodar como `rideshare-admin` funcionaria — e passaria por cima da camada 1 do guardrail,
fazendo uma resposta certa parecer prova de uma camada que estava desligada.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Só o CLI (`perguntar.py`)** | Zero código novo, e ele continua existindo: é o instrumento de medição da fase. Mas interface que exige `uv`, SSO e uma linha de quatro quebras não é interface, é procedimento. O agente é a peça do projeto que mais depende de alguém **ver funcionando** |
| **Power BI** | Import mode não chama modelo por pergunta (ADR 0018). E o papel é outro: DAX responde pergunta prevista, o agente existe para a imprevista |
| **App web de verdade (FastAPI + front-end)** | Duas tecnologias novas e semanas de trabalho para uma caixa de texto e um botão. Nada disso aparece numa vaga de engenharia de dados — e o tempo sairia das perguntas-ouro, que é o que mede o agente |
| **Publicar no Streamlit Community Cloud** | Tentador para o portfólio, e é a pior ideia do conjunto: a chave da API iria para um serviço de terceiro, e um endpoint público com `claude-opus-5-5` atrás é qualquer pessoa com o link gastando o crédito de $10 um clique por vez. O auto-reload está desligado de propósito (26/11/2026), então o modo de falha seria a demonstração morrer sem saldo |
| **Console do Athena** | Já existe e já é a referência de quem sabe SQL. Não tem linguagem natural, que é justamente o que está sendo avaliado |
| **O app chamando a DAG do Airflow por pergunta** | Rejeitado no ADR 0024: dezenas de segundos de latência para uma resposta de quatro, e a perda da identidade separada que carrega a camada 1 |

## Consequências

- **O app não é publicado**, então no portfólio ele entra por **print e vídeo** — o mesmo plano B
  que o risco R3 já previu para o Power BI Service. Quem clonar o repositório roda em um comando.
- **O custo aparece antes do clique**, com os números medidos em 29/11/2026: ~$0,042 na primeira
  pergunta da sessão (ela **escreve** o cache) e ~$0,006 nas seguintes (leem o cache). A barra
  lateral mostra o acumulado contra o teto.
- **A superfície de auditoria da trava de gasto cresceu de uma porta para duas.** É o preço da
  decisão, e por isso as duas estão testadas (`airflow/tests/test_app_guardas.py`), incluindo o
  caso de o teto estourar **sem** deixar a trava aberta.
- **O `@st.cache_resource` é parede estrutural, não otimização.** O Streamlit reexecuta o script
  inteiro a cada interação; sem o cache, o contexto seria remontado a cada pergunta e a garantia de
  prefixo idêntico viraria coincidência. Prefixo diferente custa 20x, com a resposta certa na tela
  e nenhum erro em lugar nenhum. Tem teste por AST para o decorador não desaparecer numa edição.
- **A tela em si não tem teste automático**, e isso está aceito: o que tem teste são as guardas. O
  `astro dev pytest` não copia `app/`, então os testes dele têm `skipif` e são conferidos no Mac
  pelo `scripts/testar.sh`, que cruza as duas pontas por identificador.
- **Telemetria do Streamlit desligada** em `.streamlit/config.toml`, versionado: o app mostra
  pergunta, SQL e nomes de tabela, e nada disso tem motivo para sair da máquina.

## Emenda de 09/12/2026: a tela ganhou o design system, e o custo saiu do rótulo do botão

A interface continua sendo a decidida aqui (Streamlit local, SQL e custo à mostra). O que mudou é
o desenho, e duas mudanças tocam o que este ADR afirma.

### 1. O custo não está mais no botão, porque o botão não existe mais

Este ADR dizia que a autorização de gasto é "o clique num botão que mostra o custo ANTES". A tela
virou conversa: o `st.chat_input` não tem rótulo onde escrever um número. O custo passou a aparecer
em **dois lugares fixos**, e eles respondem perguntas diferentes:

| onde | o que diz |
|---|---|
| chip no topo, sempre visível | quanto a **sessão** já gastou, contra o teto de $0,15 |
| dentro do campo de conversa | quanto a **próxima** pergunta gasta |

O que **não** mudou: a autorização continua passando pela mesma porta (`_comum.autorizar`, com a
origem registrada, agora `"envio no campo de conversa do app Streamlit"`), o teto de sessão
continua sendo pré-requisito e não aviso, e `cliente_da_api()` continua se recusando a existir sem
autorização. A trava é a mesma; mudou onde o número aparece.

Um detalhe que custou uma iteração: o custo chegou a ficar em **três** lugares (chip, uma linha
sob os chips e o campo). Três cópias do mesmo número não reforçam nada: fazem o leitor parar de ler
as três. A linha do meio ficou só com o que não está em lugar nenhum, que é o aviso de que **cada
pergunta é independente** (o histórico é desenho, e não vai para o modelo).

### 2. O tema vem do design system do autor, e o app é um artefato claro

A aparência passou a ser a camada de dados do **Bancada**
(`ronaldmartinsx/bancada-design-system`), portada do `dashboard-financeiro-frotas`, que já a aplica
em Streamlit na mesma versão (1.50.0). A tese do sistema é "a bancada é escura, os artefatos são
claros", então um app de dados **claro** não é exceção à regra: é ela sendo cumprida.

Divisão de trabalho, porque o Streamlit tem duas portas de aparência e nenhuma sozinha resolve:
`.streamlit/config.toml` pinta o que o Streamlit já desenha, e `app/tema.py` injeta o `<style>` com
o que ele não alcança, a começar pelas três fontes (o TOML aceita o nome da fonte e não aceita URL).
Regra de manutenção, com teste: **nenhum hex nasce no `config.toml`**.

A barra lateral saiu. Papel do IAM, banco, workgroup e tamanho do prefixo não são informação de
quem veio perguntar quantas corridas saíram do JFK, mas são a prova do que a fase construiu, então
foram para um painel recolhido ("Como funciona por dentro"), reescritos como as três barreiras. A
conferência de identidade, que **recusa** rodar como admin, continua exatamente igual: ela só parou
de aparecer na tela.

### 3. O defeito que essa mudança trouxe, e que vale mais que ela

A folha de estilo foi escrita com um guard em `st.session_state` para "não injetar duas vezes".
Resultado: ela era emitida na primeira execução e **nunca mais**. O Streamlit reconstrói a página
do zero a cada interação; o `session_state` sobrevive. Da segunda execução em diante a página
voltava sem CSS, e o primeiro lugar em que isso apareceu foi o rodapé virando uma linha de links
colados.

É o mesmo mecanismo que esta fase já achou três vezes (o `if resposta`, o teto justificado com a
medição velha, o gasto sem autorização): **estado que atravessa o ciclo decidindo sobre coisa que
precisa ser refeita a cada ciclo, sem nada falhar.** Virou teste de regressão por AST: `estilos()`
não pode consultar o `session_state`.

### O que a emenda não muda

O app continua **não publicado** (o risco de credencial de vida longa é o mesmo, e é Fase 7), o
`@st.cache_resource` continua sendo parede estrutural, e a tela em si continua sem teste de
renderização: o que tem teste são as guardas, agora em dois arquivos
(`test_app_guardas.py` e `test_app_tema.py`, 9 guardas novas).

---

## Emenda de 13/12/2026: a primeira tela é a ação, e a versão pública mostra uma resposta por vez

A lista de ajustes foi dele, com critérios de aceite escritos; o Claude achou as colisões com o que
já estava decidido, propôs cada saída e implementou. O registro completo, com o antes e o depois de
cada bloco, está na **Seção 17** de `docs/validacao/fase-6.md`.

### 1. O contexto saiu da frente da ação

Três painéis recolhidos e três chips vinham antes das perguntas, e o resultado era uma primeira tela
feita de coisas para abrir. Agora o contexto do dado cabe em **duas linhas** no topo (uma de
metadados, uma de confiança), e os três painéis viraram abas sob "Sobre o projeto", **depois** da
resposta. O texto deles é o mesmo, palavra por palavra: só o lugar mudou.

O que **não** saiu do topo no modo vivo: o chip do gasto da sessão e a frase da independência entre
perguntas. O primeiro porque a emenda de 09/12 decidiu que o custo mora no chip e no campo; a
segunda porque lá o histórico existe. No modo demonstração a frase não faz falta, porque cada clique
substitui a resposta anterior e não há conversa para sugerir continuidade.

### 2. Uma resposta por vez, e nenhum elemento desativado

Na versão pública, clicar num cartão **substitui** a resposta anterior. Empilhar respostas gravadas
fazia a página crescer para baixo e, clicando duas vezes no mesmo cartão, mostrava a mesma resposta
duas vezes, como se o agente tivesse sido perguntado de novo. Ele não foi: nada é consultado ali.

O `st.chat_input(disabled=True)` saiu. Campo desativado promete uma ação que a página não tem, com o
motivo escrito dentro do próprio campo, que é onde ninguém lê. No lugar ficou uma linha dizendo onde
a pergunta livre existe de verdade. Tem guarda: nenhum `disabled=True` fixo na árvore do app.

### 3. O que a tela afirma continua sendo auditável

Duas travas novas, as duas sobre evidência e não sobre aparência:

- a **etiqueta** de cada cartão (`CONTAGEM`, `RANKING`, `CONCEITO`, `RECUSA`) é derivada da resposta
  gravada (`situacao` e número de linhas), nunca do texto da pergunta. Rótulo escrito à mão sobre
  dado que muda não falha: passa a mentir;
- o **SQL** aparece quebrado em linhas pelo `sqlglot` com `pretty=True`, que só mexe em espaço em
  branco, e volta ao texto cru se o parse falhar. A tela diz "SQL executado no Athena", e tem de ser
  esse.

### O que esta emenda corrige do que a anterior afirmava

Dois fatos da emenda de 09/12 envelheceram, e ficam corrigidos aqui:

1. "O app continua **não publicado**" deixou de valer em 10/12/2026 ([ADR 0026](0026-app-publico-em-modo-demonstracao.md)): ele está no ar em modo
   demonstração, em https://agente-rideshare.streamlit.app.
2. "A tela em si continua **sem teste de renderização**" também deixou de valer: o `AppTest` do
   Streamlit roda o script inteiro sem navegador e devolve a árvore de elementos, e é com ele que a
   revisão de 13/12 foi conferida (Seção 17.3 do relatório). O que ele **não** mede é geometria:
   "cabe sem rolar em 1280×800" continua sendo conferência de pessoa.
