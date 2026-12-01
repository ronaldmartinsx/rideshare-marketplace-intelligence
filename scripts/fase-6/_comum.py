"""Montagem de ambiente compartilhada pelos scripts da Fase 6 que GASTAM DINHEIRO.

POR QUE ESTE MÓDULO EXISTE
O `perguntar.py` e o `avaliar.py` precisam da mesma coisa antes de gastar: a chave da API, o perfil
do agente na AWS, a identidade conferida e o contexto montado. Em 29/11/2026 isso vivia só no
`perguntar.py`; quando o segundo script apareceu, copiar era a saída óbvia e a errada.

O precedente é da Fase 5, e está escrito no `include/ml/dados.consultar`: a DAG tinha duas chamadas
próprias ao awswrangler, com a mesma opção escrita à mão nas duas, e quando a opção mudou num lugar
a outra não foi alcançada — a task morreu em produção com AccessDenied. **Opção espalhada em dois
lugares é bug esperando a vez.**

Aqui o risco é pior que uma opção: é a leitura da CHAVE. Foi exatamente aí que nasceu o bug do
`cut -d= -f2`, que corta a chave ao meio se ela tiver `=` (conferido em 30/11/2026: a chave do
projeto não tem, então funcionava por sorte). Uma cópia a mais desse código é uma chance a mais de
alguém "simplificar" errado.

Nada aqui gasta dinheiro. Tudo aqui é leitura: arquivo local, Glue e STS.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "airflow"))

from include.llm import config, contexto, prompt  # noqa: E402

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


def preparar(perfil: str, ambiente: str) -> dict:
    """Tudo que um script precisa antes de gastar: sessão, identidade, contexto e partições.

    Devolve um dicionário em vez de uma tupla de cinco, para quem chama não depender da ORDEM — a
    troca de ordem numa tupla de cinco é o tipo de erro que passa no teste e quebra na hora errada.

    Nada aqui gasta: o contexto vem da Glue (leitura) e do `_gold.yml` (arquivo local). É de
    propósito que esta função rode ANTES da confirmação de gasto: falha de graça não deve acontecer
    depois de alguém já ter autorizado o gasto.
    """
    conferir_o_ambiente(perfil)
    sessao_aws = sessao(perfil)

    print("Montando o dicionário de dados (Glue + _gold.yml)...")
    contexto_texto = contexto.montar(sessao_aws.client("glue"), ambiente)
    particoes = contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)
    # O prefixo cacheado é o bloco `system` INTEIRO: instrução + contexto. Medir só o contexto
    # mostraria um número menor que o que de fato é pago em toda chamada.
    prefixo = prompt.sistema(contexto_texto, ambiente)[0]["text"]
    print(f"  {len(contexto_texto)} caracteres de contexto, {len(particoes)} tabelas particionadas.\n")

    return {
        "sessao": sessao_aws,
        "identidade": qual_identidade(sessao_aws),
        "contexto_texto": contexto_texto,
        "particoes": particoes,
        "prefixo": prefixo,
        "cliente_athena": sessao_aws.client("athena"),
    }


# ---------------------------------------------------------------------------
# A trava de gasto
# ---------------------------------------------------------------------------
# Trancada por construção, e não por disciplina. O MOTIVO É UM INCIDENTE REAL, de 30/11/2026:
# refatorando o perguntar.py para usar este módulo, o recorte que tirava a montagem do contexto
# engoliu também o bloco da confirmação — porque eu havia reordenado o arquivo no dia anterior para
# montar ANTES de confirmar. O script passou a gastar sem perguntar, e eu só descobri depois de
# rodá-lo acreditando que um "NAO" o barraria. Gastou $0,04830 sem autorização.
#
# A lição não é "ter mais cuidado ao recortar". É a mesma do `athena.executar`, que recebe um
# `Veredito` e não uma string: quando a trava é um PASSO que se pode esquecer, um dia se esquece.
# Quando ela é um PRÉ-REQUISITO de tipo, não dá para esquecer. Aqui: não existe cliente da API sem
# confirmação, porque `cliente_da_api()` se recusa a existir antes dela.
_AUTORIZADO = False


def confirmar_gasto(
    quantas: int,
    perfil: str,
    ambiente: str,
    identidade: str,
    tamanho_do_prefixo: int,
    teto_por_pergunta: float,
    rotulo: str = "",
    pular: bool = False,
) -> None:
    """A última parada antes de gastar. Sem ela, `cliente_da_api()` levanta.

    Vem DEPOIS da montagem do contexto de propósito: montar é trabalho de graça (Glue + arquivo
    local), e falha de graça não deve acontecer depois de alguém já ter digitado SIM.

    `pular=True` é o `--sim` da linha de comando: autorização explícita de quem está no teclado,
    para rodadas repetidas. Não é o padrão, e não existe variável de ambiente que o ligue.
    """
    global _AUTORIZADO

    teto = quantas * teto_por_pergunta
    print("=" * 78)
    print("ESTE SCRIPT GASTA DINHEIRO DE VERDADE." + (f"   {rotulo}" if rotulo else ""))
    print(f"  perguntas:   {quantas}")
    print(f"  modelo:      {config.MODELO} (esforço {config.ESFORCO})")
    print(f"  perfil AWS:  {perfil}   ->  papel: {identidade}")
    print(f"  banco:       {config.BANCO[ambiente]}   workgroup: {config.WORKGROUP}")
    print(f"  prefixo:     {tamanho_do_prefixo} caracteres (o que vai cacheado em toda chamada)")
    print(f"  teto do gasto: ${teto:.2f}  (até 3 chamadas por pergunta, mais o Athena)")
    print("=" * 78)

    if pular:
        print('--sim: confirmação dispensada por quem rodou o comando.')
        _AUTORIZADO = True
        return

    if input('Digite "SIM" para continuar: ').strip() != "SIM":
        sys.exit("Cancelado. Nada foi gasto.")
    _AUTORIZADO = True


def cliente_da_api():
    """O cliente da Anthropic. Só existe depois de `confirmar_gasto`.

    Import de `anthropic` aqui dentro para o módulo ser importável sem o SDK — é o que permite
    testar o parsing e a montagem numa máquina sem ele.
    """
    if not _AUTORIZADO:
        raise RuntimeError(
            "cliente_da_api() foi chamado SEM confirmação de gasto. Chame confirmar_gasto() antes.\n"
            "Esta trava existe por causa do incidente de 30/11/2026: uma refatoração apagou o bloco "
            "da confirmação do perguntar.py e o script passou a gastar sem perguntar."
        )

    import anthropic

    return anthropic.Anthropic()  # lê a chave do ambiente; nada de chave no código
