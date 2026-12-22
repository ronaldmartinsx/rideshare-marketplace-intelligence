# ADR 0026: O app vai ao ar em modo demonstração, com respostas gravadas

- **Status:** Decidido em 09/12/2026, **no ar desde 10/12/2026**: https://agente-rideshare.streamlit.app
  (quatro respostas gravadas em 09/12/2026, nenhuma credencial no servidor)
- **Emenda de 14/12/2026:** o app é publicado da **`main`**, e não mais da `fase-6-llm`. O merge do
  PR #7 apagou a branch no remoto, o Streamlit Cloud ficou sem o código que servia e o app caiu. Ele
  foi recriado apontando para a `main`, que tem conteúdo idêntico (o merge `364ca80` tem como pai a
  ponta `1c9dd39` da branch apagada), com o mesmo endereço e a mesma gravação de 09/12/2026.
  Conferido no ar em 14/12/2026: HTTP 200 para visitante anônimo e faixa de modo demonstração na
  tela. O único segredo do painel é `RIDESHARE_APP_MODO = "demo"`, em TOML, lido pelo `st.secrets`
- **Data:** 09/12/2026
- **Fase:** 6 (a pendência 7 dizia "Fase 7, com ADR próprio"; foi antecipada a pedido dele, para a
  Fase 7 começar sem ela)
- **Relacionado:** [ADR 0010](0010-interface-do-agente.md) (a interface e a trava de gasto),
  [ADR 0024](0024-agente-sem-dependencia-do-airflow.md) (todo I/O entra por parâmetro), spec 9.3
- **Não decide:** nada sobre o app que roda no Mac. Ele continua exatamente como está, com
  credencial, pergunta livre e teto de sessão

## Contexto

O ADR 0010 decidiu que o app **não é publicado**, e a razão está escrita lá e na pendência 7 da
fase: *o problema não é o custo do modelo, é que um servidor público precisaria de credencial AWS
de vida longa*. Some-se a chave da API num serviço de terceiro e um endereço público com
`claude-opus-5-5` atrás, que é qualquer pessoa com o link gastando o crédito de $10 um clique por
vez.

O enquadramento de portfólio que sobrou foi "print e vídeo". Funciona, e é pouco: quem vê um print
não vê o SQL mudar, não vê a recusa acontecer, e não tem como clicar.

A proposta do Ronald desfaz o nó por outro lado: **publicar o app sem que ele chame nada.** Quatro
perguntas fixas, com as respostas já gravadas.

| o que impedia publicar | continua valendo neste modo? |
|---|---|
| credencial AWS de vida longa no servidor | **não**: nenhuma chamada à AWS |
| chave da API em serviço de terceiro | **não**: nenhuma chamada ao modelo |
| visitante queimando o crédito | **não**: o gasto por clique é zero |

## Decisão

**O app ganha um segundo modo, `demo`, que serve quatro respostas gravadas de uma execução real e
não tem caminho até a nuvem.** Cinco regras, e as cinco têm teste:

1. **Nada é escrito à mão.** O arquivo `app/demo/respostas.json` é produzido por
   `scripts/fase-6/perguntar.py --gravar`, com o que o agente respondeu de verdade: o texto, o SQL
   normalizado que foi executado, as linhas que voltaram, os bytes varridos, o custo em dólar e as
   tentativas. Resposta redigida por alguém com a cara de resposta do agente seria **registro
   fabricado**, e nenhum rótulo conserta isso.
2. **A tela diz que são gravadas, e de quando**, numa faixa fixa no topo, antes de qualquer
   resposta. Não é aviso recolhido: a pessoa precisa saber antes de clicar.
3. **O modo vem de variável de ambiente explícita** (`RIDESHARE_APP_MODO=demo`), com padrão
   `vivo`. Deduzir da falta de credencial seria garantir que, um dia, a sessão SSO expira na
   máquina do dono e o app passa a servir resposta gravada como se fosse nova.
4. **O `requirements.txt` do deploy não tem boto3 nem anthropic.** A trava não é uma regra pedindo
   para não chamar: é não existir biblioteca para chamar. O `_comum`, que é a porta da AWS e da
   API, deixou de ser importado no topo do app e passou a ser importado dentro das funções do modo
   vivo.
5. **A tela é a mesma.** As respostas gravadas são desenhadas pelo mesmo `_mostrar()` do app vivo,
   com o mesmo painel "Como esta resposta foi produzida". Não existe versão pública enfeitada: o
   que a pessoa vê é o que o agente devolveu.

As quatro perguntas foram escolhidas para cobrir comportamentos diferentes, e a quarta é a que mais
importa: **uma recusa**. Um agente de dados que diz "o dado não responde isso" é a tese da fase, e é
o que um print nunca mostra bem.

| # | pergunta | o que ela mostra |
|---|---|---|
| 1 | corridas saindo do JFK num mês | o caminho feliz, com SQL à mostra |
| 2 | as 5 zonas com mais corridas | ranking, com `ORDER BY` e `LIMIT` como resposta |
| 3 | o que significa take rate | responde pelo dicionário, sem tocar no dado |
| 4 | corridas canceladas | **recusa**: o dado não tem isso |

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Publicar funcionando, com a chave do Ronald** | É o que o ADR 0010 já rejeitou, e continua rejeitado: a chave num serviço de terceiro e o crédito de $10 exposto a quem tiver o link. Um teto por sessão não protege: a sessão é por aba, e qualquer um abre outra |
| **Publicar funcionando, com teto de gasto diário no servidor** | Resolveria o crédito e não resolve a credencial AWS de vida longa, que é o problema maior. E o modo de falha é o pior possível para portfólio: o visitante chega no dia em que o teto estourou e vê um app quebrado |
| **Usuário IAM só de leitura, criado para o público** | Credencial de vida longa num servidor público continua sendo credencial de vida longa num servidor público. Some-se que cada clique vira varredura no Athena, paga, de quem a pessoa quiser |
| **Só print e vídeo (o plano do ADR 0010)** | Continua valendo como complemento, e é menos: não dá para clicar, e a recusa, que é a parte mais interessante, parece encenada num vídeo |
| **Reescrever como página estática, sem Streamlit** | O resultado seria parecido e o custo seria outra tecnologia e outra tela para manter. A tela já existe e já é testada |

## Consequências

- **A gravação envelhece, e isso fica escrito na própria tela**, com a data. Quando a instrução ou
  o dicionário mudarem (por exemplo ao aplicar o [ADR 0025](0025-dicionario-de-dados-incompleto.md)),
  o honesto é gravar de novo: são ~$0,06.
- **O JSON é público**, porque o repositório é. Ele tem resultado agregado da TLC, que já é dado
  público, e não tem identificador de execução do Athena (retirado de propósito).
- **O Streamlit Community Cloud hiberna** o app depois de um tempo parado: o primeiro visitante
  espera uns 30 segundos. É o preço da hospedagem gratuita, e é aceitável para link em currículo.
- **Publicar da `main` troca um risco por outro, e o novo é o menor.** Branch de fase é feita para
  ser mergeada e apagada, então pendurar o app numa delas é esperar que ele caia de novo no próximo
  PR. O preço é que todo merge na `main` que toque `app/` muda o app no ar, e módulo alterado exige
  Reboot no painel. O `requirements.txt` do deploy continua sendo o da raiz, com a ausência de boto3
  e de anthropic como trava.
- **O app do Mac não muda.** Mesmo arquivo, mesmo comando, mesma pergunta livre, mesmo teto de
  sessão de $0,15.
- **Nove guardas novas** em `airflow/tests/test_app_demo.py`, e a mais importante é uma ausência:
  boto3 e anthropic fora do `requirements.txt` do deploy. Ausência não grita, por isso é testada.
