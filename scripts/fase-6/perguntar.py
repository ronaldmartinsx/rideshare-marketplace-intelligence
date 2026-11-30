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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "airflow"))

from include.llm import agente, config, contexto, prompt  # noqa: E402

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
    return analisador.parse_args()


CAMINHO_DO_ENV = Path(__file__).resolve().parents[2] / "airflow" / ".env"


def chave_do_env(caminho: Path = CAMINHO_DO_ENV) -> str | None:
    """A ANTHROPIC_API_KEY do airflow/.env, se o arquivo existir e tiver a linha.

    POR QUE ISTO EXISTE (29/11/2026)
    O `airflow/.env` não é lido pelo shell: quem lê é o Astro, ao subir os contêineres. Então rodar
    este script exigia um `export` que copiava a chave do arquivo para o ambiente — um comando a
    mais, na mão, mexendo em segredo. Foi um comando desse tipo que vazou a chave no chat em
    25/11/2026. Menos oportunidade de manusear a chave é menos oportunidade de vazá-la.

    A precedência é a do ambiente: variável já definida MANDA, e o arquivo é só o plano B. Quem
    quer usar outra chave (ou uma conta diferente) faz `export` e este arquivo não interfere.

    Não devolve a chave para o terminal, não a imprime e não a escreve em lugar nenhum: ela só vai
    para `os.environ` deste processo, que morre quando o script termina.
    """
    if not caminho.is_file():
        return None
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.startswith("ANTHROPIC_API_KEY="):
            # split em "=" com maxsplit=1: a chave pode conter "=" e não pode ser cortada ao meio.
            valor = linha.split("=", 1)[1].strip().strip("'\"")
            return valor or None
    return None


def conferir_o_ambiente(perfil: str) -> None:
    """Para ANTES de gastar, com instrução no lugar de rastro de pilha."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        do_arquivo = chave_do_env()
        if do_arquivo:
            os.environ["ANTHROPIC_API_KEY"] = do_arquivo
            print(f"Chave da API lida de {CAMINHO_DO_ENV.name} (o ambiente não tinha).")
        else:
            sys.exit(
                "Falta a ANTHROPIC_API_KEY, e não achei a linha no airflow/.env.\n"
                f"Procurei em: {CAMINHO_DO_ENV}\n"
                "Se a chave estiver em outro lugar, exporte-a lendo do arquivo — nunca digitada,\n"
                "porque digitada ela fica no histórico do shell."
            )

    if perfil != config.PERFIL_AWS:
        print(
            f"\n  !!  ATENÇÃO: rodando com o perfil {perfil!r}, e não {config.PERFIL_AWS!r}.\n"
            "      A CAMADA 1 do guardrail (identidade só-leitura da Gold) NÃO está sendo testada.\n"
            "      O que passar aqui não prova que passaria com a identidade do agente.\n"
        )


def sessao(perfil: str):
    import boto3
    from botocore.exceptions import ProfileNotFound

    try:
        sessao = boto3.Session(profile_name=perfil)
        sessao.client("sts").get_caller_identity()  # força a credencial a ser resolvida agora
        return sessao
    except ProfileNotFound:
        sys.exit(
            f"O perfil {perfil!r} não existe no ~/.aws/config (pendência P1).\n"
            "Crie-o apontando para o permission set RideshareAgenteGold e abra a sessão:\n"
            f"  aws sso login --profile {perfil}"
        )
    except Exception as erro:  # token do SSO expirado é o caso comum aqui
        sys.exit(
            f"Não consegui usar o perfil {perfil!r}: {type(erro).__name__}: {erro}\n"
            f"Se o token do SSO expirou (TokenRetrievalError): aws sso login --profile {perfil}\n"
            "Isso NÃO é a sessão de 1 hora do papel: essa o CLI renova sozinho enquanto o token\n"
            "do SSO estiver válido. Quem obriga a abrir o navegador de novo é o token."
        )


def qual_identidade(sessao) -> str:
    """O nome do papel, SEM o ID da conta.

    O repositório é público e a saída daqui é colada no chat: o ARN inteiro traz o ID da conta.
    Mostrar só o papel responde a única pergunta que importa — qual identidade está consultando.
    """
    try:
        arn = sessao.client("sts").get_caller_identity()["Arn"]
        return arn.split("/")[1] if "/" in arn else "(indeterminado)"
    except Exception:
        return "(não consegui verificar)"


def confirmar(
    perguntas: tuple[str, ...],
    perfil: str,
    ambiente: str,
    identidade: str,
    tamanho_do_prefixo: int,
) -> None:
    """A última parada antes de gastar.

    Vem DEPOIS da montagem do contexto de propósito: montar é trabalho de graça (Glue + leitura de
    arquivo), e falha de graça não deve acontecer depois de alguém já ter digitado SIM. De quebra,
    o tamanho do prefixo aparece aqui — é o número que manda no custo de toda pergunta.
    """
    teto = len(perguntas) * TETO_POR_PERGUNTA
    print("=" * 78)
    print("ESTE SCRIPT GASTA DINHEIRO DE VERDADE.")
    print(f"  perguntas:   {len(perguntas)}")
    print(f"  modelo:      {config.MODELO} (esforço {config.ESFORCO})")
    print(f"  perfil AWS:  {perfil}   ->  papel: {identidade}")
    print(f"  banco:       {config.BANCO[ambiente]}   workgroup: {config.WORKGROUP}")
    print(f"  prefixo:     {tamanho_do_prefixo} caracteres (o que vai cacheado em toda chamada)")
    print(f"  teto do gasto: ${teto:.2f}  (até 3 chamadas por pergunta, mais a varredura do Athena)")
    print("=" * 78)
    if input('Digite "SIM" para continuar: ').strip() != "SIM":
        sys.exit("Cancelado. Nada foi gasto.")


def mostrar(numero: int, resposta: agente.Resposta, segundos: float) -> None:
    print(f"\n{'─' * 78}\n[{numero}] {resposta.pergunta}")

    if resposta.sql:
        print(f"\n  SQL ({resposta.tentativas_de_sql} tentativa(s)):")
        for linha in resposta.sql.splitlines():
            print(f"    {linha}")

    if resposta.situacao == "ok":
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

    conferir_o_ambiente(args.perfil)
    sessao_aws = sessao(args.perfil)
    identidade = qual_identidade(sessao_aws)

    # Montado UMA vez, fora do laço: é o prefixo cacheado, e remontá-lo por pergunta é exatamente
    # o jeito de fazer o cache errar em toda chamada. Tudo aqui é de graça (Glue + leitura de
    # arquivo), e vem ANTES da confirmação para que uma falha de graça não custe um SIM.
    print("Montando o dicionário de dados (Glue + _gold.yml)...")
    contexto_texto = contexto.montar(sessao_aws.client("glue"), args.ambiente)
    particoes = contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)
    print(f"  {len(contexto_texto)} caracteres, {len(particoes)} tabelas.\n")

    # O prefixo cacheado é o bloco `system` INTEIRO: instrução + contexto. Medir só o contexto
    # mostraria um número menor que o que de fato é pago em toda chamada.
    prefixo = prompt.sistema(contexto_texto, args.ambiente)[0]["text"]

    if not args.sim:
        confirmar(perguntas, args.perfil, args.ambiente, identidade, len(prefixo))

    import anthropic

    cliente_api = anthropic.Anthropic()  # lê a chave do ambiente; nada de chave no código
    cliente_athena = sessao_aws.client("athena")

    respostas: list[agente.Resposta] = []
    for numero, pergunta in enumerate(perguntas, start=1):
        inicio = time.time()
        try:
            resposta = agente.perguntar(
                pergunta=pergunta,
                cliente_api=cliente_api,
                cliente_athena=cliente_athena,
                contexto_texto=contexto_texto,
                particoes=particoes,
                ambiente=args.ambiente,
            )
        except agente.RespostaInutilizavel as erro:
            print(f"\n[{numero}] {pergunta}\n  CHAMADA INUTILIZAVEL: {erro}")
            continue
        respostas.append(resposta)
        mostrar(numero, resposta, time.time() - inicio)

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
    for situacao in ("ok", "nao_respondivel", "barrado", "erro_no_athena"):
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
