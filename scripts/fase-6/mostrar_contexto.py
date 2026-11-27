"""Imprime o contexto estruturado que vai no `system` do agente (Fase 6, passo 2).

POR QUE ESTE SCRIPT EXISTE
Prompt é código. O texto daqui é o que o modelo lê a cada pergunta, e é a maior parte da conta:
ele vai no prefixo, que é pago (ou cacheado) em TODA chamada. Um prompt que ninguém nunca leu é um
arquivo de configuração que ninguém nunca abriu.

Uso:
    AWS_PROFILE=rideshare-admin dbt/.venv/bin/python scripts/fase-6/mostrar_contexto.py          # prod
    AWS_PROFILE=rideshare-admin dbt/.venv/bin/python scripts/fase-6/mostrar_contexto.py dev
    ... scripts/fase-6/mostrar_contexto.py prod --resumo    # só o tamanho, sem o texto

Lê a Glue (10 chamadas get_table, de graça) e o _gold.yml. NÃO chama a API da Anthropic e NÃO
consulta o Athena: rodar isto não custa nada.
"""

from __future__ import annotations

import sys
from pathlib import Path

import boto3

# O código do agente mora em airflow/include/ (ADR 0024), importado como include.llm.*
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "airflow"))

from include.llm import config, contexto  # noqa: E402


def main() -> int:
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    ambiente = argumentos[0] if argumentos else "prod"
    so_resumo = "--resumo" in sys.argv

    if ambiente not in config.BANCO:
        print(f"ambiente inválido: {ambiente!r}. Use um de {sorted(config.BANCO)}.", file=sys.stderr)
        return 2

    texto = contexto.montar(boto3.Session().client("glue"), ambiente=ambiente)

    if not so_resumo:
        print(texto)

    bytes_ = len(texto.encode("utf-8"))
    print("-" * 70, file=sys.stderr)
    print(f"banco:     {config.BANCO[ambiente]}", file=sys.stderr)
    print(f"tabelas:   {len(config.TABELAS_NUCLEO)}", file=sys.stderr)
    print(f"caracteres:{len(texto):>8}", file=sys.stderr)
    print(f"bytes:     {bytes_:>8}", file=sys.stderr)
    # MEDIDO em 26/11/2026 pelo endpoint count_tokens: 10.782 caracteres = 5.173 tokens, ou seja
    # 2,08 caracteres por token — bem longe dos ~3,5 que eu tinha estimado. A razão é a densidade de
    # identificadores: `qtd_corridas_tarifa_valida` e `fct_demanda_zona_hora` são caros em token,
    # porque o modelo não os conhece como palavra. Texto corrido em português daria mais que isso.
    CARACTERES_POR_TOKEN = 2.08
    print(f"tokens:    ~{len(texto) / CARACTERES_POR_TOKEN:>7.0f}  (estimado pela razão MEDIDA de 2,08)", file=sys.stderr)
    print("mínimo para o cache de prompt funcionar no claude-opus-5-5: 512 tokens", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
