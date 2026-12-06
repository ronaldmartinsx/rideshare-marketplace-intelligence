# ADR 0010: A interface do agente é um app Streamlit, rodando local

- **Status:** Decidido em 15/10/2026 (Fase 1, antecipado); escrito e aplicado na Fase 6, 03/12/2026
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
