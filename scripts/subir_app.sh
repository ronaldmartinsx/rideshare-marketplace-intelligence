#!/usr/bin/env bash
#
# Sobe o app Streamlit do agente (Fase 6, ADR 0010).
#
# POR QUE ESTE SCRIPT EXISTE, e não só uma linha no README: a linha tem seis versões pinadas e um
# cuidado com a sessão do SSO. Linha longa digitada à mão é linha digitada errado — e o jeito que
# ele costuma sair errado é o pior possível: funcionando com a identidade de admin, que passa por
# cima da camada 1 do guardrail sem avisar.
#
# O STREAMLIT NÃO ENTRA NO airflow/requirements.txt de propósito: ele não roda no contêiner. Pôr
# uma dependência de 36 pacotes na imagem do Airflow para um app que roda no Mac reconstruiria a
# imagem e aumentaria a superfície de conflito, sem um único uso em produção.
#
# A chave da API NÃO é exportada aqui. O `_comum.conferir_o_ambiente` lê a linha do airflow/.env
# quando o ambiente não tem a variável, com precedência para o ambiente. Em 25/11/2026 um comando
# de uma linha para manusear segredo vazou a chave no chat; a regra desde então é não dar comando
# que mexa com a chave.
set -euo pipefail

cd "$(dirname "$0")/.."

PERFIL="rideshare-agente"

if ! aws sts get-caller-identity --profile "$PERFIL" >/dev/null 2>&1; then
    echo "A sessão do SSO para o perfil '$PERFIL' não está válida."
    echo "Rode primeiro:"
    echo
    echo "    aws sso login --profile $PERFIL"
    echo
    exit 1
fi

echo "Subindo o app. Ctrl+C para parar."
echo "Cada pergunta GASTA: ~\$0,042 na primeira da sessão (escreve o cache) e ~\$0,006 nas"
echo "seguintes (leem o cache). O teto por sessão está no config.TETO_SESSAO_DOLARES."
echo

# As versões são as mesmas do contêiner onde a peça existe lá (sqlglot, PyYAML, anthropic), para o
# app e a DAG rodarem o MESMO código. O streamlit só existe no Mac.
exec uv run --no-project \
    --with "streamlit==1.50.0" \
    --with "sqlglot==30.23.0" \
    --with "PyYAML==6.0.3" \
    --with "anthropic==2.14.0" \
    --with boto3 \
    streamlit run app/agente_streamlit.py
