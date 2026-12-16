"""Gera os dois .excalidraw da arquitetura, com os ícones oficiais já posicionados.

Uso, da raiz do repositório:

    uv run --no-project python scripts/diagramas/gerar.py

As bibliotecas de ícones são baixadas uma vez para `docs/diagramas/.bibliotecas/` (fora do Git).
Depois é só abrir o `.excalidraw` em excalidraw.com e exportar o PNG em escala 2x.

O LAYOUT É UMA GRADE: cada caixa diz em que coluna e em que linha fica, e o resto é conta. Mudar o
desenho é mudar a tabela de caixas, não arrastar retângulo.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excalidraw as ex  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "docs" / "diagramas"
CACHE = DESTINO / ".bibliotecas"

COL, LIN = 340, 210          # passo da grade
LARG, ALT = 268, 158         # tamanho da caixa
MARGEM_MOLDURA = 26

# A mesma paleta dos arquivos .mmd, para os dois formatos combinarem.
P = {
    "fonte":   ("#F1F3F5", "#868E96", "#343A40"),
    "processo": ("#E7F5FF", "#1C7ED6", "#1864AB"),
    "bronze":  ("#FFE8CC", "#D9480F", "#862E0A"),
    "silver":  ("#E9ECEF", "#495057", "#212529"),
    "gold":    ("#FFF3BF", "#E67700", "#7A4B00"),
    "teste":   ("#EBFBEE", "#2F9E44", "#2B8A3E"),
    "modelo":  ("#E6FCF5", "#0CA678", "#087F5B"),
    "consumo": ("#F3F0FF", "#7048E8", "#5F3DC4"),
    "pessoa":  ("#FFF0F6", "#C2255C", "#A61E4D"),
}


def montar(caixas: list[dict], molduras: list[dict], ligacoes: list[tuple],
           libs: dict) -> list[dict]:
    """Molduras primeiro (ficam atrás), depois caixas, depois setas."""
    pos = {}
    for c in caixas:
        pos[c["id"]] = (40 + c["col"] * COL, 120 + c["lin"] * LIN)

    fundo, frente = [], []

    for m in molduras:
        xs = [pos[i][0] for i in m["caixas"]]
        ys = [pos[i][1] for i in m["caixas"]]
        x, y = min(xs) - MARGEM_MOLDURA, min(ys) - MARGEM_MOLDURA - 34
        w = max(xs) + LARG + MARGEM_MOLDURA - x
        h = max(ys) + ALT + MARGEM_MOLDURA - y
        # Título que vaza da moldura é defeito visível só no PNG. Alargar a moldura encostaria na
        # vizinha, então aqui o conserto é avisar: quem escreve o título encurta.
        cabe = int((w - 28) / (20 * ex.LARG_CARACTERE))
        if len(m["titulo"]) > cabe:
            print(f'  ⚠ título longo: {m["titulo"]!r} tem {len(m["titulo"])} caracteres e cabem {cabe}')
        fundo.append(ex.retangulo(x, y, w, h, m["preenche"], m["traco"], strokeWidth=1))
        fundo.append(ex.texto(x + 14, y + 8, m["titulo"], 20, m["traco"]))

    por_id = {}
    for c in caixas:
        x, y = pos[c["id"]]
        preenche, traco, cor_texto = P[c["cor"]]
        grupo = ex._id("g")
        caixa = ex.retangulo(x, y, LARG, ALT, preenche, traco, grupo, id=c["id"])
        frente.append(caixa)
        por_id[c["id"]] = caixa

        topo = y + 14
        if c.get("icones"):                       # dois lado a lado, quando a caixa fala de dois
            for n, (biblioteca, nome) in enumerate(c["icones"]):
                frente += ex.icone(libs, biblioteca, nome, x + 16 + n * 110, topo, 46, grupo,
                                   largura_max=100)
        elif c.get("icone"):
            biblioteca, nome = c["icone"]
            frente += ex.icone(libs, biblioteca, nome, x + 16, topo, 46, grupo, largura_max=150)
        else:
            frente.append(ex.texto(x + 16, topo, c["emoji"], 32, cor_texto, grupo))

        frente.append(ex.texto(x + 16, y + 68, c["titulo"], 16, cor_texto, grupo))
        if c.get("detalhe"):
            frente.append(ex.texto(x + 16, y + 92, c["detalhe"], 14, traco, grupo))

    caixas_desenhadas = list(por_id.values())
    setas = [ex.seta(por_id[a], por_id[b], tracejada, obstaculos=caixas_desenhadas)
             for a, b, tracejada in ligacoes]
    return fundo + frente + setas


# ---------------------------------------------------------------------------
# Diagrama técnico
# ---------------------------------------------------------------------------
def tecnico(libs):
    caixas = [
        {"id": "tlc", "col": 0, "lin": 0, "cor": "fonte", "emoji": "🚕",
         "titulo": "TLC de Nova York", "detalhe": "um Parquet por mês\n34 meses, 695 mi de corridas"},
        {"id": "clima", "col": 0, "lin": 1, "cor": "fonte", "emoji": "🌦️",
         "titulo": "Open-Meteo", "detalhe": "clima de hora em hora\nem Manhattan"},

        {"id": "dags", "col": 1, "lin": 0, "cor": "processo", "icone": ("dados", "Airflow"),
         "titulo": "2 DAGs", "detalhe": "corridas e clima\ntodo mês, sozinhas"},
        {"id": "contrato", "col": 1, "lin": 1, "cor": "processo", "emoji": "🔒",
         "titulo": "Contrato de schema", "detalhe": "tipo diferente vai\npara a quarentena"},
        {"id": "manifesto", "col": 1, "lin": 2, "cor": "processo", "icone": ("dados", "Iceberg"),
         "titulo": "Manifesto", "detalhe": "ETag e SHA-256\nde cada versão"},

        {"id": "bronze", "col": 2, "lin": 0, "cor": "bronze", "icone": ("aws", "S3"),
         "titulo": "Bronze", "detalhe": "como chegou, imutável\nversionada por ingestão"},
        {"id": "silver", "col": 3, "lin": 0, "cor": "silver", "icone": ("dados", "Iceberg"),
         "titulo": "Silver", "detalhe": "uma corrida, uma linha\nchave por hash"},
        {"id": "gold", "col": 4, "lin": 0, "cor": "gold", "icone": ("dados", "dbt"),
         "titulo": "Gold", "detalhe": "18 models\ndimensões e fatos"},
        {"id": "athena", "col": 4, "lin": 1, "cor": "gold", "icones": [("aws", "Glue"), ("aws", "Athena")],
         "titulo": "Glue e Athena", "detalhe": "catálogo e consulta\nteto de bytes por query"},
        {"id": "testes", "col": 4, "lin": 2, "cor": "teste", "emoji": "✅",
         "titulo": "109 testes do dbt", "detalhe": "e o registro de cada\nmês construído"},

        {"id": "ml", "col": 5, "lin": 0, "cor": "modelo", "emoji": "🤖",
         "titulo": "LightGBM", "detalhe": "demanda por hora e zona\noutubro: errou 2,43%"},

        {"id": "pbi", "col": 6, "lin": 0, "cor": "consumo", "icone": ("dados", "PowerBI"),
         "titulo": "Relatório", "detalhe": "uma página\ncinco perguntas de negócio"},
        {"id": "agente", "col": 6, "lin": 1, "cor": "consumo", "emoji": "💬",
         "titulo": "Agente NL2SQL", "detalhe": "pergunta em português\n3 camadas de guardrail"},
        {"id": "resumo", "col": 6, "lin": 2, "cor": "consumo", "emoji": "📝",
         "titulo": "Resumo mensal", "detalhe": "número em SQL\no modelo só redige"},

        {"id": "pessoa", "col": 7, "lin": 1, "cor": "pessoa", "emoji": "👔",
         "titulo": "Quem decide", "detalhe": "operação e preço"},

        {"id": "ci", "col": 3, "lin": 2, "cor": "teste", "emoji": "🧪",
         "titulo": "CI no GitHub", "detalhe": "388 testes, lint e dbt\na cada pull request"},
    ]
    molduras = [
        {"titulo": "🌐 Fontes públicas", "caixas": ["tlc", "clima"], "preenche": "#F8F9FA", "traco": "#ADB5BD"},
        {"titulo": "⚙️ Ingestão · Airflow", "caixas": ["dags", "contrato", "manifesto"],
         "preenche": "#F4FAFF", "traco": "#74C0FC"},
        {"titulo": "🥉 Bronze", "caixas": ["bronze"], "preenche": "#FFF4E6", "traco": "#FFA94D"},
        {"titulo": "🥈 Silver", "caixas": ["silver"], "preenche": "#F8F9FA", "traco": "#868E96"},
        {"titulo": "🥇 Gold · dbt + Iceberg", "caixas": ["gold", "athena", "testes"],
         "preenche": "#FFF9DB", "traco": "#FCC419"},
        {"titulo": "📊 Consumo", "caixas": ["pbi", "agente", "resumo"], "preenche": "#F8F7FF", "traco": "#B197FC"},
    ]
    ligacoes = [
        ("tlc", "dags", False), ("clima", "dags", False),
        ("contrato", "dags", True), ("manifesto", "dags", True),
        ("dags", "bronze", False), ("bronze", "silver", False), ("silver", "gold", False),
        ("gold", "athena", True), ("athena", "testes", True),
        ("gold", "ml", False), ("athena", "pbi", False), ("athena", "agente", False),
        ("athena", "resumo", False), ("ml", "pbi", False),
        ("pbi", "pessoa", False), ("agente", "pessoa", False), ("resumo", "pessoa", False),
        ("ci", "silver", True),
    ]
    return montar(caixas, molduras, ligacoes, libs)


# ---------------------------------------------------------------------------
# Diagrama de negócio
# ---------------------------------------------------------------------------
def negocio(libs):
    caixas = [
        {"id": "corridas", "col": 0, "lin": 0, "cor": "fonte", "emoji": "🚕",
         "titulo": "Corridas de aplicativo", "detalhe": "Uber e Lyft em Nova York\ndados abertos da prefeitura"},
        {"id": "clima", "col": 0, "lin": 1, "cor": "fonte", "emoji": "🌦️",
         "titulo": "Clima da cidade", "detalhe": "hora a hora"},

        {"id": "coleta", "col": 1, "lin": 0, "cor": "processo", "emoji": "🚚",
         "titulo": "1. Coleta", "detalhe": "todo mês, sozinha\narquivo torto fica de fora"},
        {"id": "organiza", "col": 2, "lin": 0, "cor": "processo", "emoji": "🧹",
         "titulo": "2. Organização", "detalhe": "uma corrida, uma linha\nnada é apagado"},
        {"id": "confere", "col": 3, "lin": 0, "cor": "teste", "emoji": "✅",
         "titulo": "3. Conferência", "detalhe": "109 verificações\no mês só vale se passarem"},
        {"id": "preve", "col": 4, "lin": 0, "cor": "modelo", "emoji": "🔮",
         "titulo": "4. Previsão", "detalhe": "quantas corridas no mês que vem\nem cada zona e hora"},

        {"id": "painel", "col": 5, "lin": 0, "cor": "consumo", "icone": ("dados", "PowerBI"),
         "titulo": "Painel", "detalhe": "onde falta carro\ne quanto sobra por corrida"},
        {"id": "assistente", "col": 5, "lin": 1, "cor": "consumo", "emoji": "💬",
         "titulo": "Assistente", "detalhe": "pergunte em português\nele mostra a conta"},
        {"id": "resumo", "col": 5, "lin": 2, "cor": "consumo", "emoji": "📝",
         "titulo": "Resumo do mês", "detalhe": "escrito sozinho\ncom os números conferidos"},

        {"id": "pessoa", "col": 6, "lin": 1, "cor": "pessoa", "emoji": "👔",
         "titulo": "Quem decide", "detalhe": "operação e preço"},
    ]
    molduras = [
        {"titulo": "💡 Respostas prontas", "caixas": ["painel", "assistente", "resumo"],
         "preenche": "#F8F7FF", "traco": "#B197FC"},
    ]
    ligacoes = [
        ("corridas", "coleta", False), ("clima", "coleta", False),
        ("coleta", "organiza", False), ("organiza", "confere", False), ("confere", "preve", False),
        ("preve", "painel", False), ("confere", "assistente", False), ("confere", "resumo", False),
        ("painel", "pessoa", False), ("assistente", "pessoa", False), ("resumo", "pessoa", False),
    ]
    return montar(caixas, molduras, ligacoes, libs)


if __name__ == "__main__":
    # python3 scripts/diagramas/gerar.py --fonte nunito
    if "--fonte" in sys.argv:
        ex.usar_fonte(sys.argv[sys.argv.index("--fonte") + 1].lower())
    print(f"fonte: {ex.FONTE} (ids em excalidraw.FONTES)")
    libs = ex.carregar_bibliotecas(CACHE)

    # SEMENTE FIXA, um arquivo gerado tem de ser igual se nada mudou. Sem isto, cada execução
    # sorteia ids e sementes novos, o diff do Git acusa 900 linhas trocadas e ninguém consegue ver
    # o que realmente mudou no desenho. É a mesma regra do backtest da Fase 5.
    import random
    random.seed("rideshare-tecnica")
    ex.salvar(tecnico(libs), DESTINO / "arquitetura_tecnica.excalidraw")
    random.seed("rideshare-negocio")
    ex.salvar(negocio(libs), DESTINO / "arquitetura_negocio.excalidraw")
