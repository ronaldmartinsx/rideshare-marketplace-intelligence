# Gate de domínio — Fase 7: resultado

- **Quando:** 21/12/2026
- **Formato:** 20 questões de múltipla escolha ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)),
  respondidas na página clicável. As perguntas estão em [gate-fase-7.md](gate-fase-7.md).
- **Nota: 19 de 20.** **Passou**, e a fase pode fechar.

## As respostas, lado a lado

| # | ele | gabarito | | # | ele | gabarito |
|---|---|---|---|---|---|---|
| 1 | C | C ✔ | | 11 | A | A ✔ |
| 2 | A | A ✔ | | 12 | C | C ✔ |
| 3 | D | D ✔ | | 13 | B | B ✔ |
| 4 | B | B ✔ | | 14 | D | D ✔ |
| 5 | A | A ✔ | | 15 | A | A ✔ |
| 6 | C | C ✔ | | 16 | C | C ✔ |
| 7 | D | D ✔ | | 17 | D | D ✔ |
| 8 | B | B ✔ | | 18 | A | A ✔ |
| 9 | D | D ✔ | | 19 | B | B ✔ |
| 10 | B | B ✔ | | 20 | A | **C** ❌ |

As seis partes do gate: CI e o que o verde não prova (1 a 4), os cinco jobs (5 a 8), slim CI e estado
versionado (9 a 12), lint (13 a 15), a medição de outubro (16 a 18), gatilhos e concorrência (19 e 20).
**Os dois blocos mais caros da fase saíram inteiros:** as quatro do slim CI, inclusive a premissa que o
ADR 0028 errou, e as três da medição de outubro, com as duas armadilhas da tabela.

## O erro, e o que ele revela

**Questão 20 (o bloco `concurrency`).** Ele marcou "dois pull requests nunca rodam ao mesmo tempo, o que
evita dois jobs disputando o mesmo runner". A certa é "push em cima de push na mesma branch cancela a
execução anterior".

O que o erro revela é a leitura da palavra `concurrency` como **trava global do repositório**, em vez de
agrupamento. A chave está na linha que ele não usou na hora de decidir:

```yaml
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
```

`github.ref` é a branch. O grupo não é um só: **cada branch tem o seu**. Dois pull requests diferentes
caem em grupos diferentes e rodam ao mesmo tempo. Quem disputa com quem, aqui, é você com você mesmo.

Separando as duas linhas, que é o que faltava:

| linha | o que ela decide | aqui |
|---|---|---|
| `group` | quem disputa com quem | só execuções da MESMA branch |
| `cancel-in-progress` | o que acontece com o perdedor | morre, em vez de terminar |

O comportamento que ele descreveu existe de verdade, e sai de um `group` com texto FIXO, igual para todas
as branches. Isso seria trava global, com pull request esperando pull request. Não é o que está escrito, e
não seria desejável: pull request que espera é revisão que atrasa.

Analogia usada na correção: pedido em cozinha. Você pede um prato e, dois minutos depois, troca o pedido.
`cancel-in-progress` é a cozinha cancelar o primeiro em vez de fazer os dois e jogar um fora. O resultado
da execução antiga responde sobre um código que já não existe, e runner ocupado com resposta que ninguém
vai ler é fila para todo mundo.

## Dois defeitos do molde, achados ao gerar este gate

Não são erros dele, e ficam registrados aqui porque os dois só aparecem na SEGUNDA fase a usar o molde:

1. **A chave do `localStorage` estava escrita à mão como `gate-fase-6-respostas`**, embora o molde já
   tivesse o `__FASE__`. Como os dois gates têm 20 questões, a página da Fase 7 teria carregado, no mesmo
   navegador, as respostas da Fase 6 com tudo já marcado. Corrigido para `gate-fase-__FASE__-respostas`.
2. **A etiqueta `claude:search` descrevia os assuntos da Fase 6** (agente NL2SQL, cache de prompt,
   guardrail de SQL) em qualquer fase gerada. Virou texto geral, com o motivo ao lado: assunto de fase
   específica num molde que é um só vira mentira na fase seguinte.
