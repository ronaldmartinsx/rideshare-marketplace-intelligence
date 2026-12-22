#!/usr/bin/env bash
#
# Conferência COMPLETA dos testes: contêiner + Mac, e ninguém fica sem resposta.
#
# POR QUE ESTE SCRIPT EXISTE (achado em 28 e 29/11/2026)
# Os testes deste projeto se dividem em dois tipos, e cada um só pode rodar num lugar:
#
#   - REGRA   (o código faz o que promete?) roda nos dois lugares. O que importa é o
#             contêiner, porque é lá que a DAG roda: Python 3.14 do Astro Runtime.
#   - CONTRATO (o _gold.yml ainda tem as fórmulas?) roda SÓ no Mac. O `astro dev pytest`
#             COPIA a pasta airflow/ para um contêiner novo e não monta volume; a pasta dbt/
#             é irmã de airflow/ e não é copiada, então o _gold.yml real não existe lá dentro.
#
# Os testes de contrato estão marcados com @precisa_do_repo e PULAM no contêiner. O perigo não é
# o pulo: é que `18 passed, 8 skipped` parece verde. Teste que falha grita; teste que pula sussurra.
#
# Este script existe para "pulado" deixar de ser o fim da história. A regra:
#   um teste pulado no contêiner só é aceito se o MESMO teste rodou no Mac.
# Pulado nos dois lugares, ou ausente num deles, sai vermelho.
#
# Desde 14/12/2026 existe CI (.github/workflows/ci.yml, ADR 0028), e ele roda 388 testes numa máquina
# limpa, sem nuvem. O que o CI NÃO faz é rodar a regra dentro do Python 3.14 do contêiner nem carregar
# o DagBag, então esta continua sendo a cancela completa, e é ela que fecha a fase.
#
# Uso:  ./scripts/testar.sh            (exige Docker ligado)
#       ./scripts/testar.sh --so-mac   (pula o contêiner; NÃO é conferência completa)

set -euo pipefail

# Arquivos conferidos nos dois lugares. Para acrescentar um, basta somar à lista — desde que ele
# rode nas DUAS pontas. Os testes de ingestão das Fases 1 a 3 pedem `requests` e o Airflow, que o
# Mac não tem, então eles ficam fora daqui e seguem conferidos só no contêiner.
ARQUIVOS=(
    "tests/test_llm_contexto.py"
    "tests/test_llm_validador.py"
    "tests/test_llm_prompt.py"
    "tests/test_llm_athena.py"
    "tests/test_llm_agente.py"
    "tests/test_llm_perguntas_ouro.py"
    "tests/test_llm_avaliador.py"
    "tests/test_llm_resumo.py"
    "tests/test_app_guardas.py"
    "tests/test_app_tema.py"
    "tests/test_app_demo.py"
)

# As versões são as mesmas do contêiner, de propósito: parser diferente nas duas pontas seria um
# validador que aprova no Mac e barra no contêiner — ou, pior, o contrário.
PACOTES_DO_MAC=(--with pytest --with "sqlglot==30.23.0" --with "PyYAML==6.0.3")

SO_MAC=0
[[ "${1:-}" == "--so-mac" ]] && SO_MAC=1

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ/airflow"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

azul=$'\033[1;34m'; verde=$'\033[1;32m'; vermelho=$'\033[1;31m'; apaga=$'\033[0m'

# ---------------------------------------------------------------------------
# 1. Contêiner: a REGRA, no Python onde a DAG roda
# ---------------------------------------------------------------------------
if [[ $SO_MAC -eq 0 ]]; then
    if ! docker info >/dev/null 2>&1; then
        echo "${vermelho}Docker não está rodando.${apaga} Abra o Docker Desktop, ou use --so-mac" >&2
        echo "(com --so-mac a conferência NÃO é completa: a regra não é testada no Python 3.14)" >&2
        exit 2
    fi
    for arquivo in "${ARQUIVOS[@]}"; do
        echo "${azul}contêiner${apaga} $arquivo"
        # A CLI do Astro aceita UM arquivo por vez ("you can only pass one pytest file or
        # directory"), e opção do pytest vai por --args.
        astro dev pytest "$arquivo" --args "-v" 2>&1 | tee -a "$TMP/conteiner.txt" | grep -E "passed|failed|error" || true
    done
else
    echo "${azul}contêiner${apaga} pulado (--so-mac)"
    : > "$TMP/conteiner.txt"
fi

# ---------------------------------------------------------------------------
# 2. Mac: o CONTRATO, com o repositório inteiro no disco
# ---------------------------------------------------------------------------
echo "${azul}Mac${apaga} ${ARQUIVOS[*]}"
PYTHONPATH=. uv run --no-project "${PACOTES_DO_MAC[@]}" \
    pytest "${ARQUIVOS[@]}" -v 2>&1 | tee "$TMP/mac.txt" | grep -E "passed|failed|error" || true

# ---------------------------------------------------------------------------
# 3. O veredito: cruza os dois lados por identificador de teste
# ---------------------------------------------------------------------------
python3 - "$TMP/conteiner.txt" "$TMP/mac.txt" "$SO_MAC" <<'PYEOF'
import re, sys

conteiner, mac, so_mac = sys.argv[1], sys.argv[2], sys.argv[3] == "1"

# Linha do pytest -v: "tests/arq.py::test_nome PASSED [ 50%]"
LINHA = re.compile(r"^(tests/\S+::\S+)\s+(PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)")


def resultados(caminho):
    saida = {}
    with open(caminho, encoding="utf-8", errors="replace") as f:
        for linha in f:
            achado = LINHA.match(linha.strip())
            if achado:
                saida[achado.group(1)] = achado.group(2)
    return saida


no_conteiner = resultados(conteiner)
no_mac = resultados(mac)
todos = sorted(set(no_conteiner) | set(no_mac))

problemas = []

for teste in todos:
    aqui = no_conteiner.get(teste, "AUSENTE")
    la = no_mac.get(teste, "AUSENTE")

    if "FAILED" in (aqui, la) or "ERROR" in (aqui, la):
        problemas.append(("falhou", teste, aqui, la))
        continue

    # O coração do script: ninguém pode ficar sem resposta nos DOIS lugares.
    sem_resposta_no_conteiner = aqui in ("SKIPPED", "AUSENTE")
    sem_resposta_no_mac = la in ("SKIPPED", "AUSENTE")
    if sem_resposta_no_conteiner and sem_resposta_no_mac:
        problemas.append(("sem resposta em lugar nenhum", teste, aqui, la))

passaram = sum(1 for t in todos if "PASSED" in (no_conteiner.get(t), no_mac.get(t)))
pulados_cobertos = sum(
    1 for t in todos
    if no_conteiner.get(t) == "SKIPPED" and no_mac.get(t) == "PASSED"
)

print()
print("=" * 72)
print(f"{len(todos)} testes distintos | contêiner: {len(no_conteiner)} | Mac: {len(no_mac)}")
print(f"{passaram} passaram em ao menos um lugar")
print(f"{pulados_cobertos} pularam no contêiner e foram cobertos pelo Mac (testes de contrato)")

if not todos:
    print("\033[1;31mNENHUM teste foi reconhecido na saída. O formato do pytest mudou?\033[0m")
    sys.exit(3)

if problemas:
    print()
    for motivo, teste, aqui, la in problemas:
        print(f"\033[1;31m{motivo}\033[0m  {teste}  [contêiner={aqui}, Mac={la}]")
    print()
    print(f"\033[1;31mCONFERÊNCIA REPROVADA: {len(problemas)} problema(s).\033[0m")
    sys.exit(1)

if so_mac:
    print()
    print("\033[1;33mPARCIAL: o contêiner não rodou (--so-mac). A regra não foi testada no "
          "Python 3.14 do Astro Runtime.\033[0m")
    sys.exit(0)

print()
print("\033[1;32mCONFERÊNCIA COMPLETA: todo teste foi respondido em ao menos um lugar.\033[0m")
PYEOF
