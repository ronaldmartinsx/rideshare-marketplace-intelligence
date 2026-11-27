"""Mede uma chamada de verdade à API: tokens de entrada, de saída e o cache (Fase 6, passo 2).

POR QUE ESTE SCRIPT EXISTE
`count_tokens` mede só o que VAI. O que VOLTA custa 5x mais por token e não existe até o modelo
escrever. Então o custo por pergunta não pode ser calculado: tem de ser medido.

E mede o cache de verdade. A regra da aula 1: cache que não acerta não dá erro, só fatura mais alto.
A única prova é `usage.cache_read_input_tokens` maior que zero na segunda chamada. Este script faz
DUAS chamadas com o mesmo prefixo justamente para que a segunda prove a primeira.

ATENÇÃO: este script GASTA DINHEIRO. Duas chamadas ao claude-opus-5-5, ~$0,04 na medição de
26/11/2026. Não roda em teste e não roda em CI.

Uso:
    export ANTHROPIC_API_KEY=$(grep '^ANTHROPIC_API_KEY=' airflow/.env | cut -d= -f2-)
    AWS_PROFILE=rideshare-admin <venv>/bin/python scripts/fase-6/medir_chamada.py
    ... medir_chamada.py "sua pergunta aqui"
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import anthropic
import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "airflow"))

from include.llm import contexto  # noqa: E402

MODELO = "claude-opus-5-5"

# Preços por milhão de tokens, conferidos na referência oficial em 25/11/2026.
# A escrita de cache é 1,25x a entrada, com validade de 5 minutos (2x se fosse 1 hora).
PRECO = {"entrada": 4.00, "escrita_cache": 5.00, "leitura_cache": 0.20, "saida": 20.00}

PERGUNTA_PADRAO = "Qual foi o take rate em setembro de 2026?"

INSTRUCAO = (
    "Voce traduz perguntas em portugues para SQL do Amazon Athena (engine Trino) sobre o banco "
    "`gold` descrito abaixo. Responda APENAS com o SQL, sem explicacao e sem bloco de codigo. "
    "Use as formulas das metricas exatamente como definidas, e respeite os avisos de CUIDADO."
)


def custo(uso) -> float:
    return (
        uso.input_tokens * PRECO["entrada"]
        + uso.cache_creation_input_tokens * PRECO["escrita_cache"]
        + uso.cache_read_input_tokens * PRECO["leitura_cache"]
        + uso.output_tokens * PRECO["saida"]
    ) / 1_000_000


def chamar(cliente: anthropic.Anthropic, sistema: str, pergunta: str, rotulo: str):
    inicio = time.time()
    resposta = cliente.messages.create(
        model=MODELO,
        max_tokens=8192,
        # `medium` é o padrão do claude-opus-5-5. Fixado de propósito: deixar explícito o que está
        # em uso, e trocar o nível muda a cache dos `messages` — então é decisão, não detalhe.
        output_config={"effort": "medium"},
        # O breakpoint vai no FIM do bloco fixo. A pergunta fica DEPOIS dele, fora do prefixo:
        # é o que permite trocar de pergunta sem reescrever o cache.
        system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": pergunta}],
    )
    u = resposta.usage
    print(f"--- {rotulo}  ({time.time() - inicio:.1f}s, stop_reason={resposta.stop_reason})")
    print(f"  input_tokens (nao cacheado):   {u.input_tokens:>6}")
    print(f"  cache_creation_input_tokens:   {u.cache_creation_input_tokens:>6}")
    print(f"  cache_read_input_tokens:       {u.cache_read_input_tokens:>6}")
    print(f"  output_tokens (inclui o raciocinio): {u.output_tokens:>6}")
    # input_tokens e so o RESTO nao cacheado: o tamanho real da entrada e a soma dos tres.
    print(f"  SOMA da entrada:               {u.input_tokens + u.cache_creation_input_tokens + u.cache_read_input_tokens:>6}")
    print(f"  custo:                        ${custo(u):.5f}")
    return resposta


def main() -> int:
    pergunta = sys.argv[1] if len(sys.argv) > 1 else PERGUNTA_PADRAO
    sistema = INSTRUCAO + "\n\n" + contexto.montar(boto3.Session().client("glue"))
    cliente = anthropic.Anthropic()  # le ANTHROPIC_API_KEY do ambiente; nada de chave no codigo

    print(f"pergunta: {pergunta}\n")
    primeira = chamar(cliente, sistema, pergunta, "CHAMADA 1 (cache frio: escreve)")
    print()
    segunda = chamar(cliente, sistema, pergunta, "CHAMADA 2 (mesmo prefixo: deve LER)")

    print("\n=== SQL da chamada 1 ===")
    for bloco in primeira.content:
        if bloco.type == "text":
            print(bloco.text)

    total = custo(primeira.usage) + custo(segunda.usage)
    print(f"\n=== total das 2 chamadas: ${total:.5f} ===")

    if segunda.usage.cache_read_input_tokens == 0:
        print("\nATENCAO: a 2a chamada NAO leu o cache. O prefixo mudou entre as duas.")
        return 1
    print(f"cache CONFIRMADO: a 2a leu {segunda.usage.cache_read_input_tokens} tokens do cache.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
