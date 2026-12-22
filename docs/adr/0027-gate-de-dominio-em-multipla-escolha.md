# ADR 0027: O gate de domínio passa a ser de múltipla escolha

- **Status:** **Decidido por ele em 13/12/2026**, aplicado na Fase 6 e de novo na Fase 7 (ver a nota de 21/12/2026 no fim)
- **Data:** 13/12/2026
- **Fase:** 6 (e todas as seguintes)
- **Relacionado:** spec, Apêndice C (template do gate) e Seção 1, item 5; `CLAUDE.md`
- **Não decide:** o que o gate cobra (continua sendo cada tecnologia da fase), nem que a fase só
  fecha com o gate aprovado. Isso não mudou

## Contexto

O gate existe por causa do objetivo 2 do projeto: "código que ele não consegue explicar não conta
como entregue". Nas Fases 0 a 5 ele foi feito de explicação falada mais cinco perguntas abertas e uma
pergunta de entrevista. Levava de 40 a 60 minutos e era respondido por escrito ou de viva voz.

Em 13/12/2026 ele pediu a mudança, com o motivo dito na mesma frase: **o projeto precisa fechar, e um
gate de uma hora atrasa o fechamento de cada fase.** O pedido foi explícito: todas as questões de
múltipla escolha, para ser respondido no mesmo dia, nesta fase e nas seguintes.

## Decisão

**O gate passa a ser de múltipla escolha, com uma alternativa certa por questão.** Na Fase 6 são 20
questões, cobrindo as mesmas 12 tecnologias e os mesmos 5 casos aplicados que a versão aberta cobria.

Três regras de construção, que são o que mantém o gate valendo alguma coisa:

1. **As alternativas erradas são os erros reais da fase.** Não distrator de enfeite: o teto de sessão
   justificado com número velho, o `if resposta` que respondia outra pergunta, a conferência que
   liberava o `27` de `27.44`, o `pp` lido como `%`, o guard no `session_state` que apagou o CSS. Quem
   não entendeu o assunto não elimina por eliminação.
2. **A letra certa é distribuída.** A primeira versão das 20 tinha a resposta na B em 12 delas, e isso
   é uma prova que se passa chutando B. Conferido e reordenado antes de entregar.
3. **O gabarito não entra no repositório** antes da resposta, pelo mesmo motivo das perguntas-ouro
   lacradas: prova com gabarito à mão não mede nada.

## O que se perde, escrito aqui porque é o custo da decisão

Múltipla escolha mede **reconhecimento**; explicação com as próprias palavras mede **domínio**. São
coisas diferentes, e a diferença aparece na hora da entrevista de emprego, que é onde ele vai precisar
falar sem alternativas na tela. Um gate de múltipla escolha aprovado **não** prova que ele consegue
explicar a defesa em camadas para outra pessoa; prova que ele reconhece a explicação certa entre
quatro.

A pergunta estilo entrevista, que era o treino de fala, sai do gate. Ela fica valendo como exercício
fora dele, sem travar o fechamento da fase.

A mitigação adotada é a regra 1 acima, e ela é parcial, de propósito: reduz o chute, não substitui a
explicação.

## Alternativas consideradas

- **Manter o formato aberto.** Rejeitada por ele: o custo de tempo é real e o projeto precisa fechar.
- **Metade aberta, metade múltipla escolha.** Não foi pedida, e dividiria o pior dos dois: ainda
  exigiria sessão falada para fechar a fase.
- **Múltipla escolha com justificativa escrita em duas questões.** Seria o meio-termo mais honesto, e
  foi descartado pelo mesmo motivo do anterior: o pedido foi "todas", por tempo.

## Consequências

- O Apêndice C da spec e o `CLAUDE.md` passam a descrever o formato novo, para as próximas fases já
  nascerem assim.
- O gate de uma fase vira um arquivo `docs/guias/gate-fase-N.md` mais uma página clicável publicada
  como artifact, as duas **geradas da mesma fonte** para as cópias não divergirem.
- A avaliação do Claude deixa de ser "correto / impreciso / faltou" sobre uma fala e passa a ser a
  correção das 20, com o comentário do que a alternativa errada escolhida revela.
- Fica registrado que, a partir daqui, o gate aprovado significa "reconhece a resposta certa", e não
  "explica com as próprias palavras".

## Nota de 21/12/2026: o segundo uso, e dois defeitos do molde

O gate da Fase 7 (19 de 20) foi o segundo gerado por esta máquina, e o segundo uso mostrou dois defeitos
que o primeiro não tinha como mostrar. **Evidência nova que não muda a decisão**, então fica aqui em vez
de virar ADR:

1. **A chave do `localStorage` estava escrita à mão** como `gate-fase-6-respostas`, embora o molde já
   tivesse o `__FASE__` para isso. Como os dois gates têm 20 questões, a página da Fase 7 teria carregado
   as respostas da Fase 6 com tudo marcado, no mesmo navegador, e ele responderia por cima de uma prova
   antiga sem perceber.
2. **A etiqueta `claude:search` descrevia os assuntos da Fase 6** (agente NL2SQL, cache de prompt,
   guardrail de SQL) em qualquer fase gerada. Virou texto geral, com o motivo escrito ao lado.

Os dois foram corrigidos em `scripts/gate/molde.html`. A lição vale para qualquer molde: **ele só prova
que é molde na segunda vez que é usado**, porque é aí que o que ficou preso ao primeiro caso aparece.
