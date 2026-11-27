"""Monta o dicionário de dados que vai no `system` do agente (Fase 6, passo 2).

POR QUE ESTE MÓDULO EXISTE
--------------------------
Um LLM não consulta banco: ele só lê e escreve texto. Para ele escrever SQL certo, o schema e as
regras do negócio têm de estar DENTRO do envelope. Sem isto o modelo inventa nome de coluna e faz
média de razões — as duas primeiras famílias de erro do NL2SQL.

DUAS FONTES, DE PROPÓSITO
-------------------------
| fonte             | o que tira dela                          | por que não a outra              |
|-------------------|------------------------------------------|----------------------------------|
| Glue (get_table)  | nome e tipo das colunas que EXISTEM      | o _gold.yml lista só 30 das 86   |
| _gold.yml         | grão, descrição, fórmula, cuidado, joins | a Glue não sabe o que é take rate |

Medido em 25/11/2026: o _gold.yml cita 30 colunas das 86 reais. Entre as ausentes estão
tarifa_base_total e repasse_motorista_total — justamente as que as fórmulas das métricas usam.
Montar o contexto só do YAML daria ao modelo uma fórmula citando colunas inexistentes.

Ponte com o que você já conhece: a Glue é o "Navegador" do Power BI (que tabelas e colunas existem);
o _gold.yml é o modelo semântico que você escreve em cima (o que cada medida significa). Nenhum dos
dois sozinho serve.

O TEXTO É UM PREFIXO DE CACHE
-----------------------------
A saída deste módulo vai no bloco `system`, que é o começo do envelope e fica em cache entre as
chamadas. O cache casa por prefixo byte a byte, então este texto tem de ser DETERMINÍSTICO: mesma
entrada, mesmos bytes. Nada de datas, nada de iteração sobre set ou dict não ordenado.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

import yaml

from include.llm import config

# "ref('dim_zona')" -> "dim_zona". O YAML do dbt guarda o destino do relacionamento nessa forma.
_REF = re.compile(r"ref\(\s*['\"]([^'\"]+)['\"]\s*\)")

# "partitioned_by       = ['source_month']" -> "'source_month'". O espaçamento varia entre os models
# (uns alinham o `=`, outros não), então o \s* é obrigatório.
_PARTICIONADO_POR = re.compile(r"partitioned_by\s*=\s*\[([^\]]*)\]")


# ---------------------------------------------------------------------------
# Fonte 1: a semântica, do _gold.yml
# ---------------------------------------------------------------------------
def ler_semantica(caminho: Path | None = None) -> dict[str, dict[str, Any]]:
    """Lê o _gold.yml e devolve, por tabela: descrição, grão, métricas e relacionamentos.

    Ponte com SQL: é um SELECT no catálogo do projeto. A diferença é que a "tabela" aqui é um
    arquivo YAML versionado no Git, revisado em pull request.
    """
    caminho = caminho or config.caminho_gold_yml()
    documento = yaml.safe_load(caminho.read_text(encoding="utf-8"))

    semantica: dict[str, dict[str, Any]] = {}
    for modelo in documento.get("models") or []:
        meta = modelo.get("meta") or {}
        semantica[modelo["name"]] = {
            "descricao": _uma_linha(modelo.get("description")),
            "grao": meta.get("grao"),
            "metricas": meta.get("metricas") or {},
            "juncoes": _juncoes_do_modelo(modelo),
        }
    return semantica


def _juncoes_do_modelo(modelo: dict[str, Any]) -> list[tuple[str, str, str]]:
    """As chaves de junção, tiradas dos testes `relationships` do dbt.

    ESTA FUNÇÃO É O ACHADO DO PASSO 2. O dbt já declara, em teste, que fct_demanda_zona_hora.
    zona_origem_id aponta para dim_zona.zona_id — e esse teste RODA todo mês, então a informação é
    verdadeira, não documentação apodrecida. Sem passar isso ao modelo, ele adivinha o ON do JOIN;
    com isso, ele lê o que o pipeline garante.

    Devolve (coluna_daqui, tabela_destino, campo_destino).
    """
    juncoes: list[tuple[str, str, str]] = []
    for coluna in modelo.get("columns") or []:
        for teste in coluna.get("data_tests") or []:
            if not isinstance(teste, dict) or "relationships" not in teste:
                continue
            argumentos = (teste["relationships"] or {}).get("arguments") or {}
            destino = _REF.search(str(argumentos.get("to", "")))
            campo = argumentos.get("field")
            if destino and campo:
                juncoes.append((coluna["name"], destino.group(1), str(campo)))
    return juncoes


def _descricoes_de_coluna(modelo: dict[str, Any]) -> dict[str, str]:
    """Descrição de cada coluna que o YAML descreve (as outras entram só com nome e tipo)."""
    return {
        coluna["name"]: _uma_linha(coluna["description"])
        for coluna in modelo.get("columns") or []
        if coluna.get("description")
    }


def _uma_linha(texto: str | None) -> str:
    """Achata o texto em uma linha. O YAML usa `>` e quebra linha; o prompt não precisa disso."""
    return " ".join((texto or "").split())


# ---------------------------------------------------------------------------
# Fonte 1b: a coluna de partição, do `config()` dos models do dbt
# ---------------------------------------------------------------------------
def ler_particoes(pasta_models: Path, tabelas: Iterable[str]) -> dict[str, list[str]]:
    """Qual coluna poda partição em cada tabela, lida do `partitioned_by` do .sql do model.

    POR QUE ISTO EXISTE (descoberto medindo, em 26/11/2026)
    Na primeira chamada real da API, o modelo escreveu um take rate perfeito — razão das somas, como
    o `cuidado` manda — mas filtrou por `hora_embarque` em vez de `source_month`. O SQL estava certo
    e CARO: sem a coluna de partição no WHERE, o Athena abre os 33 meses para responder sobre um.

    E ele não tinha como saber. A Glue devolve `source_month` como uma coluna igual às outras (em
    tabela Iceberg a partição é escondida: `PartitionKeys` vem nulo), e o `_gold.yml` não diz que ela
    é a chave de poda. A informação só existe no `config()` do model.

    Ponte com o Power BI: é a diferença entre uma coluna qualquer e a coluna de data marcada para
    incremental refresh. As duas são colunas; só uma decide quanto a consulta vai ler.

    A fonte é o próprio dbt para não criar segunda verdade: mudando a partição no model, o contexto
    acompanha sozinho. Tabela sem `partitioned_by` (as 6 dimensões) simplesmente não entra no dict.
    """
    particoes: dict[str, list[str]] = {}
    for tabela in tabelas:
        arquivo = pasta_models / f"{tabela}.sql"
        if not arquivo.is_file():
            continue
        achado = _PARTICIONADO_POR.search(arquivo.read_text(encoding="utf-8"))
        if not achado:
            continue
        colunas = [pedaco.strip().strip("'\"") for pedaco in achado.group(1).split(",")]
        colunas = [c for c in colunas if c]
        if colunas:
            particoes[tabela] = colunas
    return particoes


# ---------------------------------------------------------------------------
# Fonte 2: o schema real, da Glue
# ---------------------------------------------------------------------------
def ler_schema(cliente_glue: Any, banco: str, tabelas: Iterable[str]) -> dict[str, list[tuple[str, str]]]:
    """Nome e tipo de cada coluna que EXISTE, direto do catálogo.

    O cliente vem de fora (injeção de dependência), igual ao include/ml: assim este módulo não
    importa `airflow` e serve aos dois consumidores — o Streamlit no Mac e a DAG no contêiner.
    """
    schema: dict[str, list[tuple[str, str]]] = {}
    for tabela in tabelas:
        resposta = cliente_glue.get_table(DatabaseName=banco, Name=tabela)
        colunas = resposta["Table"]["StorageDescriptor"]["Columns"]
        schema[tabela] = [(c["Name"], c["Type"]) for c in colunas]
    return schema


# ---------------------------------------------------------------------------
# A junção das duas: o texto do `system`
# ---------------------------------------------------------------------------
def montar_texto(
    schema: dict[str, list[tuple[str, str]]],
    semantica: dict[str, dict[str, Any]],
    yml_cru: dict[str, Any] | None = None,
    banco: str = "gold",
    tabelas: Iterable[str] | None = None,
    particoes: dict[str, list[str]] | None = None,
) -> str:
    """O dicionário de dados em texto, pronto para o bloco `system`.

    Determinístico: percorre `tabelas` na ordem fixa de config.TABELAS_NUCLEO e nunca itera sobre
    estrutura sem ordem. Dois chamados com a mesma entrada produzem bytes idênticos.
    """
    tabelas = tuple(tabelas or config.TABELAS_NUCLEO)
    descricoes_por_tabela = _mapa_de_descricoes(yml_cru)
    particoes = particoes or {}

    linhas: list[str] = [
        f"# Dicionário de dados do banco `{banco}` (Athena/Iceberg)",
        "",
        f"Existem {len(tabelas)} tabelas, listadas abaixo. Nenhuma outra tabela está disponível:",
        "se a pergunta exigir dado que não está aqui, diga que não é possível responder.",
        "",
        "REGRA DE CUSTO: toda tabela de fato é particionada. Se a pergunta tem recorte de tempo,",
        "filtre SEMPRE pela coluna de partição indicada na tabela, além de qualquer filtro de data",
        "mais fino. Sem o filtro de partição o Athena lê todos os meses da tabela para responder",
        "sobre um, a consulta fica caríssima e pode ser cancelada pelo limite de bytes do workgroup.",
        "",
    ]

    for tabela in tabelas:
        info = semantica.get(tabela, {})
        linhas.append(f"## {tabela}")
        if info.get("grao"):
            linhas.append(f"Grão (uma linha por): {info['grao']}")
        if info.get("descricao"):
            linhas.append(info["descricao"])

        for coluna in particoes.get(tabela, []):
            formato = config.FORMATO_DA_PARTICAO.get(coluna)
            sufixo = f" ({formato})" if formato else ""
            linhas.append(
                f"PARTIÇÃO: {coluna}{sufixo}. Filtre por {coluna} sempre que a pergunta "
                f"tiver recorte de tempo."
            )
        linhas.append("")

        linhas.append("Colunas:")
        descricoes = descricoes_por_tabela.get(tabela, {})
        for nome, tipo in schema.get(tabela, []):
            glosa = descricoes.get(nome)
            linhas.append(f"- {nome} ({tipo})" + (f" — {glosa}" if glosa else ""))
        linhas.append("")

        if info.get("juncoes"):
            linhas.append("Junções (garantidas por teste do dbt, executado a cada mês):")
            for coluna, destino, campo in info["juncoes"]:
                linhas.append(f"- {tabela}.{coluna} = {destino}.{campo}")
            linhas.append("")

        if info.get("metricas"):
            linhas.append("Métricas desta tabela (use EXATAMENTE estas definições):")
            for nome, definicao in info["metricas"].items():
                linhas.extend(_linhas_da_metrica(nome, definicao))
            linhas.append("")

    return "\n".join(linhas).rstrip() + "\n"


def _linhas_da_metrica(nome: str, definicao: dict[str, Any]) -> list[str]:
    """Uma métrica no texto do prompt. Duas formas, porque o _gold.yml tem duas.

    `formula` é o caso comum: uma expressão só, como take_rate. `passos` existe para a métrica que
    NÃO cabe numa expressão — hoje só o espera_percentil, que é um procedimento de 5 passos sobre o
    histograma (ADR 0006). Percentil não é soma nem média: não há `sum()` que o calcule.

    Por que não tratar só `formula`: a métrica apareceria como "espera_percentil = None" no prompt,
    e o modelo leria "None" como se fosse a definição. Erro silencioso, do tipo que o guardrail não
    pega — exatamente o que o teste de contrato existe para evitar.
    """
    if definicao.get("formula"):
        linhas = [f"- {nome} = {definicao['formula']}"]
    elif definicao.get("passos"):
        linhas = [f"- {nome}: não é uma expressão única. Procedimento: {_uma_linha(definicao['passos'])}"]
    else:
        raise ValueError(
            f"métrica {nome!r} no _gold.yml não tem `formula` nem `passos`: "
            "o contexto do agente ficaria com a definição vazia"
        )

    if definicao.get("cuidado"):
        linhas.append(f"  CUIDADO: {_uma_linha(definicao['cuidado'])}")
    return linhas


def _mapa_de_descricoes(yml_cru: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    """Descrições de coluna, por tabela. Separado porque exige o YAML cru, não a semântica resumida."""
    if not yml_cru:
        return {}
    return {
        modelo["name"]: _descricoes_de_coluna(modelo)
        for modelo in (yml_cru.get("models") or [])
    }


def montar(cliente_glue: Any, ambiente: str = "prod", caminho_yml: Path | None = None) -> str:
    """O caminho completo: lê as duas fontes e devolve o texto. É isto que o agente chama."""
    banco = config.BANCO[ambiente]
    caminho = caminho_yml or config.caminho_gold_yml()
    yml_cru = yaml.safe_load(caminho.read_text(encoding="utf-8"))

    return montar_texto(
        schema=ler_schema(cliente_glue, banco, config.TABELAS_NUCLEO),
        semantica=ler_semantica(caminho),
        yml_cru=yml_cru,
        banco=banco,
        tabelas=config.TABELAS_NUCLEO,
        particoes=ler_particoes(caminho.parent, config.TABELAS_NUCLEO),
    )
