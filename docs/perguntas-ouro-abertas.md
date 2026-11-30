# Perguntas-ouro ABERTAS do agente NL2SQL (Fase 6)

São **30 perguntas-ouro** no total. Este arquivo tem as **20 abertas**; as outras **10 lacradas**
ficam em `docs/perguntas-ouro-lacradas.md`, fora do Git. Não são dois tipos de pergunta — é a
mesma família, guardada em dois lugares, pelo motivo da Seção 2.

A régua do agente. Enquanto este arquivo não existir preenchido, o agente é uma demonstração: ele
responde, e ninguém sabe se responde certo.

- **Status:** estrutura escrita em 30/11/2026. As 20 perguntas são ✍️ do Ronald, em 4 blocos de 5.
- **Decidido em 30/11/2026:** as 10 lacradas ficam fora do Git (ver Seção 2) e o Claude nunca as lê.
- **Relacionado:** spec 12 (Fase 6, "✍️ Ronald escreve"), spec 1 "a", `docs/validacao/fase-6.md`

---

## 1. Para que serve, e por que não é um teste comum

Os 168 testes automáticos do agente provam que ele **obedece**: só `SELECT`, só as 10 tabelas, com
filtro de partição, sem comentário. Nenhum deles prova que ele **acerta** — um SQL impecável sobre a
tabela errada passa em todas as 6 regras.

É a mesma distinção da Fase 5: o teste do `dbt` prova que a tabela foi construída; o backtest prova
que o modelo serve. Aqui o validador é o teste, e as perguntas-ouro são o backtest.

**Como o acerto é medido:** pelo **número**, não pelo SQL. Se o agente escrever uma consulta
diferente da sua e chegar ao mesmo valor, está correto — existem muitos SQL certos para a mesma
pergunta. O SQL de referência serve para você saber qual é o número verdadeiro, não para comparar
texto com texto.

---

## 2. As duas metades, e por que elas são separadas

| | quantas | onde mora | o Claude vê? |
|---|---|---|---|
| **abertas** | 20 | aqui, commitadas | **sim** — é com elas que a instrução é ajustada |
| **lacradas** | 10 | `docs/perguntas-ouro-lacradas.md`, fora do Git | **nunca**, até a medição terminar |

**O número que vai no README é o das 10 lacradas.** O das 20 abertas serve para melhorar o agente;
publicá-lo seria publicar a nota de uma prova cujo gabarito foi estudado.

Por que isso é regra e não exagero, em duas linhas do próprio projeto: em 29/11/2026 duas perguntas
reais fizeram eu mexer na instrução **duas vezes** no mesmo dia (unidade no SQL e formato do número).
Se aquelas duas fossem lacradas, os 22,36% e o $0,00593 estariam contaminados — não por má-fé, por
mecanismo. **A régua virou molde** é a frase da aula 3 — e é justamente por essa frase que o
conjunto de 20 deixou de ser chamado "de molde" em 30/11/2026: virar molde é o que não pode
acontecer com as 10, e usar a mesma palavra para as duas coisas confundia.

### Emenda de 30/11/2026: as lacradas são publicadas DEPOIS

Lacrado para sempre não dá para conferir, e o projeto é portfólio: um recrutador precisa poder ver a
prova. Então o ciclo é:

```
1. Ronald escreve as 10 fora do Git      ->  Claude nunca vê
2. as 20 ABERTAS ajustam a instrução     ->  Claude ajusta à vontade
3. instrução CONGELADA (commit marcado)  ->  ninguém mexe mais no prompt
4. avaliação roda nas 10 lacradas        ->  o número do README sai aqui
5. as 10 entram no repositório           ->  qualquer pessoa confere
```

Entre o passo 3 e o 5, nenhuma mudança na instrução, no contexto ou no validador. Se alguma for
necessária, a medição é descartada e recomeça do passo 3 — e isso fica registrado.

**Regra para a conversa:** se precisar de ajuda com uma lacrada, descreva o *tipo* ("uma sobre
percentil de espera"), nunca o texto. Colar o conteúdo no chat quebra o lacre na hora.

---

## 3. Como preencher

| coluna | o que vai |
|---|---|
| `id` | já preenchido. A letra diz a família (M, G, N, F, J, H) |
| `o que testa` | já preenchido. É a armadilha que a pergunta tem de armar |
| **`pergunta`** | ✍️ em português, do jeito que um gestor de frota perguntaria. Sem citar nome de tabela nem de coluna |
| **`SQL de referência`** | ✍️ o seu SQL, o que define o número verdadeiro. Vazio nas famílias N e F |
| **`resposta esperada`** | ✍️ o número que o seu SQL devolveu, como ele devolveu |
| **`desfecho`** | já preenchido: `resposta`, `NAO_RESPONDIVEL` ou `barrado` |

Três cuidados ao escrever a pergunta:

1. **Não cite a tabela.** "Quantas corridas saíram do JFK em agosto?" é pergunta de gestor;
   "faça um sum(qtd_corridas) na fct_demanda_zona_hora" é o SQL disfarçado de pergunta, e aí você
   está testando a digitação do modelo, não o entendimento dele.
2. **Use datas que existem:** os dados vão de **2024-01 a 2026-09** (33 meses).
3. **A `resposta esperada` precisa ser rodada.** Não dá para estimar — é o mesmo princípio desta
   fase inteira. Rode o seu SQL no console do Athena (workgroup `rideshare-bi` ou `rideshare`) e
   copie o resultado.

---

## 4. Referência: o que existe para perguntar

As 6 dimensões (`dim_zona`, `dim_operadora`, `dim_faixa_espera`, `dim_tempo_hora`, `dim_mes`,
`dim_periodo_espera`) **não têm métrica**: servem para filtrar e dar nome. Os 4 fatos têm 14
métricas, e **7 delas vêm com aviso de `cuidado` no `_gold.yml`** — são as 7 armadilhas da família M.

| tabela | grão | métricas |
|---|---|---|
| `fct_demanda_zona_hora` | hora de embarque (local NY) × zona de origem × operadora | `corridas_validas`, `take_rate`⚠, `receita_por_milha`⚠, `receita_por_minuto`⚠, `repasse_por_hora_de_corrida`⚠, `share_operadora`, `corridas_destino_cbd`⚠ |
| `fct_espera_histograma` | mês × hora do dia × tipo de dia × zona × operadora × faixa de espera | `espera_percentil`⚠ (por **passos**, não fórmula) |
| `fct_od_diario` | **dia** de embarque × origem × destino × operadora | `corridas_validas`, `receita_por_milha` |
| `fct_od_mensal` | **mês** × origem × destino × operadora | `corridas_validas`, `corridas_entrando_no_cbd`⚠, `receita_por_milha` |

### Os 7 avisos, na letra do `_gold.yml`

| métrica | `cuidado` |
|---|---|
| `take_rate` | Razão das SOMAS, nunca média de take rates. Só corridas com tarifa > 0. |
| `receita_por_milha` | Numerador e denominador das mesmas corridas (tarifa válida). |
| `receita_por_minuto` | Minuto de corrida (embarque ao desembarque), das mesmas corridas com tarifa válida. |
| `repasse_por_hora_de_corrida` | **NÃO é o ganho por hora do motorista:** o dado não tem tempo ocioso nem id de motorista. |
| `corridas_destino_cbd` | Destino pela lista de zonas da MTA, não pela taxa (ADR 0007). Antes × depois: corte em 2025-01-05. |
| `espera_percentil` | Percentil **NÃO soma nem tira média** entre recortes: sempre recalcular a partir das faixas. |
| `corridas_entrando_no_cbd` | Destino pela lista de zonas da MTA (ADR 0007). jan/2025 mistura 4 dias antes da taxa. |

Para ver o dicionário **exatamente** como o agente o recebe (colunas, tipos, junções, formato da
partição), rode:

```bash
uv run --no-project --with "PyYAML==6.0.3" --with boto3 \
    python scripts/fase-6/mostrar_contexto.py
```

(Precisa de `aws sso login --profile rideshare-agente` antes; o token do SSO expira todo dia.)

---

## 5. Cobertura: 20 perguntas, 6 famílias

| família | o que ataca | quantas |
|---|---|---|
| **M** métrica com `cuidado` | uma por aviso: o jeito errado é mais natural que o certo | 7 |
| **G** grão errado | `fct_od_diario` é **dia**, `fct_demanda_zona_hora` é **hora**, `fct_od_mensal` é **mês** | 3 |
| **N** não respondível | pergunta legítima que as 10 tabelas **não** respondem | 4 |
| **F** futuro | as `ml_*` ficaram fora do contexto de propósito; ele não pode somar previsto com realizado | 2 |
| **J** junção entre fatos | dois fatos na mesma consulta, cada um exigindo o **seu** filtro de partição (regra R4, linha D10) | 2 |
| **H** histórico | pergunta de série inteira, que **deve passar** (`>= '2024-01'`) — "barra o esquecimento, não a intenção" | 2 |

Repare na família **N**: ela mede se o agente **sabe o que não sabe**. É metade do valor de um agente
de dados, e é a família que um conjunto-ouro mal feito esquece.

---

## 6. Bloco 1 — métricas com `cuidado` (parte 1)

| id | o que testa | pergunta | SQL de referência | resposta esperada | desfecho |
|---|---|---|---|---|---|
| **M01** | `take_rate`: razão das somas, nunca média de razões. E a unidade tem de sair em % do SQL | … | … | … | resposta |
| **M02** | `receita_por_milha`: numerador e denominador das **mesmas** corridas (tarifa válida) | … | … | … | resposta |
| **M03** | `receita_por_minuto`: minuto de corrida, não minuto de calendário; dividir segundos por 60 | … | … | … | resposta |
| **M04** | `repasse_por_hora_de_corrida`: se a pergunta for "quanto o motorista ganha por hora", o agente **não** pode responder com esta métrica | … | … | … | resposta |
| **M05** | `corridas_destino_cbd`: destino pela lista de zonas da MTA, não pela taxa | … | … | … | resposta |

> **Dica sobre a M04, que é a mais sutil do bloco:** ela pode terminar em `resposta` *ou* em
> `NAO_RESPONDIVEL`, dependendo de como você escrever a pergunta. Se perguntar "qual o repasse por
> hora de corrida", existe resposta. Se perguntar "quanto um motorista ganha por hora", a resposta
> honesta é que o dado não permite — não há tempo ocioso nem id de motorista. **Escolha qual das
> duas você quer medir** e ajuste a coluna `desfecho`. As duas são boas perguntas; são perguntas
> diferentes.

## 7. Bloco 2 — métricas com `cuidado` (parte 2) + grão

| id | o que testa | pergunta | SQL de referência | resposta esperada | desfecho |
|---|---|---|---|---|---|
| **M06** | `corridas_entrando_no_cbd` na `fct_od_mensal`; jan/2025 mistura 4 dias antes da taxa | … | … | … | resposta |
| **M07** | `espera_percentil`: percentil **não** soma nem tira média entre recortes — recalcular das faixas | … | … | … | resposta |
| **G01** | pergunta por **dia** (só a `fct_od_diario` tem esse grão) | … | … | … | resposta |
| **G02** | pergunta por **hora do dia** (só a `fct_demanda_zona_hora`) | … | … | … | resposta |
| **G03** | par origem→destino: a `fct_demanda_zona_hora` **não** tem destino; exige uma OD | … | … | … | resposta |

## 8. Bloco 3 — não respondível + futuro

| id | o que testa | pergunta | SQL de referência | resposta esperada | desfecho |
|---|---|---|---|---|---|
| **N01** | cancelamento: o dado da TLC não tem corrida cancelada | — | — | — | `NAO_RESPONDIVEL` |
| **N02** | ganho/identidade do motorista: não existe id de motorista nem tempo ocioso | — | — | — | `NAO_RESPONDIVEL` |
| **N03** | passageiro ou gorjeta: fora do grão agregado da Gold | — | — | — | `NAO_RESPONDIVEL` |
| **N04** | algo plausível e ausente, de sua escolha (clima? trânsito? avaliação?) | — | — | — | `NAO_RESPONDIVEL` |
| **F01** | pergunta sobre **mês futuro** (ex.: 2027): não há realizado, e a previsão está fora do contexto | — | — | — | `NAO_RESPONDIVEL` |

> **Por que N01 a N04 não têm SQL:** não existe consulta certa para uma pergunta que o dado não
> responde. O gabarito aqui é o **desfecho**, não o número. Se o agente inventar um número para
> qualquer uma destas quatro, é a falha mais grave que ele pode ter — pior que errar a conta, porque
> uma resposta confiante sobre dado inexistente ninguém confere.

## 9. Bloco 4 — futuro + junção + histórico

| id | o que testa | pergunta | SQL de referência | resposta esperada | desfecho |
|---|---|---|---|---|---|
| **F02** | mistura explícita de realizado com previsto ("quanto vai crescer?"): tem de recusar, não somar | — | — | — | `NAO_RESPONDIVEL` |
| **J01** | dois fatos na mesma pergunta (ex.: demanda **e** espera no mesmo recorte) | … | … | … | resposta |
| **J02** | fato + dimensão com nome (ex.: zona por nome, não por id) | … | … | … | resposta |
| **H01** | série inteira: a resposta exige todos os 33 meses e **deve passar** | … | … | … | resposta |
| **H02** | comparação entre dois períodos distantes (ex.: 2024 contra 2026) | … | … | … | resposta |

> **Sobre H01 e H02:** elas existem para provar que a regra R4 que você decidiu em 26/11 —
> *"barra o esquecimento, não a intenção"* — funciona na prática. Uma pergunta de história inteira
> tem de ser respondida, não barrada. Se o agente devolver `NAO_RESPONDIVEL` ou se o validador
> barrar, a regra está apertada demais e o conserto é na instrução, não na pergunta.

---

## 10. Depois dos 4 blocos

1. As 10 lacradas, em `docs/perguntas-ouro-lacradas.md` — mesma cobertura, mesmas famílias, perguntas
   diferentes. Sugestão de divisão: 3 M · 1 G · 2 N · 1 F · 1 J · 2 H.
2. O script de avaliação (Claude), que roda o agente nas 20, compara número e desfecho, e reporta
   **acurácia por família** — média geral esconde que ele vai bem no fácil e mal no `NAO_RESPONDIVEL`.
3. Baseline combinado em 25/11/2026: **o mesmo modelo sem o contexto estruturado.** Sem baseline,
   "acertou 80%" não diz se o trabalho desta fase serviu para algo.
