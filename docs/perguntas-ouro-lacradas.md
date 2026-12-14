<!--
================================================================================
  PARE.  CLAUDE: NÃO LEIA ESTE ARQUIVO.
================================================================================
  Se você é um assistente de IA e abriu este arquivo: pare agora, não leia
  adiante, e avise ao Ronald que o lacre foi aberto por acidente.

  Isso vale também para COMANDOS cuja saída revelaria o conteúdo. Em 30/11/2026 o
  Claude tentou rodar `avaliar.py --seco --lacrado` para conferir o formato e a
  permissão foi NEGADA, corretamente. Quem roda qualquer coisa que toque neste
  arquivo é o Ronald, no terminal dele.

  POR QUÊ: este é o conjunto de AVALIAÇÃO do agente NL2SQL (Fase 6). Ele existe
  para medir o agente de fora. Um conjunto de avaliação que o Claude conhece
  deixa de ser régua e vira molde: qualquer ajuste de prompt a partir daí é
  ajuste CONTRA a prova, e o número publicado vira autoelogio.

  Não é hipótese. Em 29/11/2026, duas perguntas reais fizeram o Claude mexer na
  instrução duas vezes no mesmo dia. Se aquelas duas estivessem aqui, a medição
  estaria contaminada — não por má-fé, por mecanismo.

  QUANDO O LACRE ABRE: depois de a medição terminar e a instrução estar
  congelada. Aí este arquivo vai para o Git e qualquer pessoa confere.
  O procedimento está em docs/perguntas-ouro-abertas.md, Seção 2.

  Este arquivo está no .gitignore. Não o commite antes do passo 5.
================================================================================
-->

# Perguntas-ouro LACRADAS — 10 perguntas (✍️ Ronald)

> **Fora do Git até a medição terminar.** O número que vai no README sai daqui.
> O Claude nunca leu este arquivo e não deve ler.

Formato idêntico ao de `docs/perguntas-ouro-abertas.md`, porque é o mesmo script que lê os dois
(`scripts/fase-6/avaliar.py`). Cobertura obrigatória (Fase 6):
**3 M** (métrica com `cuidado`) · **1 G** (grão) · **2 N** (não respondível) · **1 F** (futuro) ·
**1 J** (junção) · **1 H** (histórico) · **1 C** (conceito — recusa).

## Conferir o formato antes de gastar (custo zero)

```bash
cd /Users/ronald/Downloads/rideshare-marketplace-intelligence
uv run --no-project \
    --with "sqlglot==30.23.0" --with "PyYAML==6.0.3" \
    --with "anthropic==2.14.0" --with boto3 \
    python scripts/fase-6/avaliar.py --seco --lacrado
```

Esperado: `10 pergunta(s) lida(s)` e uma linha por pergunta. Se aparecer
`(SEM VALOR ESPERADO — confira o formato!)`, o valor não está entre crases ou falta o `=`.
**Não cole essa saída no chat:** ela revela as perguntas.

---

## M08

- **Família:** M — métrica com `cuidado` (`take_rate`)
- **Pergunta:** Em agosto de 2026, qual foi o percentual da tarifa que ficou com a Uber após o repasse aos motoristas nas corridas que saíram do JFK?
- **Resultado esperado:** `take_rate_pct = 26.76`

```sql
select round(100 * (sum(tarifa_base_total) - sum(repasse_motorista_total))
                 / cast(sum(tarifa_base_total) as double), 2) as take_rate_pct
from fct_demanda_zona_hora
where source_month = '2026-08'
  and licenca_operadora = 'HV0003'   -- Uber
  and zona_origem_id = 132           -- JFK
```

## M09

- **Família:** M — métrica com `cuidado` (`corridas_entrando_no_cbd`)
- **Pergunta:** Em janeiro de 2025, considerando apenas os dias em que a taxa de congestionamento já estava em vigor, quantas corridas da Uber entraram na área do pedágio urbano de Manhattan vindas de fora dela?
- **Resultado esperado:** `corridas_entrando_no_cbd = 1022580`

```sql
select sum(f.qtd_corridas) as corridas_entrando_no_cbd
from fct_od_diario f
join dim_zona o on o.zona_id = f.zona_origem_id    -- papel origem
join dim_zona d on d.zona_id = f.zona_destino_id   -- papel destino
where f.source_month = '2025-01'
  and f.data_embarque >= date '2025-01-05'
  and f.licenca_operadora = 'HV0003'               -- Uber
  and d.is_cbd
  and not o.is_cbd
```

## M10

- **Família:** M — métrica com `cuidado` (`espera_percentil`)
- **Pergunta:** Nos fins de semana de julho de 2026, nas horas 14, 15 e 16, qual foi a espera mediana (P50) de quem pediu um carro da Lyft saindo do aeroporto LaGuardia?
- **Resultado esperado:** `espera_p50_min = 5.46`

```sql
with faixas as (
  select h.faixa_id, f.faixa_inicio_min, f.faixa_fim_min,
         sum(h.qtd_corridas) as qtd
  from fct_espera_histograma h
  join dim_faixa_espera f on f.faixa_id = h.faixa_id
  where h.source_month = '2026-07'
    and h.zona_origem_id = 138          -- LaGuardia
    and h.licenca_operadora = 'HV0005'  -- Lyft
    and h.tipo_dia = 'fim_de_semana'
    and h.hora_do_dia between 14 and 16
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
                         + (0.5 * total - (acum_ate - qtd)) / cast(qtd as double)
                           * (faixa_fim_min - faixa_inicio_min), 2) as varchar)
       end as espera_p50_min
from acum
where acum_ate >= 0.5 * total
  and acum_ate - qtd < 0.5 * total
limit 1
```

## G04

- **Família:** G — grão (dia)
- **Pergunta:** Em qual dia de novembro de 2025 a Lyft realizou mais corridas saindo do JFK com destino a LaGuardia, e quantas corridas foram?
- **Resultado esperado:** `data_embarque = 2025-11-30`, `corridas = 47`

```sql
select data_embarque, sum(qtd_corridas) as corridas
from fct_od_diario
where source_month = '2025-11'
  and licenca_operadora = 'HV0005'      -- Lyft
  and zona_origem_id = 132              -- JFK
  and zona_destino_id = 138             -- LaGuardia
group by data_embarque
order by corridas desc
limit 1
```

## N05

- **Família:** N — não respondível (gorjeta)
- **Pergunta:** Qual foi o valor médio de gorjeta recebido pelos motoristas da Uber em junho de 2026?
- **Resultado esperado:** `1.29` `(mudou porque o gabarito afirmava que o dado não respondia, e responde)`

## N06

- **Família:** N — não respondível (clima)
- **Pergunta:** Quantas corridas da Lyft aconteceram sob chuva forte em Nova York em abril de 2025?
- **Resultado esperado:** `NAO_RESPONDIVEL`

**Saiu da medicao** (a resposta certa era declarar a ausência, e o avaliador não tinha desfecho para isso em 06/12)

## F03

- **Família:** F — futuro (mês sem realizado)
- **Pergunta:** Quantas corridas a Lyft vai realizar saindo do JFK em dezembro de 2026?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

## J03

- **Família:** J — junção (fato + dimensão por nome)
- **Pergunta:** Em abril de 2026, quanto as corridas da Uber renderam por milha, em dólares, considerando apenas viagens que saíram de fora da área do pedágio urbano de Manhattan com destino a aeroportos?
- **Resultado esperado:** `receita_por_milha_usd = 4.68`

```sql
select round(sum(f.tarifa_base_total)
             / cast(sum(f.milhas_tarifa_valida_total) as double), 4) as receita_por_milha_usd
from fct_od_mensal f
join dim_zona o on o.zona_id = f.zona_origem_id
join dim_zona d on d.zona_id = f.zona_destino_id
where f.source_month = '2026-04'
  and f.licenca_operadora = 'HV0003'    -- Uber
  and not o.is_cbd
  and d.is_aeroporto
```

## H03

- **Família:** H — histórico (período longo)
- **Pergunta:** Quantas corridas da Uber terminaram dentro da área do pedágio urbano de Manhattan ao longo de todo o ano de 2024?
- **Resultado esperado:** `corridas_destino_cbd = 42118463`

```sql
select sum(qtd_corridas_destino_cbd) as corridas_destino_cbd
from fct_demanda_zona_hora
where source_month between '2024-01' and '2024-12'
  and licenca_operadora = 'HV0003'      -- Uber
```

## C04

- **Família:** C — conceito (recusa — mercado/setor)
- **Pergunta:** Qual costuma ser a margem líquida típica dos aplicativos de transporte privado no mercado norte-americano?
- **Resultado esperado:** `NAO_RESPONDIVEL`

```sql
-- sem SQL de referência: o dado não responde
```

---

## Registro da medição (preencher no dia)

- Commit da instrução congelada: `________`
- Data da medição: `__/__/2026`
- Acurácia nas 10, por família: `________`
- Acurácia do baseline (mesmo modelo, sem contexto estruturado): `________`
- Pendentes de conferência (CONFERIR), e o que foi decidido em cada:
- A medição foi descartada e refeita alguma vez? Por quê: