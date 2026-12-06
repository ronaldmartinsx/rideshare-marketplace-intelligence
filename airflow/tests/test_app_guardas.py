"""Guardas do app Streamlit e da trava de gasto (Fase 6, ADR 0010, 03/12/2026).

O QUE DÁ E O QUE NÃO DÁ PARA TESTAR NUM APP
Tela não se testa com pytest sem subir um navegador, e não vale o preço nesta fase. O que se testa,
e é o que importa, são as duas coisas que o app pode estragar em silêncio:

  1. a TRAVA DE GASTO. Ela nasceu de um incidente real (30/11/2026, $0,04830 gastos sem
     autorização) e acabou de ganhar uma segunda porta, para o clique do botão. Porta nova em
     trava de dinheiro é exatamente onde um teste tem de estar;
  2. as PROMESSAS DE DESENHO do app, que o Python não cobra sozinho: não importar `airflow`
     (ADR 0024), não usar o `pular` do terminal, e manter a montagem do contexto atrás do
     `@st.cache_resource` — que é o que garante o prefixo igual entre perguntas.

A guarda 2 é por AST, lendo o arquivo sem importá-lo: importar o app executaria a tela.

TESTE DE CONTRATO: precisa de `app/` e de `scripts/`, e o `astro dev pytest` copia só `airflow/`.
Daí o `skipif`, conferido no Mac pelo `scripts/testar.sh`. Mesmo arranjo dos outros dois.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_APP = RAIZ / "app" / "agente_streamlit.py"
CAMINHO_COMUM = RAIZ / "scripts" / "fase-6" / "_comum.py"

precisa_do_repo = pytest.mark.skipif(
    not (CAMINHO_APP.is_file() and CAMINHO_COMUM.is_file()),
    reason=(
        "teste de CONTRATO: precisa de app/ e scripts/. "
        "O astro dev pytest copia só airflow/ — rode no Mac."
    ),
)


def _comum_modulo():
    sys.path.insert(0, str(CAMINHO_COMUM.parent))
    import _comum

    return _comum


@pytest.fixture
def comum():
    """Devolve o `_comum` com o sinalizador de autorização LIMPO, e limpo de novo no fim.

    `_AUTORIZADO` é global de módulo, e módulo importado vive o processo inteiro: sem isto, um
    teste que autoriza faz o teste seguinte passar por motivo errado — e o motivo errado aqui é
    "pode gastar".
    """
    modulo = _comum_modulo()
    antes = modulo._AUTORIZADO
    modulo._AUTORIZADO = None
    yield modulo
    modulo._AUTORIZADO = antes


# ---------------------------------------------------------------------------
# A trava de gasto, agora com duas portas
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_sem_autorizacao_nao_existe_cliente_da_api(comum):
    """A trava do incidente de 30/11/2026, intacta depois da refatoração de hoje."""
    with pytest.raises(RuntimeError) as erro:
        comum.cliente_da_api()

    assert "SEM autorização" in str(erro.value)
    assert "30/11/2026" in str(erro.value), "o recado cita o incidente: quem lê entende por quê"


@precisa_do_repo
def test_autorizacao_anonima_e_recusada(comum):
    """Autorização sem origem é o mesmo que nenhuma: depois do gasto, ninguém sabe por onde entrou."""
    for vazia in ("", "   ", "\n"):
        with pytest.raises(ValueError):
            comum.autorizar(vazia)

    assert comum.quem_autorizou() is None


@precisa_do_repo
def test_autorizar_guarda_quem_autorizou(comum):
    comum.autorizar("clique no botão do app Streamlit")
    assert comum.quem_autorizou() == "clique no botão do app Streamlit"


@precisa_do_repo
def test_o_teto_da_sessao_barra_antes_de_autorizar(comum):
    """Cliques distraídos são autorizações legítimas uma por uma, e o total ninguém sente.

    Os valores aqui são explícitos de propósito, e não `config.TETO_SESSAO_DOLARES`: o que se testa
    é a REGRA (estourou, barra; não estourou, passa), que não muda quando o teto muda de valor.
    Em 05/12/2026 o teto caiu de $0,50 para $0,15 e este teste não precisou de uma linha.
    """
    with pytest.raises(comum.TetoDaSessaoEstourado):
        comum.autorizar("clique no botão", gasto_acumulado=0.51, teto=0.50)

    assert comum.quem_autorizou() is None, "estourar o teto NÃO pode deixar a trava aberta"

    comum.autorizar("clique no botão", gasto_acumulado=0.10, teto=0.50)
    assert comum.quem_autorizou() == "clique no botão"


@precisa_do_repo
def test_sem_teto_declarado_o_teto_nao_e_aplicado(comum):
    """Os scripts de terminal passam só a origem: eles já mostram o teto da rodada inteira."""
    comum.autorizar("--sim na linha de comando", gasto_acumulado=99.0)
    assert comum.quem_autorizou() == "--sim na linha de comando"


# ---------------------------------------------------------------------------
# As promessas de desenho do app, por AST (sem importar o app)
# ---------------------------------------------------------------------------


def _arvore_do_app() -> ast.Module:
    return ast.parse(CAMINHO_APP.read_text(encoding="utf-8"))


@precisa_do_repo
def test_o_app_nao_importa_airflow():
    """ADR 0024: o Mac não tem Airflow instalado, e um `from airflow...` quebra na importação."""
    importados: set[str] = set()
    for no in ast.walk(_arvore_do_app()):
        if isinstance(no, ast.Import):
            importados.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            importados.add(no.module.split(".")[0])

    assert "airflow" not in importados, f"o app importou airflow. Importou: {sorted(importados)}"


@precisa_do_repo
def test_o_app_nao_usa_o_pular_do_terminal():
    """`confirmar_gasto(pular=True)` autoriza SEM ninguém ver o custo.

    No terminal o `--sim` é autorização explícita de quem digitou o comando. Num app web o mesmo
    argumento imprimiria o aviso de gasto no stdout — onde nenhum usuário olha — e liberaria a
    trava. O app tem de usar `autorizar()`, que é a porta em que o custo aparece na tela.
    """
    fonte = CAMINHO_APP.read_text(encoding="utf-8")
    assert "pular" not in fonte, "o app não pode tocar no `pular`: o custo tem de aparecer na tela"
    assert "autorizar(" in fonte, "o app autoriza pela porta própria"


@precisa_do_repo
def test_a_montagem_do_contexto_fica_atras_do_cache_resource():
    """A PEGADINHA DO STREAMLIT, COMO TESTE.

    O Streamlit reexecuta o script inteiro a cada interação. Sem `@st.cache_resource`, o contexto
    seria remontado a cada pergunta: a leitura da Glue de novo (lento) e, pior, a garantia de
    prefixo idêntico entre perguntas trocada por uma coincidência. Prefixo diferente é entrada
    nova a $4,00/M em vez de leitura a $0,20/M — 20x, com a resposta certa na tela e nenhum erro.
    """
    funcoes = {
        no.name: no
        for no in ast.walk(_arvore_do_app())
        if isinstance(no, ast.FunctionDef)
    }
    assert "preparar" in funcoes, "o app perdeu a função preparar()"

    decoradores = [ast.unparse(d) for d in funcoes["preparar"].decorator_list]
    assert any("cache_resource" in d for d in decoradores), (
        f"preparar() está sem @st.cache_resource. Decoradores: {decoradores}. "
        "Sem ele, cada pergunta remonta o contexto e o cache de prompt deixa de ser garantido."
    )


@precisa_do_repo
def test_o_app_nao_tem_botao_de_baseline():
    """Decisão de 03/12/2026: baseline é instrumento de medição, não função de usuário.

    Um botão "sem contexto" na tela convida a publicar como número do agente uma rodada feita sem
    o dicionário — que é justamente o COMPARADOR da fase, não o resultado dela.
    """
    fonte = CAMINHO_APP.read_text(encoding="utf-8")
    arvore = _arvore_do_app()
    textos = [
        no.value
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str)
    ]
    # "baseline" pode aparecer em comentário explicando por que NÃO existe; o que não pode é
    # aparecer em string que vá para a tela nem em argumento de widget.
    na_tela = [t for t in textos if "baseline" in t.lower()]
    assert na_tela == [], f"o app tem baseline na tela: {na_tela}"
    assert "contexto_texto=estado[" in fonte, "o app sempre manda o contexto estruturado"
