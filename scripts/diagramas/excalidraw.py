"""Monta arquivos .excalidraw por código, com os ícones oficiais das bibliotecas.

POR QUE ISTO EXISTE
Um `.excalidraw` é JSON: uma lista de elementos (retângulo, texto, linha, elipse) com posição,
cor e grupo. Então dá para montar o desenho inteiro por código, inclusive os ícones, em vez de
arrastar caixa por caixa no site. O Mermaid importado resolve o layout, mas chega sem ícone; aqui
o ícone já vem posicionado dentro da caixa.

COMO OS ÍCONES ENTRAM
As bibliotecas de `libraries.excalidraw.com` são `.excalidrawlib`, que é o mesmo JSON com uma lista
de itens. Este módulo lê o item pelo nome, mede a caixa dele, redimensiona para a altura pedida e
reposiciona. Nenhum ícone é desenhado aqui: eles são dos autores das bibliotecas.

O QUE QUEBRA SEM ISTO
Nada do projeto. É ferramenta de documentação: sem ela, o desenho com ícones vira trabalho manual
no site, que é o que este arquivo substitui.
"""

from __future__ import annotations

import json
import random
import urllib.request
from pathlib import Path

# As fontes do Excalidraw, pelos ids do código-fonte deles (packages/common/src/constants.ts).
# A 5 é a de escrita à mão, padrão do editor e a mesma dos diagramas do ecommerce-databricks.
FONTES = {
    "virgil": 1,        # escrita à mão, a antiga
    "helvetica": 2,     # sem serifa, neutra
    "cascadia": 3,      # monoespaçada, de código
    "excalifont": 5,    # escrita à mão, a atual
    "nunito": 6,        # sem serifa, arredondada
    "lilita": 7,        # display, pesada
    "comic": 8,         # quadrinhos
    "liberation": 9,    # sem serifa, clone da Arial
    "assistant": 10,    # sem serifa
}
FONTE = FONTES["excalifont"]   # trocado pelo gerar.py, com --fonte


def usar_fonte(nome: str) -> None:
    """Troca a fonte de todo o desenho. Tamanhos: 20 na moldura, 16 no título, 14 no detalhe."""
    global FONTE
    if nome not in FONTES:
        raise SystemExit(f"fonte {nome!r} não existe. Opções: {', '.join(FONTES)}")
    FONTE = FONTES[nome]
LARG_CARACTERE = 0.55          # fator grosseiro de largura; só afeta a caixa de seleção do texto

BIBLIOTECAS = {
    "aws": "childishgirl/aws-architecture-icons",
    "dados": "chuqbach/data-platform",
    "microsoft": "zesty-lemur/microsoft-apps",
}


def _id(prefixo: str = "e") -> str:
    return f"{prefixo}{random.randint(10**12, 10**13 - 1)}"


def _base(tipo: str, x: float, y: float, w: float, h: float, grupo: str | None, **extra) -> dict:
    el = {
        "id": extra.pop("id", _id()),
        "type": tipo,
        "x": round(x, 2), "y": round(y, 2),
        "width": round(w, 2), "height": round(h, 2),
        "angle": 0,
        "strokeColor": extra.pop("strokeColor", "#1e1e1e"),
        "backgroundColor": extra.pop("backgroundColor", "transparent"),
        "fillStyle": extra.pop("fillStyle", "solid"),
        "strokeWidth": extra.pop("strokeWidth", 2),
        "strokeStyle": extra.pop("strokeStyle", "solid"),
        "roughness": extra.pop("roughness", 1),
        "opacity": extra.pop("opacity", 100),
        "groupIds": [grupo] if grupo else [],
        "frameId": None,
        "roundness": extra.pop("roundness", None),
        "seed": random.randint(1, 2**31),
        "version": 1,
        "versionNonce": random.randint(1, 2**31),
        "isDeleted": False,
        "boundElements": extra.pop("boundElements", None),
        "updated": 1,
        "link": None,
        "locked": False,
    }
    el.update(extra)
    return el


def retangulo(x, y, w, h, preenche, traco, grupo=None, **extra) -> dict:
    return _base("rectangle", x, y, w, h, grupo,
                 backgroundColor=preenche, strokeColor=traco,
                 roundness={"type": 3}, **extra)


def texto(x, y, conteudo, tamanho, cor, grupo=None, negrito_falso=False) -> dict:
    linhas = conteudo.split("\n")
    w = max(len(linha) for linha in linhas) * tamanho * LARG_CARACTERE
    h = len(linhas) * tamanho * 1.25
    return _base("text", x, y, w, h, grupo,
                 strokeColor=cor, strokeWidth=1,
                 text=conteudo, originalText=conteudo,
                 fontSize=tamanho, fontFamily=FONTE,  # FONTE é lida aqui, depois do usar_fonte()
                 textAlign="left", verticalAlign="top",
                 containerId=None, lineHeight=1.25, autoResize=True)


def seta(origem: dict, destino: dict, tracejada=False, cor="#5B6B78") -> dict:
    """Liga duas caixas. Se elas estão na mesma coluna, a seta desce em vez de atravessar."""
    mesma_coluna = abs(origem["x"] - destino["x"]) < origem["width"] / 2
    if mesma_coluna:
        desce = destino["y"] > origem["y"]
        x1 = origem["x"] + origem["width"] / 2
        x2 = destino["x"] + destino["width"] / 2
        # Para cima ou para baixo: a seta sempre sai de uma borda e chega na borda de frente.
        y1 = origem["y"] + origem["height"] if desce else origem["y"]
        y2 = destino["y"] if desce else destino["y"] + destino["height"]
        comprimento = (y2 - y1) - (16 if desce else -16)
        s = _base("arrow", x1, y1 + (8 if desce else -8), x2 - x1, comprimento, None,
                  strokeColor=cor, strokeWidth=2,
                  strokeStyle="dashed" if tracejada else "solid",
                  roundness={"type": 2},
                  points=[[0, 0], [round(x2 - x1, 2), round(comprimento, 2)]],
                  lastCommittedPoint=None,
                  startArrowhead=None, endArrowhead="arrow",
                  startBinding={"elementId": origem["id"], "focus": 0, "gap": 8},
                  endBinding={"elementId": destino["id"], "focus": 0, "gap": 8},
                  elbowed=False)
        for alvo in (origem, destino):
            alvo["boundElements"] = (alvo.get("boundElements") or []) + [{"id": s["id"], "type": "arrow"}]
        return s

    x1, y1 = origem["x"] + origem["width"], origem["y"] + origem["height"] / 2
    x2, y2 = destino["x"], destino["y"] + destino["height"] / 2
    s = _base("arrow", x1 + 8, y1, max(x2 - x1 - 16, 1), y2 - y1, None,
              strokeColor=cor, strokeWidth=2,
              strokeStyle="dashed" if tracejada else "solid",
              roundness={"type": 2},
              points=[[0, 0], [round(max(x2 - x1 - 16, 1), 2), round(y2 - y1, 2)]],
              lastCommittedPoint=None,
              startArrowhead=None, endArrowhead="arrow",
              startBinding={"elementId": origem["id"], "focus": 0, "gap": 8},
              endBinding={"elementId": destino["id"], "focus": 0, "gap": 8},
              elbowed=False)
    for alvo in (origem, destino):
        alvo["boundElements"] = (alvo.get("boundElements") or []) + [{"id": s["id"], "type": "arrow"}]
    return s


# ---------------------------------------------------------------------------
# Ícones das bibliotecas
# ---------------------------------------------------------------------------
def _caminho_cache(pasta: Path, apelido: str) -> Path:
    return pasta / f"{apelido}.excalidrawlib"


def carregar_bibliotecas(pasta: Path) -> dict:
    """Baixa (uma vez) e lê as bibliotecas. O cache fica fora do Git."""
    pasta.mkdir(parents=True, exist_ok=True)
    libs = {}
    for apelido, caminho_remoto in BIBLIOTECAS.items():
        arquivo = _caminho_cache(pasta, apelido)
        if not arquivo.exists():
            url = f"https://libraries.excalidraw.com/libraries/{caminho_remoto}.excalidrawlib"
            print(f"baixando {apelido} de {url}")
            urllib.request.urlretrieve(url, arquivo)  # noqa: S310
        libs[apelido] = json.loads(arquivo.read_text(encoding="utf-8"))
    return libs


def _medir(elementos: list[dict]) -> tuple[float, float, float, float]:
    xs, ys, x2s, y2s = [], [], [], []
    for e in elementos:
        pts = e.get("points") or [[0, 0]]
        px = [p[0] for p in pts]
        py = [p[1] for p in pts]
        xs.append(e["x"] + min(px))
        ys.append(e["y"] + min(py))
        x2s.append(e["x"] + max(max(px), e.get("width", 0)))
        y2s.append(e["y"] + max(max(py), e.get("height", 0)))
    return min(xs), min(ys), max(x2s) - min(xs), max(y2s) - min(ys)


def icone(libs: dict, biblioteca: str, nome: str, x: float, y: float, altura: float,
          grupo: str, largura_max: float = 130) -> list[dict]:
    """Uma cópia do ícone, encaixada numa caixa de `largura_max` x `altura`, colada em (x, y).

    POR QUE LIMITAR A LARGURA TAMBÉM: vários itens das bibliotecas trazem o NOME ao lado do
    desenho (o do Iceberg tem 337 de largura para 67 de altura). Escalar só pela altura faz esse
    nome atravessar a caixa inteira e cobrir o título. Com as duas medidas, o ícone cabe sempre.
    """
    itens = libs[biblioteca]["libraryItems"]
    achado = next((i for i in itens if (i.get("name") or "").lower() == nome.lower()), None)
    if achado is None:
        disponiveis = ", ".join(sorted((i.get("name") or "?") for i in itens)[:12])
        raise SystemExit(f"ícone {nome!r} não existe em {biblioteca!r}. Alguns: {disponiveis}")

    origem = achado["elements"]
    ox, oy, ow, oh = _medir(origem)
    k = min(altura / oh, largura_max / ow)
    saida = []
    for e in origem:
        novo = json.loads(json.dumps(e))
        novo["id"] = _id("ic")
        novo["x"] = round((e["x"] - ox) * k + x, 2)
        novo["y"] = round((e["y"] - oy) * k + y, 2)
        novo["width"] = round(e.get("width", 0) * k, 2)
        novo["height"] = round(e.get("height", 0) * k, 2)
        if e.get("points"):
            novo["points"] = [[round(p[0] * k, 2), round(p[1] * k, 2)] for p in e["points"]]
        if e["type"] == "text":
            novo["fontSize"] = max(round(e.get("fontSize", 16) * k, 1), 6)
        novo["groupIds"] = [grupo]
        novo["boundElements"] = None
        novo["seed"] = random.randint(1, 2**31)
        novo["versionNonce"] = random.randint(1, 2**31)
        novo.pop("index", None)
        saida.append(novo)
    return saida


def largura_do_icone(libs: dict, biblioteca: str, nome: str, altura: float) -> float:
    itens = libs[biblioteca]["libraryItems"]
    achado = next(i for i in itens if (i.get("name") or "").lower() == nome.lower())
    _, _, ow, oh = _medir(achado["elements"])
    return ow * (altura / oh)


# ---------------------------------------------------------------------------
# A cena
# ---------------------------------------------------------------------------
def cena(elementos: list[dict]) -> dict:
    """Índice fracionário em ordem de criação: o primeiro elemento fica embaixo."""
    for n, e in enumerate(elementos):
        e["index"] = f"a{n:04d}"
    return {
        "type": "excalidraw",
        "version": 2,
        "source": "https://github.com/ronaldmartinsx/rideshare-marketplace-intelligence",
        "elements": elementos,
        "appState": {"viewBackgroundColor": "#ffffff", "gridSize": 20},
        "files": {},
    }


def salvar(elementos: list[dict], destino: Path) -> None:
    destino.write_text(json.dumps(cena(elementos), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"escrito: {destino}  ({len(elementos)} elementos)")
