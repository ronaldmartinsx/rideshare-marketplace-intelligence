# Gate de domínio — Fase 6 (preparado, não respondido)

- **Para quê:** o Apêndice C da spec. A fase não fecha sem este gate, e ele só vale respondido por
  você, de viva voz, sem olhar o repositório.
- **Estado:** as perguntas estão escritas (08/12/2026). **O gabarito não está aqui de propósito**: ele
  entra depois que você responder, como o Apêndice C manda, junto com a avaliação.
- **Como rodar:** abra o Claude Code e diga "vamos rodar o gate da Fase 6". Ele pergunta um item por
  vez, você responde falando, e no fim este arquivo recebe a avaliação e o resultado.
- **Tempo:** as fases anteriores levaram de 40 a 60 minutos.

---

## 1. Explicação com as próprias palavras

Para cada item: o que é, para que serve, e por que foi usado **aqui** em vez de outra coisa.

| # | item | de onde veio |
|---|---|---|
| 1 | Chamada de LLM por API: mensagens, tokens de entrada e de saída, e por que a saída é a ponta caríssima | spec 12, Fase 6 |
| 2 | Cache de prompt: o que ele cobra, o que ele exige do texto, e por que a instrução ficou mais longa de propósito | aula do passo 4 |
| 3 | Contexto estruturado: o que o `_gold.yml` acrescenta ao que a Glue já entrega | spec 2.5 |
| 4 | NL2SQL e por que ele erra: o que é um SQL válido-mas-errado e por que nenhuma camada do guardrail pega | spec 12 |
| 5 | Defesa em camadas: as três camadas, o que cada uma barra, e o que nenhuma delas barra | validação, Seção 1 |
| 6 | Validador de SQL com parser: por que árvore e não expressão regular | aula do `sqlglot` |
| 7 | Conjunto de avaliação (perguntas-ouro): por que ele existe se há 254 testes automáticos, e por que metade fica lacrada | perguntas-ouro, Seção 1 |
| 8 | Os três desfechos de uma pergunta-ouro, e por que o terceiro precisou existir | validação, Seções 9.6 e 10 |
| 9 | Alucinação numérica e a regra "o LLM nunca calcula": onde o número é calculado no resumo mensal, e como se prova que o texto não inventou nenhum | spec 9.3 "b" |
| 10 | Fronteira formatar × calcular: onde exatamente ela passa | glossário |
| 11 | A trava que é pré-requisito, não passo: três exemplos no código da fase | aprendizados, Seção 3 |
| 12 | Streamlit: por que o script roda inteiro a cada interação, e o que isso obriga a fazer com a chamada paga | aula do app |

---

## 2. Avaliação (Claude Code)

> A preencher no gate: correto / impreciso (com a correção) / faltou.

---

## 3. Autoavaliação: cinco perguntas

**1 (conceitual).** O cache de prompt exige que a instrução e o dicionário fiquem no `system`, antes
do breakpoint, e que a pergunta vá na mensagem do usuário. Por quê? E o que acontece com o custo se
alguém puser a data de hoje na primeira linha da instrução?

**2 (conceitual).** Qual é a diferença entre `NAO_RESPONDIVEL` e `SEM_DADO_NO_RECORTE`? Dê um exemplo
de pergunta para cada um, e diga por que a resposta certa do agente é diferente nos dois casos.

**3 (aplicada).** O que acontece se uma refatoração futura tirar a chamada paga de dentro do
`if clicou:` do app Streamlit? Quanto isso pode custar antes de alguém notar, e qual trava limita o
dano?

**4 (aplicada).** O SQL do resumo mensal devolve todo número como texto (`cast(... as varchar)`).
O que acontece se alguém tirar esse `cast` e deixar o número sair como número? Diga onde o problema
aparece e, principalmente, onde ele **não** aparece.

**5 (diagnóstico).** Um resumo mensal foi publicado dizendo "o take rate subiu 0,57% contra agosto".
O CSV de entrada tem, na linha do `take_rate_pct`, `variacao_mes_anterior = 0.57` e
`unidade_da_variacao = pp`. A conferência automática de números **aprovou** o texto. O resumo está
certo? Se não estiver, por que a conferência não pegou, e o que de fato deveria ter pegado?

---

## 4. Pergunta estilo entrevista

> "Vocês têm um agente que responde perguntas em português sobre o data lake. Como você garante que
> o número que ele devolve é confiável, e como você sabe que ele é confiável?"

Treine em até um minuto de fala. Duas coisas diferentes estão sendo perguntadas, e a resposta
precisa separá-las: o que **impede** o erro e o que **mede** o acerto.

---

## 5. Resultado

- [ ] Passou: a fase pode fechar.
- [ ] Revisar: listar os tópicos e repetir a aula com outra analogia.
