"""Imprime as duas consultas do resumo mensal, para conferir sem Airflow e sem gastar.

NÃO TOCA NA AWS E NÃO CHAMA A API. Ele só monta o texto do SQL, igual ao `mostrar_contexto.py`
faz com o contexto do agente. Serve para três coisas:

  1. ler a consulta antes de ela rodar em produção;
  2. colar no console do Athena e conferir os números com os olhos;
  3. comparar o take rate com a medida do Power BI (a conferência que a Fase 6 fez em 29/11/2026).

Uso:
    cd /Users/ronald/Downloads/rideshare-marketplace-intelligence
    uv run --no-project --with "PyYAML==6.0.3" \
        python scripts/fase-6/mostrar_sql_do_resumo.py 2026-09
    uv run --no-project --with "PyYAML==6.0.3" \
        python scripts/fase-6/mostrar_sql_do_resumo.py 2026-09 --ambiente dev
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "airflow"))

from include.llm import resumo  # noqa: E402


def main() -> int:
    a = argparse.ArgumentParser(description="Mostra o SQL do resumo mensal. NÃO gasta nada.")
    a.add_argument("mes", help="mês de referência, AAAA-MM (ex.: 2026-09)")
    a.add_argument("--ambiente", default="prod", choices=("prod", "dev"))
    args = a.parse_args()

    try:
        ref, anterior, passado = resumo.meses_do_recorte(args.mes)
    except resumo.MesInvalido as erro:
        sys.exit(str(erro))

    print(f"Resumo de {ref}. Comparações: {anterior} (mês anterior) e {passado} (ano passado).")
    print(f"Ambiente: {args.ambiente}. Destino do Markdown: {resumo.caminho_s3(ref)}\n")

    print("=" * 78)
    print("CONSULTA 1 — totais e variações")
    print("=" * 78)
    print(resumo.sql_totais(ref, args.ambiente))

    print("\n" + "=" * 78)
    print(f"CONSULTA 2 — as {resumo.ZONAS_NO_RANKING} zonas que mais subiram e as que mais caíram")
    print("=" * 78)
    print(resumo.sql_zonas(ref, args.ambiente))

    print("\n" + "=" * 78)
    print("A INSTRUÇÃO que vai com os números (o modelo não recebe mais nada do dado)")
    print("=" * 78)
    print(resumo.instrucao())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
