"""Testes do contexto estruturado do agente (Fase 6, passo 2).

Rodar: cd airflow && astro dev pytest tests/test_llm_contexto.py

Dois grupos, de propósito:
  1. com um YAML de brinquedo: testam a REGRA (o que o módulo faz com o que recebe);
  2. com o _gold.yml de verdade: testam o CONTRATO (se o arquivo real ainda tem a forma esperada).
O grupo 2 é o que avisa no dia em que alguém renomear `meta.metricas` e o contexto do agente
silenciosamente perder as fórmulas — falha que não daria erro nenhum em produção.

ONDE CADA GRUPO PODE RODAR (medido em 28/11/2026, rodando os dois de verdade)
O `astro dev pytest` COPIA a pasta `airflow/` para um contêiner novo; ele não monta volume. A pasta
`dbt/` é irmã de `airflow/`, um nível acima, e não é copiada — então o `_gold.yml` REAL não existe
dentro do contêiner de teste. Os testes de contrato ganharam `@precisa_do_repo` e aparecem como
`skipped` lá, com o motivo escrito.

| onde                                | o _gold.yml real está alcançável? | resultado        |
|-------------------------------------|-----------------------------------|------------------|
| Mac, repositório inteiro no disco   | sim                               | 26 rodam         |
| contêiner do `astro dev pytest`     | não (só airflow/ é copiado)       | 18 rodam, 8 skip |
| contêiner `scheduler`, em produção  | SIM: o override monta ../dbt      | n/a (DAG, não teste) |

A terceira linha é a que importa: em produção o arquivo ESTÁ lá, no caminho que config.NO_CONTEINER
procura. Quem não o tem é só o contêiner de teste, que é descartável. Pular é honesto; falhar seria
mentira, porque o teste não olhou o arquivo — ele não conseguiu abri-lo.

A conferência completa exige os dois lugares: contêiner para a REGRA, Mac para o CONTRATO. Não há
CI neste repositório para somar os dois, então quem soma é o `scripts/testar.sh`: ele roda as duas
pontas e REPROVA se algum teste ficou sem resposta nas duas. Rode ele, não o pytest à mão — porque
`18 passed, 8 skipped` parece verde, e não é a conferência completa.

A Glue nunca é chamada: o cliente é falso. Teste que depende de nuvem não roda em CI.
"""

from pathlib import Path

import pytest
import yaml

from include.llm import config, contexto


def _gold_yml_alcancavel() -> bool:
    """O `_gold.yml` real abre daqui?

    A pergunta NÃO é "estou no contêiner?" — é "consigo abrir o arquivo?". Assim o teste volta a
    rodar sozinho em qualquer lugar onde o repositório esteja inteiro, sem flag nem variável.
    """
    try:
        return config.caminho_gold_yml().is_file()
    except FileNotFoundError:
        return False


precisa_do_repo = pytest.mark.skipif(
    not _gold_yml_alcancavel(),
    reason=(
        "teste de CONTRATO: precisa do _gold.yml do repositório. "
        "O astro dev pytest copia só airflow/, e dbt/ fica fora — rode no Mac."
    ),
)

# ---------------------------------------------------------------------------
# Dublê da Glue: devolve o schema combinado e anota o que foi pedido
# ---------------------------------------------------------------------------


class GlueFalsa:
    """Imita só o get_table, que é o único método que ler_schema usa."""

    def __init__(self, colunas_por_tabela: dict[str, list[tuple[str, str]]]):
        self._colunas = colunas_por_tabela
        self.pedidos: list[tuple[str, str]] = []

    def get_table(self, DatabaseName: str, Name: str):  # noqa: N803 (nome da API da AWS)
        self.pedidos.append((DatabaseName, Name))
        return {
            "Table": {
                "StorageDescriptor": {
                    "Columns": [{"Name": n, "Type": t} for n, t in self._colunas[Name]]
                }
            }
        }


YAML_DE_BRINQUEDO = """
version: 2
models:
  - name: dim_zona
    description: >
      Uma linha por zona.
      Dimensão conformada.
    meta:
      grao: "zona de táxi da TLC"
    columns:
      - name: zona_id
        description: "Código da zona."
  - name: fct_teste
    description: "Fato de teste."
    meta:
      grao: "hora × zona"
      metricas:
        corridas:
          formula: "sum(qtd_corridas)"
        take_rate:
          formula: "(sum(a) - sum(b)) / sum(a)"
          cuidado: "Razão das SOMAS, nunca média de take rates."
    columns:
      - name: zona_origem_id
        data_tests:
          - relationships:
              arguments:
                to: ref('dim_zona')
                field: zona_id
"""

SCHEMA_DE_BRINQUEDO = {
    "dim_zona": [("zona_id", "int"), ("borough", "string")],
    # qtd_corridas e a/b existem na Glue e NÃO aparecem no YAML: é o caso que justifica as 2 fontes
    "fct_teste": [("zona_origem_id", "int"), ("qtd_corridas", "bigint"), ("a", "double"), ("b", "double")],
}

TABELAS_DE_BRINQUEDO = ("dim_zona", "fct_teste")


@pytest.fixture
def yml(tmp_path: Path) -> Path:
    caminho = tmp_path / "_gold.yml"
    caminho.write_text(YAML_DE_BRINQUEDO, encoding="utf-8")
    return caminho


def texto_de_brinquedo(yml: Path) -> str:
    return contexto.montar_texto(
        schema=SCHEMA_DE_BRINQUEDO,
        semantica=contexto.ler_semantica(yml),
        yml_cru=yaml.safe_load(yml.read_text(encoding="utf-8")),
        banco="gold",
        tabelas=TABELAS_DE_BRINQUEDO,
    )


# ---------------------------------------------------------------------------
# Grupo 1: a regra
# ---------------------------------------------------------------------------


def test_semantica_traz_grao_formula_e_cuidado(yml: Path):
    semantica = contexto.ler_semantica(yml)

    assert semantica["fct_teste"]["grao"] == "hora × zona"
    assert semantica["fct_teste"]["metricas"]["take_rate"]["formula"] == "(sum(a) - sum(b)) / sum(a)"
    assert "média de take rates" in semantica["fct_teste"]["metricas"]["take_rate"]["cuidado"]


def test_descricao_multilinha_vira_uma_linha(yml: Path):
    """O YAML usa `>` e quebra linha; o prompt não precisa das quebras."""
    assert contexto.ler_semantica(yml)["dim_zona"]["descricao"] == (
        "Uma linha por zona. Dimensão conformada."
    )


def test_juncoes_saem_dos_testes_relationships(yml: Path):
    assert contexto.ler_semantica(yml)["fct_teste"]["juncoes"] == [
        ("zona_origem_id", "dim_zona", "zona_id")
    ]


def test_tabela_sem_relationships_nao_inventa_juncao(yml: Path):
    assert contexto.ler_semantica(yml)["dim_zona"]["juncoes"] == []


def test_ler_schema_pede_cada_tabela_uma_vez_e_na_ordem():
    glue = GlueFalsa(SCHEMA_DE_BRINQUEDO)

    schema = contexto.ler_schema(glue, "gold", TABELAS_DE_BRINQUEDO)

    assert glue.pedidos == [("gold", "dim_zona"), ("gold", "fct_teste")]
    assert schema["fct_teste"][0] == ("zona_origem_id", "int")


def test_texto_traz_coluna_que_existe_na_glue_e_nao_no_yaml(yml: Path):
    """A RAZÃO DE SER das duas fontes: a fórmula cita sum(a), e `a` só existe na Glue."""
    texto = texto_de_brinquedo(yml)

    assert "- a (double)" in texto
    assert "- qtd_corridas (bigint)" in texto
    assert "sum(a)" in texto


def test_texto_traz_cuidado_junto_da_formula(yml: Path):
    texto = texto_de_brinquedo(yml)

    assert "take_rate = (sum(a) - sum(b)) / sum(a)" in texto
    assert "CUIDADO: Razão das SOMAS" in texto


def test_texto_traz_juncao_explicita(yml: Path):
    assert "fct_teste.zona_origem_id = dim_zona.zona_id" in texto_de_brinquedo(yml)


def test_texto_diz_que_nao_ha_outra_tabela(yml: Path):
    """Sem esta frase o modelo preenche o vazio inventando tabela."""
    texto = texto_de_brinquedo(yml)

    assert "Existem 2 tabelas" in texto
    assert "Nenhuma outra tabela está disponível" in texto


def test_texto_e_deterministico(yml: Path):
    """O texto é prefixo de cache: mesma entrada, MESMOS BYTES. Se isto quebrar, o cache nunca acerta."""
    assert texto_de_brinquedo(yml).encode() == texto_de_brinquedo(yml).encode()


def test_ordem_das_tabelas_e_a_que_foi_pedida(yml: Path):
    """Invertendo a ordem, o texto muda — prova de que a ordem de config.TABELAS_NUCLEO manda."""
    invertido = contexto.montar_texto(
        schema=SCHEMA_DE_BRINQUEDO,
        semantica=contexto.ler_semantica(yml),
        yml_cru=yaml.safe_load(yml.read_text(encoding="utf-8")),
        tabelas=tuple(reversed(TABELAS_DE_BRINQUEDO)),
    )

    assert invertido.index("## fct_teste") < invertido.index("## dim_zona")
    assert invertido != texto_de_brinquedo(yml)


def test_caminho_do_yml_respeita_a_variavel_de_ambiente(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("RIDESHARE_GOLD_YML", str(tmp_path / "outro.yml"))

    assert config.caminho_gold_yml() == tmp_path / "outro.yml"


# ---------------------------------------------------------------------------
# Grupo 2: o contrato com o _gold.yml de verdade
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_as_10_tabelas_do_nucleo_existem_no_gold_yml():
    """Erro de digitação em config.TABELAS_NUCLEO viraria tabela sem semântica, sem aviso nenhum."""
    semantica = contexto.ler_semantica()

    faltando = [t for t in config.TABELAS_NUCLEO if t not in semantica]
    assert faltando == [], f"tabelas de TABELAS_NUCLEO ausentes do _gold.yml: {faltando}"


def test_o_nucleo_nao_inclui_tabela_de_ml():
    """Decisão de 25/11/2026: previsão fora do contexto, para o modelo não somar realizado + previsto."""
    assert [t for t in config.TABELAS_NUCLEO if t.startswith("ml_")] == []


@precisa_do_repo
def test_as_4_fatos_reais_tem_metricas_definidas():
    """Toda métrica real precisa de `formula` OU `passos`. Nenhuma pode ficar sem definição.

    Descoberto por este teste em 25/11/2026: o espera_percentil usa `passos`, não `formula`.
    Sem o tratamento das duas formas, o prompt diria "espera_percentil = None".
    """
    semantica = contexto.ler_semantica()

    for tabela in (t for t in config.TABELAS_NUCLEO if t.startswith("fct_")):
        metricas = semantica[tabela]["metricas"]
        assert metricas, f"{tabela} ficou sem meta.metricas no _gold.yml"
        for nome, definicao in metricas.items():
            assert definicao.get("formula") or definicao.get("passos"), (
                f"{tabela}.{nome} não tem `formula` nem `passos`"
            )


@precisa_do_repo
def test_metrica_por_passos_entra_no_texto_como_procedimento():
    """O percentil de espera: procedimento, não expressão. O texto não pode dizer "= None"."""
    semantica = contexto.ler_semantica()
    linhas = contexto._linhas_da_metrica(
        "espera_percentil", semantica["fct_espera_histograma"]["metricas"]["espera_percentil"]
    )

    assert "não é uma expressão única" in linhas[0]
    assert "None" not in linhas[0]
    assert "interpolar" in linhas[0]


def test_metrica_sem_definicao_nenhuma_falha_alto():
    """Falha ruidosa é melhor que prompt com definição vazia."""
    with pytest.raises(ValueError, match="definição vazia"):
        contexto._linhas_da_metrica("inventada", {"cuidado": "só aviso, sem definição"})


@precisa_do_repo
def test_o_take_rate_real_continua_avisando_sobre_razao_de_somas():
    """O `cuidado` mais importante do projeto. Se ele sair do YAML, o agente perde a trava."""
    metricas = contexto.ler_semantica()["fct_demanda_zona_hora"]["metricas"]

    assert "SOMAS" in metricas["take_rate"]["cuidado"]


@precisa_do_repo
def test_as_fatos_reais_declaram_juncao_para_as_dimensoes():
    semantica = contexto.ler_semantica()

    for tabela in ("fct_demanda_zona_hora", "fct_espera_histograma", "fct_od_diario", "fct_od_mensal"):
        destinos = {destino for _, destino, _ in semantica[tabela]["juncoes"]}
        assert destinos, f"{tabela} não declara nenhum relationships no _gold.yml"
        assert destinos <= set(config.TABELAS_NUCLEO), f"{tabela} aponta para fora do núcleo: {destinos}"


# ---------------------------------------------------------------------------
# Grupo 3: a coluna de partição (achado de 26/11/2026)
# ---------------------------------------------------------------------------


def test_particao_e_lida_do_partitioned_by_do_model(tmp_path: Path):
    """Espaçamento varia entre os models: uns alinham o `=`, outros não."""
    (tmp_path / "fct_a.sql").write_text(
        "{{ config(materialized = 'incremental', partitioned_by       = ['source_month']) }}\nselect 1\n",
        encoding="utf-8",
    )
    (tmp_path / "fct_b.sql").write_text(
        "{{ config(partitioned_by = ['mes_corte']) }}\nselect 1\n", encoding="utf-8"
    )
    (tmp_path / "dim_c.sql").write_text("select 1\n", encoding="utf-8")

    particoes = contexto.ler_particoes(tmp_path, ("fct_a", "fct_b", "dim_c", "nao_existe"))

    assert particoes == {"fct_a": ["source_month"], "fct_b": ["mes_corte"]}


def test_particao_entra_no_texto_com_o_formato_do_valor(yml: Path):
    """Sem o formato, o modelo escreve '202609' e a consulta volta VAZIA, sem erro."""
    texto = contexto.montar_texto(
        schema=SCHEMA_DE_BRINQUEDO,
        semantica=contexto.ler_semantica(yml),
        yml_cru=yaml.safe_load(yml.read_text(encoding="utf-8")),
        tabelas=TABELAS_DE_BRINQUEDO,
        particoes={"fct_teste": ["source_month"]},
    )

    assert "PARTIÇÃO: source_month (texto no formato AAAA-MM" in texto
    assert "REGRA DE CUSTO" in texto


def test_particao_sem_formato_conhecido_nao_quebra(yml: Path):
    """Coluna fora do FORMATO_DA_PARTICAO só perde a dica de formato; o resto continua."""
    texto = contexto.montar_texto(
        schema=SCHEMA_DE_BRINQUEDO,
        semantica=contexto.ler_semantica(yml),
        tabelas=TABELAS_DE_BRINQUEDO,
        particoes={"fct_teste": ["coluna_inventada"]},
    )

    assert "PARTIÇÃO: coluna_inventada. Filtre por coluna_inventada" in texto


def test_dimensao_nao_recebe_linha_de_particao(yml: Path):
    texto = contexto.montar_texto(
        schema=SCHEMA_DE_BRINQUEDO,
        semantica=contexto.ler_semantica(yml),
        tabelas=TABELAS_DE_BRINQUEDO,
        particoes={"fct_teste": ["source_month"]},
    )
    bloco_dim = texto.split("## dim_zona")[1].split("## fct_teste")[0]

    assert "PARTIÇÃO" not in bloco_dim


@precisa_do_repo
def test_as_4_fatos_reais_tem_particao_detectada():
    """CONTRATO: se o regex parar de casar, o contexto perde a dica em SILÊNCIO e a conta sobe.

    Este teste é a única coisa que avisa. Ele existe porque a falha não dá erro: o agente continua
    respondendo certo, só varrendo 33 meses em vez de 1.
    """
    particoes = contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)

    fatos = [t for t in config.TABELAS_NUCLEO if t.startswith("fct_")]
    for tabela in fatos:
        assert tabela in particoes, f"{tabela} ficou sem partição detectada"
        assert particoes[tabela] == ["source_month"], f"{tabela}: {particoes[tabela]}"


@precisa_do_repo
def test_as_6_dimensoes_reais_nao_tem_particao():
    particoes = contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)

    assert [t for t in config.TABELAS_NUCLEO if t.startswith("dim_") and t in particoes] == []


@precisa_do_repo
def test_o_formato_da_particao_cobre_a_particao_real():
    """Se um fato passar a usar outra coluna de partição, o formato dela precisa ser declarado."""
    particoes = contexto.ler_particoes(config.caminho_models(), config.TABELAS_NUCLEO)
    usadas = {c for colunas in particoes.values() for c in colunas}

    sem_formato = usadas - set(config.FORMATO_DA_PARTICAO)
    assert sem_formato == set(), f"declare o formato em config.FORMATO_DA_PARTICAO: {sem_formato}"
