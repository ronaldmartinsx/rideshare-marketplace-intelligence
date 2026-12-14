"""Assets: os dados que as DAGs produzem e dos quais outras DAGs dependem (Aula 5).

Ficam num arquivo comum para uma DAG não precisar importar o arquivo de outra DAG.
A URI é só um nome: o Airflow não confere o S3, confia na task que declara o Asset em outlets.
"""

from airflow.sdk import Asset

from include.ingestao.bronze import BUCKET_LAKE

# Produzido pela tlc_ingest; dispara a weather_ingest e a dbt_build
BRONZE_TLC = Asset(f"s3://{BUCKET_LAKE}/bronze/tlc_hvfhv")

# Produzido pela weather_ingest; dispara a dbt_build
BRONZE_CLIMA = Asset(f"s3://{BUCKET_LAKE}/bronze/open_meteo")

# Produzido pela dbt_build quando algum mês da Gold de produção foi reconstruído;
# dispara a ml_forecast (Fase 5)
GOLD_DEMANDA = Asset(f"s3://{BUCKET_LAKE}/gold/fct_demanda_zona_hora")

# Produzido pela ml_forecast quando a previsão do mês foi gravada e conferida; dispara a
# llm_monthly_summary (Fase 6). A Seção 7 da spec já definia esse gatilho ("Após ml_forecast"); o
# Asset faltava, porque a ml_forecast era a última DAG da cadeia até aqui.
#
# O resumo NÃO lê a previsão: ele fala do realizado. A dependência existe para o resumo sair depois
# que o mês inteiro foi processado, e para as duas DAGs que gastam não rodarem ao mesmo tempo.
GOLD_PREVISAO = Asset(f"s3://{BUCKET_LAKE}/gold/ml_forecast_demanda")
