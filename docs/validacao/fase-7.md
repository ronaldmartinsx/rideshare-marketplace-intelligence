# Validação — Fase 7 (acabamento de portfólio)

Evidências medidas durante a fase. Mesma regra da Fase 6: não estimar o que dá para medir.

---

## 1. O CI, medido antes de existir

Antes de escrever o `.github/workflows/ci.yml`, a pergunta era quanto da suíte roda numa máquina
limpa, sem sessão SSO, sem credencial da AWS e sem Docker.

| medição | 14/12/2026 |
|---|---|
| testes que passam fora do contêiner | **388**, com seis pacotes instalados (`pytest`, `sqlglot`, `PyYAML`, `pyarrow`, `requests`, `boto3`) |
| tempo | menos de 5 segundos nas duas versões de Python |
| Pythons conferidos | 3.13 (Mac e ambiente do dbt) e 3.14 (imagem do Astro) |
| testes que **não** rodam | 4, os de `airflow/tests/dags/`, que carregam o `DagBag` |

Por que só 4 ficam de fora: o Cosmos usa `LoadMode.DBT_LS`, ou seja, ele roda `dbt ls` no momento de
montar a DAG, e isso exige Airflow, Cosmos e o projeto dbt no mesmo lugar.

**O detalhe que fazia tudo falhar antes:** `PYTHONPATH=.` a partir de `airflow/`. Sem ele,
`No module named 'include'`, porque o caminho que o contêiner tem por construção não existe numa
máquina limpa.

Confirmado no runner do GitHub em 15/12/2026, não só no Mac: `388 passed in 2.66s` em Python 3.14.

## 2. O lint, medido antes de ligar

Primeiro `ruff check .` num repositório de 7 fases: **13 achados**, nenhum grave.

| achado | quantos | desfecho |
|---|---|---|
| `F401` import que sobrou | 3 | apagados |
| `E741` variável `l` em compreensão | 9 | renomeadas para `linha` |
| `E402` import fora do topo | 1 | mantido, com `# noqa: E402` ao lado, porque os `sys.path.insert` precisam vir antes |

## 3. O slim CI roda sem nuvem

Medido em 15/12/2026, com `AWS_PROFILE=perfil-falso` para provar que não há conexão:

| comando | resultado |
|---|---|
| `dbt parse --target prod` | manifesto completo: 18 models, 109 testes, 4 seeds, schemas `silver` e `gold` |
| `dbt ls --select state:modified --state estado` (nada mudou) | `No nodes selected`, saída 0 |
| idem, com uma linha a mais no `dim_mes.sql` | o model e os 3 testes que dependem dele |
| idem, com `dim_operadora.sql` | o model e os 6 testes que dependem dele |

É o que derrubou a premissa do [ADR 0028](../adr/0028-ci-sem-nuvem-no-github-actions.md): `parse` e
`ls` leem arquivo, não catálogo, então o estado de referência pode morar no Git.

## 4. A conferência que a Fase 6 deixou em aberto: previsão × realizado de outubro/2026

A Seção 18 da [validação da Fase 6](fase-6.md) registrou que a previsão de produção para 2026-10 era
22.156.449 e o realizado 22.708.797, e marcou a comparação como **não verificada**, porque os dois
números vinham de tabelas com grão diferente.

**Medido em 15/12/2026**, com o perfil `rideshare-agente` (somente leitura na Gold), juntando as duas
tabelas pelas chaves, o que torna o recorte idêntico por construção:

```sql
WITH real_hora_zona AS (
    SELECT hora_embarque, zona_origem_id, sum(qtd_corridas) AS corridas
    FROM gold.fct_demanda_zona_hora
    WHERE source_month = '2026-10'
    GROUP BY 1, 2
),
previsao AS (
    SELECT hora_alvo, zona_id, previsao
    FROM gold.ml_forecast_demanda
    WHERE tipo_rodada = 'producao' AND mes_alvo = '2026-10'
      AND execucao = '20261120T024657Z'
)
SELECT count(*) AS pares,
       round(sum(f.previsao)) AS previsto,
       sum(coalesce(r.corridas, 0)) AS realizado,
       round(100.0 * (sum(f.previsao) / sum(coalesce(r.corridas, 0)) - 1), 2) AS erro_pct
FROM previsao f
LEFT JOIN real_hora_zona r
       ON r.hora_embarque = f.hora_alvo AND r.zona_origem_id = f.zona_id
```

| pares | previsto | realizado | erro | erro % |
|---|---|---|---|---|
| 194.928 | 22.156.449 | 22.707.212 | −550.763 | **−2,43%** |

**A previsão ficou 2,43% abaixo do realizado**, e agora isso é comparação legítima: 262 zonas × 744
horas dos dois lados, pelas mesmas chaves. O corte do modelo foi o fim de setembro, então o mês
inteiro era futuro quando o número foi gerado.

**A divergência de "cerca de mil corridas" tem explicação, e não era coluna:** o total da cidade em
outubro é 22.708.797 e o recorte do modelo soma 22.707.212. Os **1.585** de diferença são corridas em
hora × zona que o modelo não cobre, o que inclui as zonas desconhecidas (264 e 265).

### 4.1 Duas armadilhas achadas na medição

**1. A `ml_forecast_demanda` tem duas execuções de produção para o mesmo mês.**

| execução | versão do modelo | linhas | previsto |
|---|---|---|---|
| `20261116T233529Z` | `prod__producao__corte2026-09__20261116T233527` | 194.928 | 22.156.449 |
| `20261120T024657Z` | `prod__producao__corte2026-09__20261120T024647` | 194.928 | 22.156.449 |

Somar a tabela sem filtrar `execucao` devolve **44.312.898**, o dobro. Foi exatamente o que aconteceu
na primeira consulta desta medição. As medidas do Power BI filtram e acertam; o risco é para consulta
nova, inclusive a que o agente escreve sozinho.

**2. 7.049 dos 194.928 pares não têm linha no fato de outubro.** Não é dado faltando: é hora × zona
sem corrida nenhuma. A soma honesta usa `coalesce(corridas, 0)`. Com `JOIN` em vez de `LEFT JOIN`, o
realizado sai menor e o modelo parece melhor do que é.

## 5. A base, hoje

| | |
|---|---|
| janela | 2024-01 a 2026-10, **34 meses** |
| corridas | **694.857.500** |
| média por mês | 20.436.985 |
| mês mais cheio | 2026-10, com 22.708.797 |

O README dizia "672 milhões", que era a foto da Fase 4, fechada em agosto/2026.

## 6. Custo desta medição

Cinco consultas no Athena, todas agregadas, nenhuma passando de 4,4 MB varridos. **US$ 0,000067 no
total**, com o teto de 1 GiB por consulta do workgroup do agente valendo o tempo inteiro.
