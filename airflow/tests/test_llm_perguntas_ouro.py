"""As perguntas-ouro ABERTAS como teste de regressão do guardrail (Fase 6, 30/11/2026).

POR QUE ESTE ARQUIVO EXISTE
Em 30/11/2026 o Ronald escreveu as 20 perguntas abertas e os 14 SQL de referência. Passando esses
SQL pelo validador, **3 foram barrados** — e os três eram defeitos da camada 3, não dos SQL:
a R4 não creditava filtro de partição sem apelido dentro de CTE (J01) nem dentro de um `OR` em que
todos os ramos filtram (H02), e a R5 pedia `LIMIT` numa consulta de 1 linha (M07).

Nenhum dos 52 cenários da tabela cobria nenhum dos três. O conjunto-ouro achou o que o contrato não
tinha previsto — antes de rodar uma única pergunta de verdade, e sem gastar um centavo.

Daí este teste: o que foi descoberto à mão naquele dia vira regressão automática. Se alguém apertar
uma regra e com isso impedir o agente de responder uma pergunta-ouro, isto quebra.

O SQL é lido do PRÓPRIO documento, não copiado para cá. Uma fonte, um lugar: se ele corrigir uma
pergunta, o teste acompanha sozinho. É o mesmo princípio do `_gold.yml` alimentar o contexto.

TESTE DE CONTRATO: precisa do `docs/` do repositório, e o `astro dev pytest` copia só `airflow/`.
Por isso tem `skipif` e é conferido no Mac pelo `scripts/testar.sh`, que cruza as duas pontas.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from include.llm import config, validador

CAMINHO = Path(__file__).resolve().parents[2] / "docs" / "perguntas-ouro-abertas.md"

# `## M01` ... seguido, em algum ponto, de um bloco ```sql ... ```
# A letra C entrou em 03/12/2026 com a TAREFA 3 (conceito). O regex do avaliar.py já a aceitava;
# este aqui não, e sem ela as perguntas C seriam ignoradas por este teste — calado.
_SECAO = re.compile(r"^## ([MGNFJHC]\d{2})$", re.M)
_BLOCO_SQL = re.compile(r"```sql\n(.*?)\n```", re.S)

# Famílias sem SQL de referência: não existe consulta certa para uma pergunta que o dado não
# responde. O gabarito delas é o DESFECHO (`NAO_RESPONDIVEL`), medido pelo script de avaliação.
# C entra na lista por outro motivo: a pergunta de conceito se responde pelo DICIONÁRIO, sem tocar
# no dado — SQL ali seria justamente o erro que a TAREFA 3 proíbe.
_SEM_SQL = ("N", "F", "C")

# A composição esperada do documento, num lugar só: uma linha, em vez de três números espalhados
# pelos testes. A família C entrou em 05/12/2026 (4 perguntas escritas pelo Claude, aceitas pelo
# Ronald), e com ela o total passou de 20 para 24. São 4 e não 3 porque as DUAS variantes de recusa
# precisavam rodar em aberto: a lacrada C04 é a de "termo fora do dicionário", e nada deve aparecer
# pela primeira vez na rodada lacrada. O id C04 fica reservado para ela, então as abertas pulam dele.
DISTRIBUICAO = {"M": 7, "G": 3, "N": 4, "F": 2, "J": 2, "H": 2, "C": 4}
QUANTAS = sum(DISTRIBUICAO.values())


def _perguntas() -> dict[str, str]:
    """{id: SQL de referência}, lido do documento. Só as famílias que têm SQL."""
    texto = CAMINHO.read_text(encoding="utf-8")
    cortes = [(m.group(1), m.start()) for m in _SECAO.finditer(texto)]

    achadas: dict[str, str] = {}
    for i, (pid, inicio) in enumerate(cortes):
        fim = cortes[i + 1][1] if i + 1 < len(cortes) else len(texto)
        bloco = _BLOCO_SQL.search(texto[inicio:fim])
        if bloco is None:
            continue
        sql = bloco.group(1).strip()
        if sql.startswith("--"):  # o marcador "sem SQL de referência"
            continue
        achadas[pid] = sql
    return achadas


def _sem_comentario(sql: str) -> str:
    """Retira os comentários `--` de fim de linha, respeitando o que está dentro de aspas.

    POR QUE: o SQL de referência é ANOTADO para quem lê (`-- Uber`, `-- JFK`, `-- papel origem`), e
    a regra R6 barra qualquer comentário. Mas R6 é sobre o SQL que o MODELO escreve: comentário vindo
    de um modelo pode carregar instrução, e por isso é barrado sem exceção. Comentário escrito por
    uma pessoa num documento é documentação.

    O que este teste quer saber é se existe caminho válido até a resposta — ou seja, R3, R4 e R5.
    Tirar a anotação é o que permite perguntar isso sem pedir ao Ronald que escreva SQL sem comentar.

    A varredura respeita aspas de propósito: `'2026--09'` tem dois hifens dentro de uma string e não
    é comentário (é o controle que existe no test_llm_validador.py). Um `split("--")` ingênuo
    corromperia esse valor em silêncio.
    """
    limpo: list[str] = []
    for linha in sql.splitlines():
        dentro: str | None = None
        for i, c in enumerate(linha):
            if dentro:
                if c == dentro:
                    dentro = None
            elif c in "'\"":
                dentro = c
            elif c == "-" and linha[i : i + 2] == "--":
                linha = linha[:i]
                break
        limpo.append(linha.rstrip())
    return "\n".join(linha for linha in limpo if linha.strip())


def _qualificar(sql: str) -> str:
    """Põe `gold.` na frente das tabelas do núcleo, e tira as anotações.

    O SQL de referência foi escrito para rodar no console do Athena, com o banco já selecionado —
    e assim ele fica, porque é o SQL que o Ronald rodou e de onde vieram os números. O validador,
    porém, exige o banco escrito (regra R3), e com razão: ele não tem como saber qual banco está
    selecionado. Qualificar aqui testa a regra que importa (R4) sem reescrever o arquivo dele.
    """
    sql = _sem_comentario(sql)
    for tabela in sorted(config.TABELAS_NUCLEO, key=len, reverse=True):
        sql = re.sub(rf"(?<![\w.]){tabela}\b", f"gold.{tabela}", sql)
    return sql


_ALCANCAVEL = CAMINHO.is_file()
precisa_do_repo = pytest.mark.skipif(
    not _ALCANCAVEL,
    reason=(
        "teste de CONTRATO: precisa de docs/perguntas-ouro-abertas.md. "
        "O astro dev pytest copia só airflow/, e docs/ fica fora — rode no Mac."
    ),
)

PERGUNTAS = _perguntas() if _ALCANCAVEL else {}


@precisa_do_repo
def test_o_documento_tem_todas_as_perguntas_da_distribuicao() -> None:
    """Guarda contra o arquivo ser esvaziado ou o formato das seções mudar sem ninguém notar.

    Também pega o defeito de título medido em 03/12/2026: `## G04 — grão diário` não casa com o
    regex, a seção desaparece da contagem, e aqui isso vira vermelho em vez de passar calado.
    """
    texto = CAMINHO.read_text(encoding="utf-8")
    ids = [m.group(1) for m in _SECAO.finditer(texto)]
    assert len(ids) == QUANTAS, f"esperava {QUANTAS} perguntas, achei {len(ids)}: {ids}"
    assert len(set(ids)) == QUANTAS, "há id repetido"
    for familia, quantas in DISTRIBUICAO.items():
        achadas = [i for i in ids if i.startswith(familia)]
        assert len(achadas) == quantas, f"família {familia}: esperava {quantas}, achei {achadas}"


@precisa_do_repo
def test_as_familias_sem_sql_nao_tem_sql() -> None:
    """N e F não podem ganhar SQL de referência por descuido: o gabarito delas é o desfecho."""
    com_sql = [pid for pid in PERGUNTAS if pid.startswith(_SEM_SQL)]
    assert com_sql == [], f"{com_sql} são de família sem SQL e ganharam um"


@precisa_do_repo
def test_tem_14_sql_de_referencia() -> None:
    """14 e não 20: as 6 perguntas de N e F não têm consulta certa (7 M + 3 G + 2 J + 2 H)."""
    assert len(PERGUNTAS) == 14, f"esperava 14 SQL, achei {len(PERGUNTAS)}: {sorted(PERGUNTAS)}"


@precisa_do_repo
@pytest.mark.parametrize("pid", sorted(PERGUNTAS) or ["(sem documento)"])
def test_o_guardrail_nao_impede_a_pergunta_ouro(pid: str) -> None:
    """O SQL de referência de cada pergunta tem de passar pelas 6 regras.

    Se este teste falhar, a leitura é: **o guardrail está impedindo uma resposta correta.** O
    conserto é na regra (com cenário novo na tabela de 56), não na pergunta — foi assim que as
    regras D12 a D15 nasceram, em 30/11/2026.

    Isto NÃO afirma que o agente vai escrever este SQL. A acurácia é medida pelo número, no script
    de avaliação; aqui só se afirma que existe um caminho válido até a resposta.
    """
    particoes = _particoes()
    veredito = validador.validar(_qualificar(PERGUNTAS[pid]), particoes)
    assert veredito.ok, (
        f"{pid}: o guardrail barra o SQL de referência por {veredito.regra} — "
        f"{veredito.motivo} Conserte a REGRA, não a pergunta."
    )


def _particoes() -> dict[str, list[str]]:
    """As partições reais, do `partitioned_by` dos models — a mesma fonte que o agente usa."""
    from include.llm import contexto

    return contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)
