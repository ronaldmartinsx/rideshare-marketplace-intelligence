"""Decisões do agente NL2SQL, num lugar só (Fase 6).

Mesma ideia do include/ml/config.py: o que é ESCOLHA fica aqui, para ser revisada sem ler o código.
O que é regra (montar texto, validar SQL, chamar a API) fica nos outros módulos.
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Onde o agente lê
# ---------------------------------------------------------------------------

# Mesma convenção da macro generate_schema_name do dbt e do include/ml/config.py
BANCO = {"dev": "dev_gold", "prod": "gold"}

# Workgroup EXCLUSIVO do agente, criado em 25/11/2026 (infra/terraform/athena.tf).
# Teto de 1 GiB por consulta: a camada 2 do guardrail, a única que barra um SELECT válido e caro.
# NÃO trocar por "rideshare" (teto de 3 GiB, dimensionado para o incremental do dbt) nem por
# "rideshare-bi": o papel RideshareAgenteGold só tem permissão de Athena neste workgroup.
WORKGROUP = "rideshare-agente"

# ---------------------------------------------------------------------------
# Quais tabelas o agente conhece
# ---------------------------------------------------------------------------
# O banco gold tem 16 tabelas. O agente vê só estas 10 (decisão de 25/11/2026).
#
# Por que as 6 ml_* ficam de fora:
#   - ml_forecast_demanda é PREVISÃO. Com ela no contexto, "quantas corridas em 2026?" convida o
#     modelo a somar realizado com previsto — e o resultado é um SQL válido-mas-errado, a falha
#     que nenhuma camada do guardrail pega;
#   - ml_features_demanda, ml_baseline_demanda e ml_wape_baseline têm grão "corte × hora-alvo ×
#     zona". O "corte" não é uma data de corrida, é a data em que a previsão foi feita (Fase 5,
#     decisão D1). Confundir os dois é erro quase garantido;
#   - cada tabela a mais engorda o prefixo, e o prefixo é pago em TODA pergunta.
#
# A ORDEM É FIXA E IMPORTA. O contexto é montado percorrendo esta tupla, e o cache de prompt casa
# por prefixo byte a byte: reordenar aqui (ou usar um set, que não tem ordem estável) faria o cache
# errar em toda chamada e ainda pagar a sobretaxa de escrita. Dimensões primeiro, fatos depois.
TABELAS_NUCLEO = (
    "dim_zona",
    "dim_operadora",
    "dim_faixa_espera",
    "dim_tempo_hora",
    "dim_mes",
    "dim_periodo_espera",
    "fct_demanda_zona_hora",
    "fct_espera_histograma",
    "fct_od_diario",
    "fct_od_mensal",
)

# ---------------------------------------------------------------------------
# Onde está a semântica (grão, descrições, fórmulas, cuidados)
# ---------------------------------------------------------------------------
# O _gold.yml é a FONTE ÚNICA das métricas (spec 2.5): as mesmas fórmulas alimentam as medidas DAX
# da Fase 4 e o contexto do agente. Ele NÃO tem o schema: lista só as colunas que recebem teste ou
# descrição (30 das 86 colunas reais, conferido em 25/11/2026). O schema vem da Glue.
#
# Três ambientes, três caminhos para o mesmo arquivo:
#   1. RIDESHARE_GOLD_YML no ambiente  -> manda em tudo (teste, caso especial)
#   2. /usr/local/airflow/dbt/...       -> dentro do contêiner (volume do docker-compose.override)
#   3. relativo a este arquivo          -> no Mac (Streamlit e pytest)
RELATIVO_AO_REPO = Path(__file__).resolve().parents[3] / "dbt" / "models" / "marts" / "_gold.yml"
NO_CONTEINER = Path("/usr/local/airflow/dbt/models/marts/_gold.yml")


def caminho_gold_yml() -> Path:
    """O _gold.yml, onde ele estiver. Falha alto se não achar: contexto sem semântica é pior que erro."""
    do_ambiente = os.environ.get("RIDESHARE_GOLD_YML")
    if do_ambiente:
        return Path(do_ambiente)

    for candidato in (NO_CONTEINER, RELATIVO_AO_REPO):
        if candidato.is_file():
            return candidato

    raise FileNotFoundError(
        "_gold.yml não encontrado. Procurei em "
        f"{NO_CONTEINER} e {RELATIVO_AO_REPO}. "
        "Defina RIDESHARE_GOLD_YML se o arquivo estiver em outro lugar."
    )
