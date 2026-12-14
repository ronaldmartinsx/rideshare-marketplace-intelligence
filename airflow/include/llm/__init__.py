"""Agente NL2SQL sobre a Gold e o resumo mensal (Fase 6).

Mora em airflow/include/ pelo mesmo motivo do include.ml (ADR 0022): é daqui que as DAGs importam.
A diferença desta fase é que há DOIS consumidores — o app Streamlit (no Mac) e a DAG
llm_monthly_summary (no contêiner) —, então NADA aqui importa `airflow`. Ver ADR 0024.
"""
