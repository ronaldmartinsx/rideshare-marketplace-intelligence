"""Pergunta de verdade: roda o agente ponta a ponta e MEDE o custo por pergunta (Fase 6, passo 4).

ATENÇÃO: ESTE SCRIPT GASTA DINHEIRO. Duas ou três chamadas ao claude-opus-5-5 por pergunta, mais a
varredura do Athena. Não roda em teste, não roda em CI, não roda em DAG. Ele pede confirmação antes
de começar e mostra o teto do que pode gastar.

POR QUE ELE EXISTE, se o laço já tem 28 testes
Os testes provam o FORMATO: quantas chamadas, qual mensagem, que o `system` sai idêntico. Nenhum
deles prova que a API aceita esse formato, que o papel `RideshareAgenteGold` consegue ler a Gold, ou
quanto custa uma pergunta. Essas três coisas não se calculam — se medem. A aula desta fase, repetida:
NÃO ESTIMAR O QUE DÁ PARA MEDIR.

O QUE ELE MEDE, E POR QUE CADA NÚMERO IMPORTA

| número                     | o que ele prova                                                |
|----------------------------|----------------------------------------------------------------|
| cache_read > 0 na 2a       | o prefixo saiu idêntico: a fronteira do cache está no lugar     |
| custo da 1a × das outras   | o tamanho real da economia do cache (esperado: ~25x)            |
| MB varridos por pergunta   | se o filtro de partição está mesmo cortando (camada 3 agindo)   |
| chamadas por pergunta      | 2 no caminho feliz, 3 quando o validador barrou uma vez         |
| custo médio por pergunta   | o número que entra no relatório da fase, no lugar da estimativa |

ANTES DE RODAR (as duas pendências de 29/11/2026)
  P1. perfil do agente no ~/.aws/config e sessão aberta:
        aws sso login --profile rideshare-agente
      Sem isso o script para e explica. Rodar como `rideshare-admin` FUNCIONA e é pior que não
      rodar: a camada 1 do guardrail não estaria sendo testada, e o resultado diria "passou" sobre
      uma trava desligada.
  P2. nada a fazer: o script lê a chave do `airflow/.env` sozinho quando ela não está no ambiente.
      Uma variável já exportada tem precedência, para dar para usar outra chave quando quiser.

USO (o `python3` do sistema não serve: faltam sqlglot, boto3 e anthropic)
As versões são as MESMAS do contêiner, de propósito — um parser diferente aqui seria um validador
que aprova no Mac e barra em produção. É o mesmo ambiente efêmero que o scripts/testar.sh usa:

    cd /Users/ronald/Downloads/rideshare-marketplace-intelligence

    uv run --no-project \\
        --with "sqlglot==30.23.0" --with "PyYAML==6.0.3" \\
        --with "anthropic==2.14.0" --with boto3 \\
        python scripts/fase-6/perguntar.py

Com pergunta própria, no fim do comando:
        ... python scripts/fase-6/perguntar.py "Qual foi o take rate em setembro de 2026?"
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _comum  # noqa: E402

from include.llm import agente, config  # noqa: E402

# A montagem de ambiente (chave, perfil, identidade, contexto) mora no _comum.py, compartilhada
# com o avaliar.py. Copiada em dois lugares, a leitura da CHAVE seria duas chances de alguém
# "simplificar" errado — foi exatamente ali que nasceu o bug do `cut -d= -f2`.

# A primeira é a MESMA pergunta da medição de 26/11/2026, de propósito: é o único jeito de comparar
# o custo de hoje com o de antes do guardrail. A segunda é diferente para provar o cache — se o
# prefixo estiver certo, ela lê o cache que a primeira escreveu.
PERGUNTAS_PADRAO = (
    "Qual foi o take rate em setembro de 2026?",
    "Quantas corridas houve em agosto de 2026?",
)

# Teto de gasto por pergunta, para a confirmação poder mostrar um número honesto antes de começar.
# 3 chamadas (pior caso da decisão D2), com escrita de cache e resultado grande voltando.
TETO_POR_PERGUNTA = 0.12


def argumentos() -> argparse.Namespace:
    analisador = argparse.ArgumentParser(description="Roda o agente NL2SQL de verdade. GASTA DINHEIRO.")
    analisador.add_argument("perguntas", nargs="*", help="uma ou mais perguntas; vazio usa as padrão")
    analisador.add_argument("--perfil", default=config.PERFIL_AWS, help=f"perfil AWS (padrão: {config.PERFIL_AWS})")
    analisador.add_argument(
        "--ambiente",
        default="prod",
        choices=("prod", "dev"),
        help="prod lê o banco gold. O papel do agente SÓ alcança o gold: dev exige perfil de admin",
    )
    analisador.add_argument("--sim", action="store_true", help="pula a confirmação de gasto")
    analisador.add_argument(
        "--gravar",
        action="store_true",
        help=(
            "grava as respostas em app/demo/respostas.json, para o modo demonstração do app "
            "(ADR 0026). Só grava o que o agente respondeu de verdade."
        ),
    )
    return analisador.parse_args()


def mostrar(numero: int, resposta: agente.Resposta, segundos: float) -> None:
    print(f"\n{'─' * 78}\n[{numero}] {resposta.pergunta}")

    if resposta.sql:
        print(f"\n  SQL ({resposta.tentativas_de_sql} tentativa(s)):")
        for linha in resposta.sql.splitlines():
            print(f"    {linha}")

    if resposta.situacao == "conceito":
        # TAREFA 3: respondeu pelo dicionário, sem SQL e sem Athena. Mostrado como RESPOSTA e não
        # como falha, porque é resposta — a linha do Athena é que não existe aqui.
        print(f"\n  RESPOSTA (conceito, sem consultar o dado): {resposta.texto}")
    elif resposta.situacao == "ok":
        print(f"\n  RESPOSTA: {resposta.texto}")
        assert resposta.resultado is not None
        print(
            f"\n  Athena: {len(resposta.resultado)} linha(s), "
            f"{resposta.resultado.megabytes_varridos:.1f} MB varridos, "
            f"{resposta.resultado.milissegundos / 1000:.1f}s"
            + ("  [RESULTADO CORTADO pelo teto de linhas]" if resposta.resultado.truncado else "")
        )
    else:
        print(f"\n  {resposta.situacao.upper()}: {resposta.texto or resposta.motivo}")

    g = resposta.gasto
    print(
        f"\n  API: {g.chamadas} chamada(s) em {segundos:.1f}s\n"
        f"    entrada nao cacheada: {g.entrada:>7}\n"
        f"    escrita de cache:     {g.escrita_cache:>7}   (1,25x a entrada)\n"
        f"    LEITURA de cache:     {g.leitura_cache:>7}   (1/20 da entrada)\n"
        f"    saida:                {g.saida:>7}   (inclui o raciocinio, que nao aparece no texto)\n"
        f"    entrada de verdade:   {g.tokens_de_entrada:>7}   (a soma das tres de cima)\n"
        f"    custo: ${g.dolares:.5f}"
    )


def main() -> int:
    args = argumentos()
    perguntas = tuple(args.perguntas) or PERGUNTAS_PADRAO

    estado = _comum.preparar(args.perfil, args.ambiente)

    _comum.confirmar_gasto(
        quantas=len(perguntas),
        perfil=args.perfil,
        ambiente=args.ambiente,
        identidade=estado["identidade"],
        tamanho_do_prefixo=len(estado["prefixo"]),
        teto_por_pergunta=TETO_POR_PERGUNTA,
        pular=args.sim,
    )

    cliente_api = _comum.cliente_da_api()

    respostas: list[agente.Resposta] = []
    for numero, pergunta in enumerate(perguntas, start=1):
        inicio = time.time()
        try:
            resposta = agente.perguntar(
                pergunta=pergunta,
                cliente_api=cliente_api,
                cliente_athena=estado['cliente_athena'],
                contexto_texto=estado['contexto_texto'],
                particoes=estado['particoes'],
                ambiente=args.ambiente,
            )
        except agente.RespostaInutilizavel as erro:
            print(f"\n[{numero}] {pergunta}\n  CHAMADA INUTILIZAVEL: {erro}")
            continue
        respostas.append(resposta)
        mostrar(numero, resposta, time.time() - inicio)

    if args.gravar:
        # A GRAVAÇÃO VEM DEPOIS DE TUDO TER RODADO, e só com o que rodou. É aqui que o modo
        # demonstração do app (ADR 0026) ganha o conteúdo dele: nada é escrito à mão, nada é
        # editado depois. Pergunta que falhou não entra, porque `respostas` só tem as que
        # chegaram ao fim.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
        import demo  # noqa: E402  (fica aqui dentro: o script normal não precisa dele)

        caminho = demo.gravar(respostas)
        print(f"\n  {len(respostas)} resposta(s) gravada(s) em {caminho}")
        print("  Confira o conteúdo antes de empurrar: o repositório é público.")

    return fechar_a_conta(respostas)


def fechar_a_conta(respostas: list[agente.Resposta]) -> int:
    if not respostas:
        print("\nNenhuma pergunta chegou ao fim. Nada a medir.")
        return 1

    total = sum((r.gasto for r in respostas), agente.Gasto())
    bytes_totais = sum(r.bytes_varridos for r in respostas)

    print(f"\n{'=' * 78}\nFECHAMENTO DE {len(respostas)} PERGUNTA(S)")
    print(f"  chamadas a API:     {total.chamadas}")
    print(f"  custo total:        ${total.dolares:.5f}")
    print(f"  custo por pergunta: ${total.dolares / len(respostas):.5f}   <- o numero da fase")
    print(f"  Athena:             {bytes_totais / (1024 * 1024):.1f} MB varridos no total")
    for situacao in ("ok", "conceito", "nao_respondivel", "barrado", "erro_no_athena"):
        quantas = sum(1 for r in respostas if r.situacao == situacao)
        if quantas:
            print(f"  {situacao:>16}: {quantas}")

    # O VEREDITO DO CACHE. Da segunda pergunta em diante, leitura de cache igual a zero significa
    # que o prefixo mudou — e aí a economia de 25x não está acontecendo, sem nenhum erro aparecer.
    sem_cache = [i for i, r in enumerate(respostas[1:], start=2) if r.gasto.leitura_cache == 0]
    if sem_cache:
        print(
            f"\n  !!  As perguntas {sem_cache} NAO leram o cache.\n"
            "      Causas, em ordem de probabilidade: (1) passaram mais de 5 minutos desde a\n"
            "      escrita (a validade e renovada a cada leitura, mas expira no silencio);\n"
            "      (2) algum byte do `system` mudou entre as chamadas."
        )
        return 1

    if len(respostas) > 1:
        print(f"\n  cache CONFIRMADO: a 2a pergunta leu {respostas[1].gasto.leitura_cache} tokens do cache.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
