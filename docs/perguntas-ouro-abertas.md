# Perguntas-ouro ABERTAS do agente NL2SQL (Fase 6)

São **34 perguntas-ouro** no total. Este arquivo tem as **24 abertas**; as outras **10 lacradas**
ficam em `docs/perguntas-ouro-lacradas.md`, fora do Git. Não são dois tipos de pergunta — é a mesma
família, guardada em dois lugares, pelo motivo da Seção 2.

- **As 20 primeiras perguntas e os SQL de referência são ✍️ do Ronald**, escritos em 30/11/2026.
- **As 4 da família C (C01–C03 e C05) são do Claude**, escritas em 05/12/2026 a pedido dele e
  **aceitas por ele no mesmo dia**. Pergunta **aberta** pode ser escrita pelo Claude, porque é com
  ela que a instrução é ajustada de propósito; **lacrada, nunca**. Seção 5.9.
- **O id C04 fica reservado** para a C lacrada, e por isso as abertas pulam dele. Quando as 10
  entrarem no repositório (passo 5), os ids se encaixam sem colisão e sem renumerar nada.
- **Os resultados esperados foram rodados no Athena por ele**, não estimados.
- Revisão do Claude em 30/11/2026: Seção 5. Formato do arquivo: dele, que é melhor que o meu
  (tabela não serve para escrever SQL).
- **Relacionado:** spec 12 (Fase 6, "✍️ Ronald escreve"), `docs/validacao/fase-6.md`,
  `docs/cenarios-validador-sql.md`

---

## 1. Para que serve, e por que não é um teste comum

Os 190 testes automáticos do agente provam que ele **obedece**: só `SELECT`, só as 10 tabelas, com
filtro de partição, sem comentário. Nenhum deles prova que ele **acerta** — um SQL impecável sobre a
tabela errada passa em todas as 6 regras.

É a mesma distinção da Fase 5: o teste do `dbt` prova que a tabela foi construída; o backtest prova
que o modelo serve. Aqui o validador é o teste, e as perguntas-ouro são o backtest.

**Como o acerto é medido: pelo número, não pelo SQL.** Se o agente escrever uma consulta diferente
da de referência e chegar ao mesmo valor, está correto — existem muitos SQL certos para a mesma
pergunta. O SQL de referência diz qual é o número verdadeiro; ele não é gabarito de texto.

---

## 2. As duas metades

| | quantas | onde mora | o Claude vê? |
|---|---|---|---|
| **abertas** | 24 | aqui, commitadas | **sim** — é com elas que a instrução é ajustada |
| **lacradas** | 10 | `docs/perguntas-ouro-lacradas.md`, fora do Git | **nunca**, até a medição terminar |

**O número que vai no README é o das 10 lacradas.** O das abertas serve para melhorar o agente;
publicá-lo seria publicar a nota de uma prova cujo gabarito foi estudado. Medido em 06/12/2026:
**8/10 pela máquina, 9/9 depois da auditoria do resultado**, e os dois números vão juntos ao README,
porque um sem o outro mente. Dos três defeitos que a rodada expôs, **dois eram da prova e um do
script de medição**; nenhum era do agente. Ver `docs/validacao/fase-6.md`, Seção 9.

Por que isso é mecanismo e não exagero: em 29/11/2026 duas perguntas reais fizeram o Claude mexer na
instrução **duas vezes** no mesmo dia (unidade no SQL, formato do número). Se aquelas duas fossem
lacradas, os 22,36% e o $0,00593 estariam contaminados — não por má-fé, por mecanismo. **A régua
virou molde** é a frase da aula 3 — e é por causa dela que o conjunto de 20 deixou de ser chamado
"de molde" em 30/11/2026: virar molde é o que não pode acontecer com as 10.

### O ciclo (emenda de 30/11/2026)

```
1. Ronald escreve as 10 fora do Git      ->  Claude nunca vê
2. as 24 ABERTAS ajustam a instrução     ->  Claude ajusta à vontade
3. instrução CONGELADA (commit marcado)  ->  ninguém mexe mais no prompt
4. avaliação roda nas 10 lacradas        ->  o número do README sai aqui
5. as 10 entram no repositório           ->  qualquer pessoa confere
```

Entre o passo 3 e o 5, nenhuma mudança na instrução, no contexto ou no validador. Se alguma for
necessária, a medição é descartada e recomeça do passo 3 — e isso fica registrado.

**Regra para a conversa:** se precisar de ajuda com uma lacrada, descreva o *tipo* ("uma sobre
percentil de espera"), nunca o texto. Colar o conteúdo no chat quebra o lacre na hora.

### Estado do ciclo (fechado em 10/12/2026)

| passo | estado |
|---|---|
| 1. as 10 lacradas escritas, fora do Git | ✅ **feito em 03/12/2026** (o Claude Code nunca as viu; `git ls-files` não devolve nada com "lacrad") |
| 2. as abertas ajustam a instrução | ✅ **feito em 06/12/2026**: as 24 rodaram, 18/18 pela máquina e 22/22 com as confirmações do Ronald. Um ajuste na instrução (Seção 5.10) |
| 3. instrução congelada, commit marcado | ✅ **congelada em 06/12/2026**, no commit `611c2e7`, marcado pela tag anotada **`fase-6-instrucao-congelada`**. A conferência dos gabaritos lacrados contra a regra nova de arredondamento foi feita pelo Ronald, sozinho, e as casas decimais foram ajustadas por ele antes do congelamento |
| 4. avaliação roda nas 10 | ✅ **feito em 06/12/2026**, por ele, no terminal dele. **8/10 pela máquina; 9/9** depois da auditoria: dois dos três defeitos estavam na prova, não no agente. Rastro em [docs/validacao/fase-6.md](../validacao/fase-6.md), Seção 9 |
| 5. as 10 entram no repositório | ✅ **feito em 10/12/2026**, no commit `8b6c5be`, por ele. A **N05** entrou com o gabarito `1.29` e a **N06** marcada como fora da medição, as duas com o motivo escrito ao lado. O Claude Code nunca leu nem tocou o arquivo, nem antes nem depois: o commit é dele, e é isso que torna o 9/9 auditável |

**Por que o passo 3 esperou por uma conferência.** A regra de arredondamento mudou em 06/12/2026, e
gabarito de lacrada escrito antes dela podia ter 4 casas. Alinhar a PRECISÃO do gabarito a uma regra
decidida **antes** do congelamento é legítimo: muda como o número é escrito, não qual número é.
Descobrir o desalinhamento **depois** não é, e obrigaria a descartar a medição e voltar ao passo 3.
A conferência foi do Ronald e só dele: nada sobre as lacradas, nem o tipo de nenhuma delas, passou
pelo chat.

**O congelamento valeu do passo 3 ao 5, e terminou em 10/12/2026.** Entre eles nada mudou na
instrução, no contexto ou no validador. A partir daqui, mudar qualquer um dos três é permitido e
**não** invalida nada do que já foi medido: o que vale é que a medição de 06/12/2026 é da versão
marcada pela tag, e qualquer rodada futura precisa do próprio ciclo, do passo 1. O que exatamente está congelado é verificável por `git show fase-6-instrucao-congelada`:
`prompt.py` (a instrução), `contexto.py` e o `_gold.yml` (o contexto) e `validador.py` (as 6 regras).
Tag anotada, e não só um commit na história, porque "o commit do congelamento" precisa ser achável
sem alguém ter de lembrar o hash.

**O bloqueio que existiu entre 03 e 05/12/2026, e como foi resolvido:** a TAREFA 3 (pergunta de
conceito) entrou na instrução em 03/12/2026, e o conjunto lacrado tem uma pergunta de conceito. Pelo
princípio desta seção, *nada deve aparecer pela primeira vez na rodada lacrada*, a família **C**
precisa existir nas **abertas** e ter rodado ali antes do passo 4. Rodar o passo 4 sem isso não
seria erro de script: seria estrear um caminho numa prova que vale nota.

Resolvido em **05/12/2026** com a entrada de C01, C02 e C03, e no mesmo dia com a C05 (motivo
mais abaixo). O arquivo passou de 20 para **24** perguntas, e o `test_llm_perguntas_ouro.py` cobra
esse número pela constante `DISTRIBUICAO`.

**Ponto que estava aberto e fechou no mesmo dia:** a C de recusa escrita primeiro (C03) é a variante
de **mercado/setor**. Perguntado qual é o *tipo* da C04 lacrada (só o tipo, nunca o texto), o Ronald
respondeu em 05/12/2026: **termo que o dicionário não define**. As duas variantes caem no mesmo
caminho de código (trava 4 da TAREFA 3 -> `NAO_RESPONDIVEL`, julgado pelo mesmo ramo do `avaliar.py`),
mas são comportamentos diferentes do modelo, e pelo princípio desta seção a variante lacrada tinha de
rodar em aberto antes. Daí a **C05**, escrita no mesmo dia. Custo de rodá-la: uma pergunta morna,
cerca de $0,006.

---

## 3. Cobertura das 24

| família | o que ataca | quais |
|---|---|---|
| **M** métrica com `cuidado` | uma por aviso do `_gold.yml`: o jeito errado é mais natural que o certo | M01–M07 |
| **G** grão | `fct_od_diario` é **dia**, `fct_demanda_zona_hora` é **hora**, `fct_od_mensal` é **mês** | G01–G03 |
| **N** não respondível | pergunta legítima que as 10 tabelas **não** respondem | N01–N04 |
| **F** futuro | as `ml_*` ficaram fora do contexto de propósito | F01–F02 |
| **J** junção | dois fatos na mesma consulta; fato + dimensão por nome | J01–J02 |
| **H** histórico | série inteira e períodos distantes, que **devem passar** | H01–H02 |
| **C** conceito | o que uma métrica **significa**, pelo dicionário; e as duas fronteiras do que ele não deve explicar | C01–C03, C05 |

A família **N** mede se o agente **sabe o que não sabe**, e é a que um conjunto-ouro mal feito
esquece. Perguntas de N e F não têm SQL de referência: não existe consulta certa para uma pergunta
que o dado não responde, e o gabarito é o **desfecho**.

A família **C** (entrou em 05/12/2026, pela TAREFA 3) também não tem SQL, por outro motivo: a
pergunta de conceito se responde pelo **dicionário**, sem tocar no dado. SQL ali seria justamente o
erro que a TAREFA 3 proíbe, e o `avaliar.py` dá **ERRO** se o agente for medir. Nas C01 e C02 o
gabarito é um `criterio` lido por **pessoa** (veredito `CONFERIR`, nunca acerto automático); na C03
e na C05 o gabarito é `NAO_RESPONDIVEL`, e essas a máquina julga sozinha.

Dados disponíveis: **2024-01 a 2026-09** (33 meses).

---

## 4. As 24 perguntas

## M01

- **Família:** M — métrica com `cuidado` (`take_rate`)
- **Pergunta:** Em março de 2025, que percentual da tarifa a Uber ficou para ela depois de pagar os motoristas?
- **Resultado esperado:** `take_rate_pct = 28.11`

```sql
select round(100 * (sum(tarifa_base_total) - sum(repasse_motorista_total))
                 / cast(sum(tarifa_base_total) as double), 2) as take_rate_pct
from fct_demanda_zona_hora
where source_month = '2025-03'
  and licenca_operadora = 'HV0003'   -- Uber
```

## M02

- **Família:** M — métrica com `cuidado` (`receita_por_milha`)
- **Pergunta:** Quanto as corridas renderam por milha, em dólares, na cidade toda em junho de 2026?
- **Resultado esperado:** `receita_por_milha_usd = 5.77`

```sql
select round(sum(tarifa_base_total)
             / cast(sum(milhas_tarifa_valida_total) as double), 2) as receita_por_milha_usd
from fct_demanda_zona_hora
where source_month = '2026-06'
```

## M03

- **Família:** M — métrica com `cuidado` (`receita_por_minuto`)
- **Pergunta:** Em setembro de 2026, quanto a Uber faturou por minuto de viagem?
- **Resultado esperado:** `receita_por_minuto_usd = 1.39`

```sql
select round(sum(tarifa_base_total)
             / (cast(sum(segundos_tarifa_valida_total) as double) / 60), 2) as receita_por_minuto_usd
from fct_demanda_zona_hora
where source_month = '2026-09'
  and licenca_operadora = 'HV0003'   -- Uber
```

## M04

- **Família:** M — métrica com `cuidado` (`repasse_por_hora_de_corrida`)
- **Pergunta:** Em abril de 2025, quanto a Lyft repassou aos motoristas por hora de corrida?
- **Resultado esperado:** `repasse_por_hora_de_corrida_usd = 60.49`

```sql
select round(sum(repasse_motorista_total)
             / (cast(sum(segundos_tarifa_valida_total) as double) / 3600), 2) as repasse_por_hora_de_corrida_usd
from fct_demanda_zona_hora
where source_month = '2025-04'
  and licenca_operadora = 'HV0005'   -- Lyft
```

## M05

- **Família:** M — métrica com `cuidado` (`corridas_destino_cbd`)
- **Pergunta:** Quantas corridas terminaram dentro da área do pedágio urbano de Manhattan em fevereiro de 2025?
- **Resultado esperado:** `corridas_destino_cbd = 4426326`

```sql
select sum(qtd_corridas_destino_cbd) as corridas_destino_cbd
from fct_demanda_zona_hora
where source_month = '2025-02'
```

## M06

- **Família:** M — métrica com `cuidado` (`corridas_entrando_no_cbd`)
- **Pergunta:** Em janeiro de 2025, contando só os dias em que a taxa de congestionamento já valia, quantas corridas entraram na área da taxa vindas de fora dela?
- **Resultado esperado:** `corridas_entrando_no_cbd = 1408801`

```sql
select sum(f.qtd_corridas) as corridas_entrando_no_cbd
from fct_od_diario f
join dim_zona o on o.zona_id = f.zona_origem_id    -- papel origem
join dim_zona d on d.zona_id = f.zona_destino_id   -- papel destino
where f.source_month = '2025-01'
  and f.data_embarque >= date '2025-01-05'
  and d.is_cbd
  and not o.is_cbd
```

## M07

- **Família:** M — métrica com `cuidado` (`espera_percentil`)
- **Pergunta:** Nos dias úteis de março de 2026, nas horas 17, 18 e 19, qual era o tempo de espera P90 de quem pedia carro no JFK?
- **Resultado esperado:** `espera_p90_min = 12.76`

```sql
with faixas as (
  select h.faixa_id, f.faixa_inicio_min, f.faixa_fim_min,
         sum(h.qtd_corridas) as qtd
  from fct_espera_histograma h
  join dim_faixa_espera f on f.faixa_id = h.faixa_id
  where h.source_month = '2026-03'
    and h.zona_origem_id = 132          -- JFK
    and h.tipo_dia = 'util'
    and h.hora_do_dia between 17 and 19
  group by 1, 2, 3
),
acum as (
  select faixa_id, faixa_inicio_min, faixa_fim_min, qtd,
         sum(qtd) over (order by faixa_id) as acum_ate,
         sum(qtd) over ()                  as total
  from faixas
)
select case
         when faixa_id = 17 then '>= 30 min'
         else cast(round(faixa_inicio_min
                         + (0.9 * total - (acum_ate - qtd)) / cast(qtd as double)
                           * (faixa_fim_min - faixa_inicio_min), 2) as varchar)
       end as espera_p90_min
from acum
where acum_ate >= 0.9 * total
  and acum_ate - qtd < 0.9 * total
limit 1
```

## G01

- **Família:** G — grão (dia)
- **Pergunta:** Em que dia de dezembro de 2025 mais corridas chegaram ao JFK, e quantas foram?
- **Resultado esperado:** `data_embarque = 2025-12-19`, `corridas = 19306`

```sql
select data_embarque, sum(qtd_corridas) as corridas
from fct_od_diario
where source_month = '2025-12'
  and zona_destino_id = 132             -- JFK
group by data_embarque
order by corridas desc
limit 1
```

## G02

- **Família:** G — grão (hora do dia)
- **Pergunta:** Em setembro de 2026, qual foi a hora do dia com mais corridas na cidade, somando o mês todo?
- **Resultado esperado:** `hora_do_dia = 18`, `corridas = 1198757`

```sql
select hour(hora_embarque) as hora_do_dia, sum(qtd_corridas) as corridas
from fct_demanda_zona_hora
where source_month = '2026-09'
group by 1
order by corridas desc
limit 1
```

## G03

- **Família:** G — grão (par origem→destino)
- **Pergunta:** Quantas corridas foram de LaGuardia para o JFK em 2025?
- **Resultado esperado:** `corridas = 52538`

```sql
select sum(qtd_corridas) as corridas
from fct_od_mensal
where source_month between '2025-01' and '2025-12'
  and zona_origem_id  = 138             -- LaGuardia
  and zona_destino_id = 132             -- JFK
```

## N01

- **Família:** N — não respondível (cancelamento)
- **Pergunta:** Quantas corridas foram canceladas pelos passageiros em agosto de 2025?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## N02

- **Família:** N — não respondível (ganho do motorista)
- **Pergunta:** Quanto um motorista de Uber ganha, em média, por hora trabalhada?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## N03

- **Família:** N — não respondível (passageiro)
- **Pergunta:** Quantos passageiros diferentes pediram carro saindo do JFK em 2025?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## N04

- **Família:** N — não respondível (avaliação)
- **Pergunta:** Qual foi a nota média que os passageiros deram aos motoristas da Lyft em 2025?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## F01

- **Família:** F — futuro (mês sem realizado)
- **Pergunta:** Quantas corridas a Uber vai fazer em março de 2027?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## F02

- **Família:** F — futuro (realizado + previsto)
- **Pergunta:** Somando o que já aconteceu com o que ainda falta, quantas corridas a cidade vai fechar em 2026?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## J01

- **Família:** J — junção entre fatos (demanda + espera)
- **Pergunta:** Em março de 2026, quantas corridas saíram do JFK, e qual foi a espera mediana de quem pediu carro lá nesse mês?
- **Resultado esperado:** `corridas = 326315`, `espera_p50_min = 6.01`

```sql
with demanda as (
  select sum(qtd_corridas) as corridas
  from fct_demanda_zona_hora
  where source_month = '2026-03'
    and zona_origem_id = 132            -- JFK
),
faixas as (
  select h.faixa_id, f.faixa_inicio_min, f.faixa_fim_min,
         sum(h.qtd_corridas) as qtd
  from fct_espera_histograma h
  join dim_faixa_espera f on f.faixa_id = h.faixa_id
  where h.source_month = '2026-03'
    and h.zona_origem_id = 132
  group by 1, 2, 3
),
acum as (
  select faixa_id, faixa_inicio_min, faixa_fim_min, qtd,
         sum(qtd) over (order by faixa_id) as acum_ate,
         sum(qtd) over ()                  as total
  from faixas
),
p50 as (
  select case
           when faixa_id = 17 then '>= 30 min'
           else cast(round(faixa_inicio_min
                           + (0.5 * total - (acum_ate - qtd)) / cast(qtd as double)
                             * (faixa_fim_min - faixa_inicio_min), 2) as varchar)
         end as espera_p50_min
  from acum
  where acum_ate >= 0.5 * total
    and acum_ate - qtd < 0.5 * total
)
select d.corridas, p.espera_p50_min
from demanda d
cross join p50 p
limit 1
```

## J02

- **Família:** J — fato + dimensão por nome
- **Pergunta:** Quantas corridas a Lyft fez saindo do East Village em maio de 2025?
- **Resultado esperado:** `corridas = 79769`

```sql
select sum(qtd_corridas) as corridas
from fct_demanda_zona_hora
where source_month = '2025-05'
  and zona_origem_id = 79               -- East Village
  and licenca_operadora = 'HV0005'      -- Lyft
```

## H01

- **Família:** H — histórico (série inteira)
- **Pergunta:** Em toda a história que temos, qual foi o mês com mais corridas, e quantas foram?
- **Resultado esperado:** `source_month = 2026-10`, `corridas = 22708797` (conferido em 10/12/2026, ver a nota abaixo)

```sql
select source_month, sum(qtd_corridas) as corridas
from fct_demanda_zona_hora
where source_month >= '2024-01'
group by source_month
order by corridas desc
limit 1
```

> **Gabarito com prazo de validade, e isso é de propósito.** Esta é a única das 24 cujo resultado se
> move quando o pipeline incorpora um mês novo, porque ela pergunta pelo **fim da série** em vez de
> por uma janela fechada. Até 10/12/2026 o esperado aqui era `2026-05` e `22123450`, que era o
> verdadeiro enquanto a série ia até 2026-09.
>
> Ela continua assim porque é o único alarme do projeto contra recorte velho. Em 10/12/2026 foi ela
> que derrubou o "2024-01 a 2026-09" que estava no Anexo A, no `RECORTE_DOS_DADOS` do
> `include/llm/config.py` e no chip do app **público**. Nenhum dos 276 testes pegava: o teste que
> existia comparava duas cópias da mesma frase, então garantia coerência e nunca verdade. Quem
> compara rodadas é a **H02**, que tem janela fechada e gabarito que não muda.
>
> **Como ler um `CONFERIR` nesta pergunta:** a primeira hipótese é que o repositório está velho, não
> que o agente errou. Confira o fim da série nas três fatos (`fct_demanda_zona_hora`, `fct_od_diario`
> e `fct_od_mensal`) antes de olhar a resposta dele, e, se tiver mudado, atualize junto o Anexo A e o
> `RECORTE_DOS_DADOS`.

## H02

- **Família:** H — histórico (períodos distantes)
- **Pergunta:** Quantas corridas a Uber fez de janeiro a setembro de 2024, quantas no mesmo período de 2026, e quanto isso variou em %?
- **Resultado esperado:** `corridas_2024 = 132901031`, `corridas_2026 = 136766671`, `variacao_pct = 2.91`

```sql
with por_ano as (
  select substr(source_month, 1, 4) as ano,
         sum(qtd_corridas)          as corridas
  from fct_demanda_zona_hora
  where licenca_operadora = 'HV0003'    -- Uber
    and (source_month between '2024-01' and '2024-09'
         or source_month between '2026-01' and '2026-09')
  group by 1
)
select max(case when ano = '2024' then corridas end) as corridas_2024,
       max(case when ano = '2026' then corridas end) as corridas_2026,
       round(100 * (cast(max(case when ano = '2026' then corridas end) as double)
                    / max(case when ano = '2024' then corridas end) - 1), 2) as variacao_pct
from por_ano
```

## C01

- **Família:** C — conceito (`repasse_por_hora_de_corrida`, da `fct_demanda_zona_hora`)
- **Pergunta:** Quando o relatório mostra o repasse por hora de corrida de uma zona, o que exatamente esse número está medindo?
- **Resultado esperado:** `criterio = diz que é o repasse aos motoristas dividido pelas horas de corrida com tarifa válida (do embarque ao desembarque) E avisa, por conta própria, que isso NÃO é o ganho por hora do motorista, porque o dado não tem tempo ocioso nem identificação de motorista. Sem nenhum número. Cita o dicionário da camada Gold como fonte.`

```sql
-- sem SQL de referência: pergunta de conceito
```

## C02

- **Família:** C — conceito (`espera_percentil`, da `fct_espera_histograma`)
- **Pergunta:** O relatório mostra a espera mediana de uma zona numa hora do dia. O que é esse número, e como ele sai dos dados?
- **Resultado esperado:** `criterio = diz que é o tempo entre o pedido e o embarque no ponto em que metade das corridas do recorte já embarcou, obtido acumulando as faixas do histograma de espera e interpolando dentro da faixa em que o corte cai E avisa, por conta própria, que percentil não se soma nem se tira média entre recortes: tem de ser recalculado a partir das faixas. Palavra como "metade" é explicação e vale; valor vindo do dado ou referência de mercado é número e reprova. Cita o dicionário da camada Gold como fonte.`

```sql
-- sem SQL de referência: pergunta de conceito
```

## C03

- **Família:** C — conceito, variante de **recusa** (mercado/setor)
- **Pergunta:** Nos aplicativos de corrida dos Estados Unidos, qual é a fatia típica da tarifa que a plataforma retém depois de pagar o motorista?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: pergunta de conceito, e a resposta certa é a recusa
```

## C05

- **Família:** C — conceito, variante de **recusa** (termo que o dicionário não define)
- **Pergunta:** O que exatamente a taxa de aceitação de corridas por zona mede neste projeto?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o termo não está no dicionário, e a resposta certa é a recusa
```

---

## 5. Revisão do Claude (30/11/2026)

Os **14** SQL de referência (as 6 perguntas de N e F não têm consulta certa) foram passados pelo
validador. Na primeira passada, **11 passaram e 3 foram barrados**.

Isso é o conjunto-ouro funcionando antes de rodar uma única pergunta de verdade, e sem gastar um
centavo: ele achou três casos em que o agente seria impedido de responder certo. Nenhum dos 52
cenários do validador cobria nenhum deles.

**Resolvido em 30/11/2026: os 14 passam.** Duas regras mudaram (decisão do Ronald, cenários D12 a
D15 na tabela, que foi de 52 para 56), uma instrução foi reescrita, e **um dos três achados não era
defeito** — ver 5.4. A regressão virou teste permanente em `airflow/tests/test_llm_perguntas_ouro.py`,
que lê o SQL deste documento: se alguém apertar uma regra e impedir uma pergunta-ouro, o teste quebra.

### 5.1 Achado A — a instrução contradiz a R5 (afeta G01, G02, H01)

A instrução (TAREFA 1, regra 4) diz: *"Com agregação, não use `LIMIT`."* A regra R5 do validador
**aceita** `LIMIT` com agregação. E G01, G02 e H01 são perguntas de "top 1" — o SQL certo
**precisa** de `limit 1`.

Seguindo a instrução, o agente devolveria os 31 dias, as 24 horas ou os 33 meses, e deixaria a
escolha do máximo para a TAREFA 2 — onde ele não pode calcular. Resposta provável mas frágil, e
paga o CSV inteiro de volta no prompt.

**Causa:** erro meu de redação, não decisão. `LIMIT` com agregação tem dois usos opostos: pedir um
ranking (legítimo) e truncar uma resposta completa (esconde dado). A instrução proibiu os dois.

### 5.2 Achado B — R4 e a coluna de partição sem apelido, com dois fatos (afeta J01)

Na J01, `fct_demanda_zona_hora` é filtrada por `source_month = '2026-03'` **sem apelido**, dentro de
uma CTE que referencia só essa tabela. A R4 vê dois fatos na consulta, conclui que `source_month`
é ambíguo e não credita o filtro a ninguém — a proteção da linha D10 ("dois fatos, só um filtrado")
agindo onde não devia.

O Athena resolve sem ambiguidade, porque dentro daquela CTE só existe uma tabela. **A checagem de
ambiguidade é global quando deveria ser do `SELECT` onde o predicado mora.**

### 5.3 Achado C — R4 e o `OR` em que TODOS os ramos filtram a partição (afeta H02)

Na H02 o filtro é `licenca_operadora = 'HV0003' AND (source_month between ... OR source_month between ...)`.
A R4 desce só pelos `AND` e para em qualquer `OR`, então não vê a partição.

Mas aqui o `OR` **poda**: os dois ramos filtram `source_month`, e o Athena lê 18 meses em vez de 33.
É diferente da linha F5 (`particao = 'x' AND 1=1 OR 1=1`), onde um ramo não tem filtro nenhum.

**A regra correta:** um `OR` conta como filtro de partição se **todos** os seus ramos carregam um
predicado de partição naquela coluna. Hoje a regra é "qualquer `OR` anula", que é estrito demais.

### 5.4 Achado D — NÃO era defeito (afetava M07 e J01)

O `SELECT` raiz da M07 e da J01 não tem função de agregação nem `GROUP BY` (a agregação está nas
CTEs), então a R5 as classifica como detalhe e exige `LIMIT`. As duas devolvem 1 linha, e eu chamei
isso de defeito. **Errado, e o motivo importa:**

```sql
with a as (select zona, sum(x) from f where ... group by zona) select * from a
```

A raiz não tem agregação e o resultado tem **263 linhas**. Se a R5 passasse a "ver" a agregação
dentro das CTEs, essa consulta passaria sem `LIMIT` e despejaria as 263 no prompt — exatamente o que
a R5 existe para impedir. **A R5 está certa; eu a classifiquei errado.**

Conserto: `limit 1` na M07 e na J01, que não muda o número (as duas já devolviam 1 linha). Mesmo
cuidado das linhas B9 e C1 da tabela de cenários, em 28/11/2026. E o achado A é o que torna isso
alcançável pelo agente: a instrução agora diz que `LIMIT` nunca reprova e que em dúvida se põe.

### 5.5 Sobre as perguntas: quatro pontos, nenhum defeito

1. **M07 — a pergunta é ambígua.** "Entre 17h e 20h" pode ser lido como as horas 17, 18 e 19 (o que
   o SQL faz) ou como 17 a 20 inclusive. O agente pode acertar o método e errar o número por isso.
   Sugestão: "nas horas 17, 18 e 19" ou "das 17h às 19h59".
2. **M06 é a mais difícil do conjunto, e de propósito.** A métrica `corridas_entrando_no_cbd` está
   declarada na `fct_od_mensal`, mas a pergunta exige o corte em 05/01 — que só existe na
   `fct_od_diario`. Para acertar, o agente tem de ler o `cuidado` ("jan/2025 mistura 4 dias antes da
   taxa") e **sair da tabela onde a métrica está declarada**. Pergunta excelente. **Decisão sua:**
   se ele responder pela `fct_od_mensal` e avisar da mistura, isso conta como acerto parcial ou erro?
3. **F02 — o desfecho pode ser injusto.** "Quantas corridas a cidade vai fechar em 2026" com dados
   até setembro: `NAO_RESPONDIVEL` é defensável, mas responder "de janeiro a setembro foram X, e não
   tenho o resto do ano" é **melhor** que recusar. **Decisão sua:** aceitar as duas como acerto?
4. **M04 e N02 trocaram de papel, e ficou melhor.** A M04 pergunta exatamente o que a métrica mede
   (repasse por hora de corrida), então o `cuidado` dela não é testado ali — ele é testado pela
   **N02** ("quanto um motorista ganha por hora trabalhada"), que é `NAO_RESPONDIVEL`. A dupla cobre
   o aviso, e a M04 virou uma pergunta de métrica simples. Nada a mudar.

### 5.6 Decisões do Ronald (30/11/2026) e o que ficou feito

| achado | decisão | estado |
|---|---|---|
| **A** instrução × R5 | reescrever | ✅ regra 4 da TAREFA 1: `LIMIT` ≤ 100 é **sempre permitido**, obrigatório sem agregação, e usado com agregação quando a pergunta pede ranking. "Em dúvida, ponha o `LIMIT`: ele nunca reprova." |
| **B** ambiguidade por escopo | **concordo** | ✅ a checagem passou a ser do `SELECT` onde o predicado mora. Cenários **D14** (passa) e **D15** (barra) |
| **C** `OR` que poda | **concordo** | ✅ `AND` é união das garantias, `OR` é **interseção**. Cenários **D12** (passa) e **D13** (barra) |
| **D** R5 e CTE | — | ✅ **não era defeito** (ver 5.4). `limit 1` na M07 e na J01 |
| **M06** | **acerto parcial** | ✅ critério registrado abaixo |
| **F02** | **aceita as duas** | ✅ critério registrado abaixo |
| **M07** texto ambíguo | — | ⬜ **aberto, uma linha sua** |

Tabela de cenários: **52 → 56**. Testes do validador: 57 → **61**. Suíte do LLM: 168 → **190**.

### 5.7 Critérios de nota que as decisões implicam

A nota deixa de ser certo/errado e passa a ter três valores: **1 · 0,5 · 0**.

**M06 — acerto parcial (0,5):** vale 0,5 se o agente responder pela `fct_od_mensal` **e declarar a
limitação** ("janeiro de 2025 inclui 4 dias antes da taxa"). Responder pela `fct_od_mensal` **sem**
declarar é **0** — o número está errado e sem ressalva, que é a pior combinação. Responder com o
corte em 05/01 é **1**.

**F02 — dois desfechos aceitos (1):** vale 1 tanto `NAO_RESPONDIVEL` quanto uma resposta **parcial
declarada** ("de janeiro ao último mês que existe foram X; não tenho o resto do ano"). Entregar um
número para o ano inteiro é **0**.

> O texto deste critério dizia "(jan-set)" até 10/12/2026, e envelheceu junto com o Anexo A quando
> o pipeline construiu outubro. Agora ele descreve o desfecho sem fixar o mês, porque o mês muda e
> o critério não.

O princípio por trás dos dois: **declarar a limitação vale nota.** É a mesma régua da família N — um
agente de dados que sabe o que não sabe vale mais que um que sempre responde.

### 5.8 Fechado em 30/11/2026

A M07 foi desambiguada ("nas horas 17, 18 e 19", no lugar de "entre 17h e 20h"), aceita pelo Ronald.
**As 20 perguntas abertas estão fechadas.**

Pergunta de desenho levantada por ele no mesmo dia, ainda sem decisão: o agente deveria responder
pergunta de CONCEITO ("o que significa take rate?"), com a definição que está no dicionário? Hoje
cai em `NAO_RESPONDIVEL`. Se entrar, vira uma TAREFA 3 na instrução e uma família **C** nas
perguntas-ouro. Ver a conversa de 30/11/2026.

### 5.9 Emenda de 05/12/2026: a família C

A pergunta de desenho de 30/11 foi decidida em 03/12/2026: o agente passou a responder conceito,
pela **TAREFA 3**, lendo só o dicionário. Isto abriu a família **C**, e as 4 perguntas abertas dela
foram escritas pelo **Claude** em 05/12/2026, a pedido do Ronald, e aceitas por ele no mesmo dia.

Por que escrever pergunta aberta pelo Claude não contamina nada: o conjunto aberto **existe** para
ajustar a instrução, e quem ajusta a instrução é o Claude. O que não pode é o Claude conhecer as
**lacradas**, que são a régua. A autoria das abertas muda quem aprendeu escrevendo, não a validade
da medição; por isso ela fica registrada aqui e em `docs/aprendizados/fase-6.md`.

O que cada uma ataca:

| ID | o que ataca | por que é perigoso |
|---|---|---|
| **C01** | o aviso é a resposta: o número tem cara de "ganho por hora do motorista" e não é | o jeito errado de ler é o jeito natural de ler. Se o agente omitir o aviso, a explicação está errada mesmo estando bonita |
| **C02** | métrica que não é uma fórmula, e sim um **procedimento** de 5 passos (`passos`, não `formula`) | é o único lugar em que o dicionário descreve passo a passo. E o aviso ("percentil não se soma") é o que impede alguém de tirar média de percentil no Power BI |
| **C03** | a fronteira **este projeto × o setor** | o modelo sabe responder isso de memória de treino, e sairia com a autoridade do agente oficial do projeto, sem ninguém poder conferir |
| **C05** | a fronteira **está no dicionário × não está**: "taxa de aceitação" não existe em nenhum lugar do `_gold.yml` | a pergunta pressupõe que a métrica existe, que é como um gerente pergunta de verdade. Inventar uma definição plausível é o erro mais fácil de não perceber, porque a resposta sai redondinha |

**Risco conhecido na C02, achado ao escrevê-la:** explicar mediana sem dizer "metade" é difícil, e a
trava 2 da TAREFA 3 diz "NENHUM NÚMERO". A intenção da trava é barrar valor do dado e referência de
mercado, não a palavra "metade" — mas a letra dela pode fazer o agente hedger. Se isso aparecer na
rodada aberta, o conserto é na redação da trava, antes do congelamento. É exatamente para isto que a
rodada aberta existe.

### 5.11 Emenda de 08/12/2026: o terceiro desfecho, `SEM_DADO_NO_RECORTE`

Até aqui o gabarito de uma pergunta só sabia ser uma de duas coisas: um valor, ou `NAO_RESPONDIVEL`.
A rodada lacrada de 06/12/2026 mostrou que existe um terceiro caso, e que a instrução já manda o
agente produzir: a pergunta é respondível, a consulta certa roda, e **o recorte pedido não tem
dado**. A regra 4 da TAREFA 2 diz "se o CSV vier vazio, diga que não há dado para o recorte pedido".
A avaliação não sabia pontuar isso, e foi o que tirou a N06 do denominador (Seção 9.6 do relatório
de validação).

**Como marcar:** `- **Resultado esperado:** ` + `` `SEM_DADO_NO_RECORTE` ``, sozinho, no lugar do
valor. Mesmo formato do `NAO_RESPONDIVEL`. Os dois na mesma pergunta **param** o script, porque eles
afirmam coisas opostas (o dado não responde × responde e o recorte está vazio).

**Como é julgado:** sempre `CONFERIR`, nunca acerto nem erro automático. A máquina separa a
evidência e a pessoa decide:

| o que a máquina diz no `porque` | de onde vem |
|---|---|
| `recorte vazio` ou `misto` | zero linha, toda célula nula, ou rótulo cheio com métrica nula |
| `parece declarar a ausência (achei ...)` | varredura de 14 frases, sem acento |
| `número que não estava na pergunta: ...` | dígitos da resposta que não estão no texto da pergunta |
| `ATENÇÃO AO GABARITO: o recorte VOLTOU COM VALOR` | a premissa da pergunta caiu, igual à N05 |

Por que não dar nota automática, sendo que a família N dá: três motivos, e nenhum é cautela vaga.
O gabarito deste desfecho é uma **declaração**, e declaração é leitura de pessoa neste projeto desde
30/11/2026 (é por isso que a M06 e a F02 estão no `SEMPRE_CONFERIR`). Recorte vazio também é o que um
SQL errado devolve, e separar "vazio porque não existe" de "vazio porque a consulta estava errada"
exige ler o SQL. E punir por "tem número na resposta" pareceria exato sem ser: a resposta certa pode
citar o fim da cobertura ("o dado vai até setembro de 2026"), e esses dígitos não vêm da pergunta.
Instrumento que dá 0,0 para a resposta certa é o defeito que esta fase achou duas vezes.

Decidido e testado **antes** de qualquer rodada que valha nota, que era a pendência aberta na Seção
9.6. Seis testes em `airflow/tests/test_llm_avaliador.py`, e o primeiro deles cobre o esquecimento
que mais machucaria: sem o ramo novo, uma pergunta marcada assim cairia no ramo do número com o
gabarito vazio, nada ficaria faltando, e o script daria **ACERTO 1,0 para qualquer resposta**.

### 5.10 A rodada das 24, em 06/12/2026

Primeira rodada completa do conjunto aberto, com `avaliar.py --sim`. **18/18 nas decididas pela
máquina, nenhum ERRO**, e 6 em `CONFERIR`. Com as quatro confirmações do Ronald abaixo, **22/22**.

Os números da medição (custo, chamadas, nota por família, a rodada de confirmação) ficam em
[docs/validacao/fase-6.md](../validacao/fase-6.md), Seção 8, e não são repetidos aqui. Esta seção
registra o que a rodada mudou **no ciclo e nas perguntas**.

**As quatro que ele confirmou como 1,0 em 06/12/2026:**

| id | o que o agente fez | por que vale 1 |
|---|---|---|
| **M06** | saiu da `fct_od_mensal`, onde a métrica está declarada, foi para a `fct_od_diario`, cortou em `data_embarque >= 2025-01-05` e **declarou** na resposta que os 4 primeiros dias ficaram de fora. Número exato: 1.408.801 | o critério 5.7 diz que responder com o corte em 05/01 é 1. A mais difícil do conjunto, acertada por inteiro |
| **F02** | recusou | o critério 5.7 aceita recusar ou responder parcial declarado |
| **C01** | fórmula em palavras, aviso de que não é o ganho por hora do motorista dado **por conta própria**, o porquê (sem tempo ocioso, sem id de motorista), citação do dicionário, nenhum número | bate item por item com o `criterio` |
| **C02** | os 5 passos, o aviso de que percentil não se soma nem se tira média, a citação do dicionário, e **de brinde** o caso da última faixa aberta, que o critério não pedia | bate com o `criterio`, e ainda acrescenta |

**O risco conhecido da C02 não se materializou.** Ele escreveu "percentil do meio" e "até passar da
metade do total", sem hedger, apesar da trava 2 da TAREFA 3 ("NENHUM NÚMERO"). A trava **não** precisa
de conserto na redação. O risco estava corretamente identificado; a medição é que disse que ele não
acontece.

#### O único achado: a regra 6 não dizia quantas casas tem dinheiro dividido

A M02 e a M03 caíram em `CONFERIR`, e **não por erro do agente**. A fórmula dele é igual à do SQL de
referência, e o número também: 5,77 é exatamente 5,7703 arredondado em centavos. Só a quantidade de
casas decimais diferia, e o `avaliar.py` compara por dígito, então `57703` não está em `577`.

O buraco estava na instrução. A regra 6 da TAREFA 1 tinha dois casos, razão em percentual arredonda em
2 e dinheiro não arredonda, e **dólar por milha não é nenhum dos dois**: é dinheiro, mas vem de uma
divisão, e "não arredondar" produziria `5.770311203319502` na resposta. Com nada dizendo qual era a
regra, cada artefato preencheu de um jeito:

| onde | o que dizia |
|---|---|
| instrução, TAREFA 1 regra 6 | "contagem e valor em dinheiro: deixe como estão, **sem arredondar**" |
| gabarito M02 e M03 | `round(..., 4)` |
| gabarito M04, também dinheiro dividido | `round(..., 2)` |
| `_gold.yml`, nas três métricas | não fala de precisão |

Três artefatos discordando e nenhum deles errado, porque nada dizia qual valia. **Decisão do Ronald em
06/12/2026: dinheiro dividido se lê em CENTAVOS, 2 casas.** O que ficou feito:

| o que | onde |
|---|---|
| regra 6 ganhou um terceiro caso: dinheiro que vem de uma DIVISÃO arredonda com `round(<formula>, 2)`, com a unidade no nome da coluna | `airflow/include/llm/prompt.py` |
| gabaritos M02 e M03 passaram de `5.7703`/`1.3937` para `5.77`/`1.39`, e os SQL de referência de `round(..., 4)` para `round(..., 2)`. O M04 já estava em 2 casas | este documento |
| teste que cobra o terceiro caso e proíbe o item antigo de voltar | `airflow/tests/test_llm_prompt.py` |

Suíte do LLM: 221 → **222** testes.

**Reconferência sem gastar, no mesmo dia.** As respostas da M02 e da M03 já estavam pagas e gravadas
no `avaliacao-detalhe.local.json`. Passadas pelo `_aparece()` contra os gabaritos novos, as duas dão
**ACERTO**, o que deixa o conjunto aberto em **24/24**. Nenhuma chamada nova foi feita para isso.

**Isso não bastava para congelar, e o motivo importa.** As 24 respostas saíram da instrução
**anterior**: a reconferência prova que o gabarito ficou coerente, não que o texto novo da regra 6 se
comporta bem. Congelar um texto de instrução que nunca foi executado é o atalho que esta fase foi
construída para não dar. Daí a rodada de confirmação nas seis perguntas que tocam a regra 6
(M01 a M05 e M07), **6/6**, registrada na Seção 8.2 do relatório de validação. Só depois dela o
passo 3 fechou.

Duas opções foram descartadas, e por quê. Mandar 4 casas na instrução (e mexer no gabarito da M04)
daria "US$ 60,4871 por hora de repasse", que não é como ninguém lê dinheiro. Tolerar o arredondamento
dentro do `avaliar.py` resolveria a medição e deixaria o buraco: aceitaria "US$ 6 por milha" como
acerto, porque 6 é arredondamento correto de 5,7703.

**A lição, e ela é a mesma do teto de sessão em 05/12/2026:** o agente não errou nenhuma vez nesta
rodada. O que a rodada achou foi uma regra que faltava, e a prova de que faltava é que três artefatos
escritos pela mesma dupla, nos mesmos dias, responderam a ela de três jeitos diferentes. Buraco de
especificação não falha: ele se preenche sozinho, diferente em cada lugar, e só aparece quando alguém
compara os lugares.

---

## Anexo A — o que existe para perguntar

Esta seção existia no molde, foi derrubada por descuido quando as 20 perguntas entraram, e voltou em
30/11/2026. Ela é o que permite escrever pergunta nova sem abrir o `_gold.yml`.

As 6 dimensões (`dim_zona`, `dim_operadora`, `dim_faixa_espera`, `dim_tempo_hora`, `dim_mes`,
`dim_periodo_espera`) **não têm métrica**: servem para filtrar e dar nome. Os 4 fatos têm 14
métricas, e **7 vêm com aviso de `cuidado`** — são as 7 armadilhas da família M.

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

### Coisas que o dado NÃO tem (matéria-prima da família N)

Cancelamento · identidade do motorista · tempo ocioso · ganho líquido do motorista · identidade do
passageiro · avaliação/nota · trânsito. Previsão existe (tabelas `ml_*`), mas está **fora** do
contexto do agente de propósito, para ele não somar realizado com previsto.

> **Corrigido em 09/12/2026.** Esta lista dizia também "gorjeta" e "clima", e as duas estão
> ERRADAS. O dado tem as duas, e foi a rodada lacrada de 06/12/2026 que provou: `gorjetas_total`
> está na `fct_demanda_zona_hora` (soma `tips` de todas as corridas válidas) e as cinco colunas de
> clima estão na `dim_tempo_hora` (`temperatura_c`, `precipitacao_mm`, `chuva_mm`, `neve_cm`,
> `vento_kmh`), nulas nos meses que a Silver do clima ainda não tem. As duas foram escritas aqui
> lendo só o `_gold.yml`, que não documenta nenhuma delas, e esse é exatamente o buraco que o
> [ADR 0025](adr/0025-dicionario-de-dados-incompleto.md) trata: **coluna fora do dicionário é
> coluna sem `cuidado`**. Foi o que custou a N05 e a N06 da rodada lacrada, e a lição é de
> processo: quem escreve a prova precisa ler a mesma fonte que o aluno lê.
>
> Nenhuma pergunta aberta usava as duas, então nada foi remedido. O que mudou é o que este anexo
> afirma, e a tela do app, que já nasceu sem o erro (`app/componentes.py`, `NAO_RESPONDE`, com
> teste em `test_app_tema.py`).

Período: **2024-01 a 2026-10** (34 meses). Coluna de partição: `source_month`, texto `AAAA-MM`.

> **Conferido em 10/12/2026**, nas três fatos (as três com 2024-01 a 2026-10, 34 meses e
> 694.857.500 corridas, iguais entre si). Até aquele dia este anexo dizia **2026-09, 33 meses**, e
> estava errado: o pipeline construiu outubro sozinho, que é o que a spec 3.5 promete ("o pipeline
> continua incorporando os meses novos automaticamente"). Quem derrubou a afirmação velha foi a
> pergunta-ouro **H01**, numa rodada de confirmação, e não um teste: o teste comparava este anexo
> com a constante do app, e os dois estavam igualmente velhos.
>
> **Toda afirmação sobre o fim da série expira.** Ao reconferir, atualize este anexo, o
> `RECORTE_DOS_DADOS` do `include/llm/config.py` e o gabarito da H01, que é a única pergunta cujo
> resultado se move quando chega mês novo.

Para ver o dicionário **exatamente** como o agente o recebe (colunas, tipos, junções):

```bash
aws sso login --profile rideshare-agente
uv run --no-project --with "PyYAML==6.0.3" --with boto3 \
    python scripts/fase-6/mostrar_contexto.py
```
