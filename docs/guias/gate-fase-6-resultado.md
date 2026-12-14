# Gate de domínio — Fase 6: resultado

- **Quando:** 13/12/2026
- **Formato:** 20 questões de múltipla escolha ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)),
  respondidas na página clicável. As perguntas estão em [gate-fase-6.md](gate-fase-6.md).
- **Nota: 18 de 20.** **Passou**, e a fase pode fechar.

## As respostas, lado a lado

| # | ele | gabarito | | # | ele | gabarito |
|---|---|---|---|---|---|---|
| 1 | C | **D** ❌ | | 11 | A | A ✔ |
| 2 | A | A ✔ | | 12 | C | C ✔ |
| 3 | C | C ✔ | | 13 | D | D ✔ |
| 4 | B | B ✔ | | 14 | B | B ✔ |
| 5 | D | D ✔ | | 15 | A | A ✔ |
| 6 | B | B ✔ | | 16 | C | C ✔ |
| 7 | A | A ✔ | | 17 | D | D ✔ |
| 8 | C | C ✔ | | 18 | B | B ✔ |
| 9 | B | B ✔ | | 19 | C | C ✔ |
| 10 | D | D ✔ | | 20 | C | **A** ❌ |

As cinco de diagnóstico (6, 13, 16, 17, 18), que eram as mais difíceis, saíram todas certas.

## Os dois erros, e o que cada um revela

**Questão 1 (qual ponta domina a conta).** Ele marcou "a entrada, porque ela é reenviada inteira a
cada pergunta". A certa é a saída.

O que torna esse erro interessante é que as respostas dele na 3 e na 4 o derrubam: ele acertou que o
cache exige prefixo idêntico no começo e que mexer no prefixo multiplica o custo. A entrada **é**
reenviada inteira, e é exatamente por isso que o cache existe: com prefixo idêntico ela custa um
vigésimo. A saída não tem cache nenhum, é cobrada mais caro por token, e dentro dela vai a
deliberação do modelo. A medição do mesmo dia mostrou de novo: 1.352 tokens de saída para escrever
130 palavras de resumo (Seção 18.6 do relatório).

Analogia usada na correção: a entrada é o motorista reler a rota que já conhece (barato, e
reaproveitável); a saída é ele dirigir (é o que gasta combustível, toda vez).

**Questão 20 (reexecução contra estado no Streamlit).** Ele marcou "a folha de estilo pode ser emitida
uma vez só, guardando um 'já apliquei' no `session_state`". Essa é, palavra por palavra, a frase do
defeito de 09/12/2026 (Seção 13.2 do relatório).

As duas peças parecem a mesma coisa e não são: o Streamlit **reconstrói a página do zero** a cada
interação, e o `session_state` **sobrevive** a essa reconstrução. O guard acerta na primeira execução
e, da segunda em diante, diz "já apliquei" e não emite nada: página sem CSS, sem erro nenhum. A ponte
que funcionou: o relatório do Power BI é redesenhado a cada clique no filtro, o modelo continua
carregado. Guardar no modelo a decisão de "já desenhei" garante que na segunda vez não se desenha nada.

**Os dois erros são do mesmo tipo**, e vale dizer isso: nenhum é de código: são de modelo mental sobre
**o que sobrevive e o que é refeito**. Na 1, o que sobrevive é o prefixo cacheado. Na 20, o que
sobrevive é o `session_state`. É o tema da fase inteira visto de outro ângulo.

## Ressalva sobre a nota, registrada de propósito

**A nota de corte não existia quando ele respondeu.** O Apêndice C não definia nenhuma, e o
`18/20 = passou` foi decidido com o resultado na mão. Critério escolhido depois de ver a nota não é
critério: é moldura, e é o mesmo defeito que a Seção 9.5 do relatório documenta sobre gabarito
corrigido depois do resultado.

O que salva este caso é que a decisão não dependia de onde a linha seria traçada: 18/20 passa em
qualquer corte que nós teríamos escolhido, e os dois erros estão explicados acima em vez de
arredondados. Para as próximas fases o corte entrou no Apêndice C **antes**: 80%, 16 de 20.

## Resultado

- [x] **Passou: a fase pode fechar.**
- [ ] Revisar: listar os tópicos e repetir a aula com outra analogia.

Nada de código a revisar. O único assunto a repassar era a reexecução do Streamlit contra o
`session_state`, e ele foi repassado na correção, acima.
