# Respostas gravadas do modo demonstração

**No ar:** https://agente-rideshare.streamlit.app

Este diretório guarda o `respostas.json` que a versão pública do app serve (ADR 0026).

**Ele não é escrito à mão.** Quem o produz é uma execução real do agente:

```bash
cd /Users/ronald/Downloads/rideshare-marketplace-intelligence
aws sso login --profile rideshare-agente

uv run --no-project \
    --with "sqlglot==30.23.0" --with "PyYAML==6.0.3" \
    --with "anthropic==2.14.0" --with boto3 \
    python scripts/fase-6/perguntar.py --gravar \
      "Quantas corridas saíram do JFK em setembro de 2026?" \
      "Quais as 5 zonas com mais corridas em julho de 2026?" \
      "O que significa take rate neste projeto?" \
      "Quantas corridas foram canceladas pelos passageiros em agosto de 2026?"
```

Gasta cerca de **$0,06** e pede confirmação antes de começar. O script mostra cada resposta, o SQL
e o custo, e só então grava.

Depois de gravar, confira o conteúdo antes de empurrar: o repositório é público. O que entra ali é
resultado agregado da TLC (dado já público) e o SQL que rodou, sem identificador de execução.

Para ver a versão pública localmente:

```bash
RIDESHARE_APP_MODO=demo ./scripts/subir_app.sh
```
