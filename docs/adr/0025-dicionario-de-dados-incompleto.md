# ADR 0025: Coluna que a tabela tem e o dicionário não documenta

- **Status:** **Aceito e aplicado em 10/12/2026.** As duas `description` estão no `_gold.yml`.
  Confirmado: a rodada das 24 abertas rodou em 10/12/2026 ($0,35368) e fechou em **24/24** com a
  conferência das 5 pendentes em 13/12/2026, sem nenhuma regressão (relatório de validação, Seção 16)
- **Data:** 08/12/2026
- **Fase:** 6
- **Relacionado:** spec 2.5 (o `_gold.yml` é a fonte única das métricas), ADR 0010, ADR 0024,
  `docs/validacao/fase-6.md` Seções 9.2, 9.4 e 9.5
- **Não decide:** o que fazer com as 56 colunas que a Glue entrega e ninguém descreve. Este ADR trata
  das colunas com **armadilha**, não da documentação completa do schema

## Contexto

O `contexto.py` junta **duas** fontes de propósito: a **Glue** entrega nome e tipo de **todas** as
colunas de cada tabela, e o **`_gold.yml`** entrega grão, descrição, fórmula, `cuidado` e chave de
junção. O agente lê os dois.

Em 06/12/2026 a rodada lacrada mostrou a consequência disso, e ela não é sobre o modelo: duas
perguntas (N05 e N06) foram escritas afirmando que o dado não respondia, e o dado respondia. Quem
escreveu a prova leu só o `_gold.yml`; o agente leu os dois mapas, e o mapa dele estava certo.

A frase que sobra da investigação é esta:

> **Coluna fora do dicionário é coluna sem `cuidado`.**

Dois casos conferidos no código versionado, os dois reais:

| coluna | onde | a armadilha | onde o aviso está hoje |
|---|---|---|---|
| `gorjetas_total` (`fct_demanda_zona_hora`) | soma `tips` de **todas** as corridas válidas | `tarifa_base_total` e `repasse_motorista_total` somam só as corridas com `is_valid_economic_metrics`. Dividir uma pela outra para achar "taxa de gorjeta" quebra a regra que a fase repete em todo lugar: numerador e denominador das MESMAS corridas | em lugar nenhum |
| `temperatura_c`, `precipitacao_mm`, `chuva_mm`, `neve_cm`, `vento_kmh` (`dim_tempo_hora`) | `left join` com a Silver do clima | **nulo** onde a Silver do clima ainda não tem o mês. Uma média que atravesse esse limite mistura mês com clima e mês sem, calada | num comentário do `dim_tempo_hora.sql` ("nulo onde a Silver do clima ainda não tem o mês"), que o agente não lê |

O agente não erra por ler essas colunas: ele acerta, e a N05 provou isso. O risco é a pergunta
seguinte, a que ninguém escreveu ainda: "qual a taxa de gorjeta por zona?" tem um SQL impecável, que
passa nas seis regras do validador, e devolve um número errado por um motivo que o dicionário não
conta. É a falha que nenhuma camada do guardrail pega, porque não é falha de forma.

## Decisão

**Toda coluna que a Glue entrega ao agente e que tem armadilha ganha `description` no `_gold.yml`,
com o aviso dentro.** O critério de "armadilha" é um só, e é objetivo:

> a coluna tem população, unidade ou cobertura **diferente** da coluna vizinha com que ela seria
> naturalmente combinada.

O que este ADR **não** manda fazer: documentar as 86 colunas. Dicionário completo de schema é
trabalho da Glue, que já faz isso de graça e sem token. O que o `_gold.yml` acrescenta é o que a
Glue não sabe: o que a coluna significa e com o que ela **não** pode ser dividida.

O texto a aplicar, pronto, nos dois casos (duas `description`, nenhuma métrica nova):

```yaml
# em fct_demanda_zona_hora, columns:
      - name: gorjetas_total
        description: >
          Soma das gorjetas (tips) de TODAS as corridas válidas. CUIDADO: população diferente das
          métricas econômicas, que somam só as corridas com tarifa válida. Não divida gorjetas_total
          por tarifa_base_total: numerador e denominador seriam conjuntos diferentes de corridas.
          Para gorjeta por corrida, use qtd_corridas como denominador.

# em dim_tempo_hora, columns:
      - name: temperatura_c
        description: >
          Clima da hora local, vindo da Silver do clima por left join. CUIDADO: NULO nos meses que a
          Silver do clima ainda não tem. Uma média sobre um período que atravesse esse limite mistura
          horas com clima e horas sem, sem erro nenhum. O mesmo vale para precipitacao_mm, chuva_mm,
          neve_cm e vento_kmh.
```

O quinto caso (as outras quatro colunas de clima) fica na `description` da `temperatura_c` em vez de
repetida quatro vezes, por um motivo medido: cada caractere do dicionário é pago em **toda** pergunta.

## O que custa, em número

Esta é a parte que torna a decisão real, e não uma preferência por documentação:

| item | valor |
|---|---|
| prefixo cacheado hoje | 16.977 caracteres (medido em 06/12/2026) |
| o que as duas `description` acrescentam | **medido em 10/12/2026: +627 caracteres, ~157 tokens** (a estimativa era ~620 e ~155) |
| custo por pergunta MORNA, depois da mudança | **+$0,000031** (157 tokens a $0,20/milhão de leitura de cache) |
| custo da primeira pergunta depois da mudança | **+$0,000784** (escrita de cache, $5,00/milhão) |
| custo de uma vez, no dia da mudança | **uma chamada fria**, ~$0,042: o prefixo muda, o cache antigo é jogado fora |

Em resumo: documentar as duas armadilhas custa **uma chamada fria** e três centésimos de milésimo de
dólar por pergunta. Não documentar custa um número errado com cara de certo, e ninguém saberia.
Com esses números na mesa, não há troca: há um custo pequeno e conhecido contra um risco grande e
silencioso.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Esconder do agente as colunas que o `_gold.yml` não documenta** | A mais tentadora, e a errada. O contexto passaria a entregar só as 30 colunas descritas, e o agente deixaria de responder perguntas que o dado RESPONDE: foi exatamente o que a N05 provou (gorjeta existe, e ele acertou). Guardrail que apaga dado real transforma um problema de documentação num problema de produto |
| **Documentar as 86 colunas** | Dobraria o prefixo, que é pago em toda pergunta, para acrescentar quase nada: a maioria das colunas é somável e óbvia (`milhas_total`, `qtd_corridas`). E dicionário longo dilui o aviso: o `cuidado` deixa de ser a parte mais importante e passa a ser mais uma linha |
| **Pôr o aviso na instrução, em vez do dicionário** | A instrução é regra de comportamento; o dicionário é o que o dado é. Aviso sobre coluna na instrução envelhece sem ninguém notar, porque não fica ao lado da coluna. E a spec 2.5 já decidiu: o `_gold.yml` é a fonte única, e é ele que alimenta as medidas DAX da Fase 4 |
| **Aplicar agora, antes do passo 5** | Mexer no `_gold.yml` muda o contexto, e o contexto é o que estava congelado na medição de 06/12/2026 (tag `fase-6-instrucao-congelada`). Mudar antes de as lacradas entrarem no repositório deixaria o número da fase medindo um sistema que já não existe, sem registro do que mudou no meio |

## Consequências

- **A medição de 06/12/2026 passa a ser de uma versão anterior do contexto**, e isso tem de ficar
  escrito onde o número aparece. A Seção 9.8 do relatório de validação já diz: "a medição é da
  instrução congelada com o contexto incompleto; completado o dicionário, o comportamento pode
  mudar, e a medição que valer será outra".
- **Uma rodada de confirmação é necessária depois de aplicar.** Não a lacrada: ela já foi usada, e
  reusar prova gasta o lacre. A rodada aberta das 24, pelo mesmo motivo que a Seção 8.2 do relatório
  dá: instrução nova (aqui, contexto novo) que nunca rodou não tem como ser chamada de medida.
- **A regra vale para frente, não só para estes dois casos.** Coluna nova em model da Gold que tenha
  população, unidade ou cobertura diferente da vizinha nasce com `description` no mesmo commit. O
  teste `test_llm_contexto.py` já cobra a presença das fórmulas e dos `cuidado` declarados; cobrar
  esta regra automaticamente exigiria a Glue dentro do teste, e isso não existe hoje.
- **O briefing de quem escreve perguntas-ouro mudou junto** (08/12/2026): quem escreve a prova lê as
  duas fontes, não só o dicionário. Foi a lição mais cara da rodada lacrada, e ela é de processo, não
  de código.

## Aplicação, em 10/12/2026

As duas `description` entraram no `_gold.yml` nos dois models, cada uma com um comentário YAML ao
lado dizendo por que ela existe. Nenhuma métrica nova foi declarada: `meta.metricas` não mudou, e
por isso as medidas DAX da Fase 4 continuam valendo sem revisão.

**O delta foi medido, não estimado**, e sem gastar nada: o `contexto.montar_texto()` foi chamado
duas vezes com o MESMO schema de mentira, uma com o `_gold.yml` de antes (`git show HEAD:`) e outra
com o de agora. O schema vem da Glue e não mudou neste commit, então a diferença é só a semântica.
Resultado: **+627 caracteres, ~157 tokens**, contra a estimativa de ~620 e ~155. É a primeira
estimativa desta fase que bate com a medição, e vale dizer que ela era a mais fácil de todas: o
texto já estava escrito no próprio ADR.

**O que falta, e é dele:** a rodada de confirmação das 24 abertas (~$0,21). Ela não é cerimônia. O
contexto mudou, e o comportamento do agente nas perguntas da família M (as de `cuidado`) pode mudar
junto, para melhor ou para pior. Até ela rodar, o que se sabe do agente é o que foi medido com o
contexto incompleto.
