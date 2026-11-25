"""Testes do contexto estruturado do agente (Fase 6, passo 2).

Rodar: cd airflow && astro dev pytest tests/test_llm_contexto.py

Dois grupos, de propósito:
  1. com um YAML de brinquedo: testam a REGRA (o que o módulo faz com o que recebe);
  2. com o _gold.yml de verdade: testam o CONTRATO (se o arquivo real ainda tem a forma esperada).
O grupo 2 é o que avisa no dia em que alguém renomear `meta.metricas` e o contexto do agente
silenciosamente perder as fórmulas — falha que não daria erro nenhum em produção.

A Glue nunca é chamada: o cliente é falso. Teste que depende de nuvem não roda em CI.
"""

from pathlib import Path

import pytest
import yaml

from include.llm import config, contexto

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


def test_as_10_tabelas_do_nucleo_existem_no_gold_yml():
    """Erro de digitação em config.TABELAS_NUCLEO viraria tabela sem semântica, sem aviso nenhum."""
    semantica = contexto.ler_semantica()

    faltando = [t for t in config.TABELAS_NUCLEO if t not in semantica]
    assert faltando == [], f"tabelas de TABELAS_NUCLEO ausentes do _gold.yml: {faltando}"


def test_o_nucleo_nao_inclui_tabela_de_ml():
    """Decisão de 25/11/2026: previsão fora do contexto, para o modelo não somar realizado + previsto."""
    assert [t for t in config.TABELAS_NUCLEO if t.startswith("ml_")] == []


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


def test_o_take_rate_real_continua_avisando_sobre_razao_de_somas():
    """O `cuidado` mais importante do projeto. Se ele sair do YAML, o agente perde a trava."""
    metricas = contexto.ler_semantica()["fct_demanda_zona_hora"]["metricas"]

    assert "SOMAS" in metricas["take_rate"]["cuidado"]


def test_as_fatos_reais_declaram_juncao_para_as_dimensoes():
    semantica = contexto.ler_semantica()

    for tabela in ("fct_demanda_zona_hora", "fct_espera_histograma", "fct_od_diario", "fct_od_mensal"):
        destinos = {destino for _, destino, _ in semantica[tabela]["juncoes"]}
        assert destinos, f"{tabela} não declara nenhum relationships no _gold.yml"
        assert destinos <= set(config.TABELAS_NUCLEO), f"{tabela} aponta para fora do núcleo: {destinos}"
