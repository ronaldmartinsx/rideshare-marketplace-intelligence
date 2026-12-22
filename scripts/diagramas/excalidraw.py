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


def _cruza(seg: tuple, caixa: dict, folga: float = 6) -> bool:
    """O segmento (x1,y1)-(x2,y2) passa por dentro da caixa?"""
    (x1, y1), (x2, y2) = seg
    cx1, cy1 = caixa["x"] - folga, caixa["y"] - folga
    cx2, cy2 = caixa["x"] + caixa["width"] + folga, caixa["y"] + caixa["height"] + folga
    if x1 == x2:                                   # segmento vertical
        return cx1 <= x1 <= cx2 and max(y1, y2) > cy1 and min(y1, y2) < cy2
    return cy1 <= y1 <= cy2 and max(x1, x2) > cx1 and min(x1, x2) < cx2


def _rota(origem: dict, destino: dict, obstaculos: list[dict]) -> list[tuple]:
    """Caminho em cotovelo que NÃO atravessa caixa nenhuma.

    POR QUE ISTO EXISTE: seta em diagonal entre colunas distantes passa por cima do que estiver no
    meio. O conserto é escolher um CORREDOR, que é o vão vertical entre duas colunas, descer ou
    subir por ele e só então entrar na caixa de destino. Qual corredor serve depende do desenho,
    então aqui todos são testados e fica o primeiro que não encosta em nada.
    """
    x1 = origem["x"] + origem["width"]
    y1 = origem["y"] + origem["height"] / 2
    x2 = destino["x"]
    y2 = destino["y"] + destino["height"] / 2
    outros = [c for c in obstaculos if c["id"] not in (origem["id"], destino["id"])]

    candidatos = []
    bordas = sorted({c["x"] + c["width"] for c in obstaculos if x1 <= c["x"] + c["width"] < x2})
    for borda in bordas:
        candidatos.append(borda + 36)
    candidatos += [x2 - 36, x1 + 36, (x1 + x2) / 2]

    for xc in candidatos:
        if not (x1 < xc < x2):
            continue
        caminho = [(x1, y1), (xc, y1), (xc, y2), (x2, y2)]
        segmentos = list(zip(caminho, caminho[1:]))
        if not any(_cruza(s, c) for s in segmentos for c in outros):
            return caminho
    return [(x1, y1), (x2, y2)]


def seta(origem: dict, destino: dict, tracejada=False, cor="#5B6B78",
         obstaculos: list[dict] | None = None) -> dict:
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

        # Tem caixa no caminho? Então a seta sai pela lateral, sobe (ou desce) por um corredor ao
        # lado da coluna e entra pela esquerda, igual às outras. Reto por cima de uma caixa é o
        # tipo de coisa que ninguém vê no editor e todo mundo vê no post.
        entre = [c for c in (obstaculos or [])
                 if c["id"] not in (origem["id"], destino["id"])
                 and abs(c["x"] - origem["x"]) < origem["width"] / 2
                 and min(y1, y2) < c["y"] + c["height"] and c["y"] < max(y1, y2)]
        if entre:
            corredor = min(origem["x"], destino["x"]) - 36
            ym_origem = origem["y"] + origem["height"] / 2
            ym_destino = destino["y"] + destino["height"] / 2
            caminho = [(origem["x"], ym_origem), (corredor, ym_origem),
                       (corredor, ym_destino), (destino["x"], ym_destino)]
            px, py = caminho[0]
            pontos = [[round(x - px, 2), round(y - py, 2)] for x, y in caminho]
            pontos[0] = [0, 0]
            s = _base("arrow", px - 8, py, 1, 1, None,
                      strokeColor=cor, strokeWidth=2,
                      strokeStyle="dashed" if tracejada else "solid",
                      roundness=None, points=pontos, lastCommittedPoint=None,
                      startArrowhead=None, endArrowhead="arrow",
                      startBinding={"elementId": origem["id"], "focus": 0, "gap": 8},
                      endBinding={"elementId": destino["id"], "focus": 0, "gap": 8},
                      elbowed=False)
            for alvo in (origem, destino):
                alvo["boundElements"] = (alvo.get("boundElements") or []) + [{"id": s["id"], "type": "arrow"}]
            return s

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

    caminho = _rota(origem, destino, obstaculos or [])
    (x1, y1), (xf, yf) = caminho[0], caminho[-1]
    pontos = [[round(x - x1, 2), round(y - y1, 2)] for x, y in caminho]
    pontos[0] = [0, 0]
    pontos[-1] = [round(xf - x1 - 8, 2), round(yf - y1, 2)]
    # Arredondamento SÓ na seta reta. Num cotovelo de 180 graus, a curva vira um laço que parece
    # defeito. Canto vivo é o que se espera de uma seta que contorna.
    s = _base("arrow", x1 + 8, y1, max(xf - x1 - 16, 1), yf - y1, None,
              strokeColor=cor, strokeWidth=2,
              strokeStyle="dashed" if tracejada else "solid",
              roundness={"type": 2} if len(pontos) == 2 else None,
              points=pontos,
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
