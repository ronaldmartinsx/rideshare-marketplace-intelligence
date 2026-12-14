"""Gera o gate de uma fase em três saídas, de UM arquivo-fonte só (ADR 0027).

POR QUE ELE EXISTE
O gate vive em dois lugares: o `.md` do repositório e a página clicável que vira artifact. Duas
cópias do mesmo texto divergem, e esta fase gastou um dia inteiro consertando exatamente isso (o chip
do app anunciando um recorte que o Anexo A desmentia). Aqui as perguntas moram num arquivo só, e as
três saídas nascem dele.

POR QUE A FONTE FICA FORA DO REPOSITÓRIO
Porque ela tem o gabarito. Prova com gabarito à mão não mede nada, e é a mesma regra das dez
perguntas-ouro lacradas. A fonte é um .py com uma lista `Q`, onde cada item é
`(parte, enunciado, [quatro alternativas], indice_da_certa)`.

Uso:
    python scripts/gate/gerar_gate.py --fase 6 --fonte /caminho/fora/do/git/fonte_fase_6.py

Saídas:
    docs/guias/gate-fase-N.md      (no repositório, sem gabarito)
    docs/guias/gate-fase-N.html    (no repositório, sem gabarito; é o que vai para o artifact)
    <pasta da fonte>/gabarito-gate-fase-N.md   (FORA do repositório)
"""

from __future__ import annotations

import argparse
import json
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
LETRAS = "ABCD"


def ler_fonte(caminho: Path) -> list[tuple]:
    """Lê a lista `Q` do arquivo-fonte, sem importá-lo como módulo do projeto."""
    espaco = runpy.run_path(str(caminho))
    questoes = espaco.get("Q")
    if not questoes:
        raise SystemExit(f"{caminho} não tem uma lista Q com as questões.")
    for i, (_, enunciado, alternativas, certa) in enumerate(questoes, start=1):
        if len(alternativas) != 4:
            raise SystemExit(f"questão {i} não tem 4 alternativas")
        if not 0 <= certa < 4:
            raise SystemExit(f"questão {i} tem índice de resposta fora de 0..3")
        if not enunciado.strip():
            raise SystemExit(f"questão {i} está sem enunciado")
    return questoes


def conferir_distribuicao(questoes: list[tuple]) -> None:
    """A letra certa não pode se concentrar numa só: prova assim se chuta.

    Isto nasceu de um defeito meu, em 13/12/2026: a primeira versão das 20 da Fase 6 tinha 12
    respostas na letra B. Um gate que se passa chutando a mesma letra não mede nada, e o defeito é
    invisível para quem escreveu uma questão de cada vez.
    """
    contagem = {letra: 0 for letra in LETRAS}
    for *_, certa in questoes:
        contagem[LETRAS[certa]] += 1
    teto = max(4, round(len(questoes) * 0.4))
    piores = [f"{letra}={n}" for letra, n in contagem.items() if n > teto]
    if piores:
        raise SystemExit(
            f"a letra certa está concentrada ({', '.join(piores)}, teto {teto} de {len(questoes)}). "
            "Reordene as alternativas antes de gerar."
        )
    print("distribuição das respostas:", " ".join(f"{k}={v}" for k, v in contagem.items()))


def escrever_markdown(fase: int, questoes: list[tuple]) -> Path:
    partes: list[str] = [f"""# Gate de domínio — Fase {fase} (múltipla escolha)

- **Para quê:** o Apêndice C da spec. A fase não fecha sem este gate.
- **Formato:** {len(questoes)} questões de múltipla escolha, uma alternativa certa em cada
  ([ADR 0027](../adr/0027-gate-de-dominio-em-multipla-escolha.md)).
- **Como responder:** pela página clicável (`gate-fase-{fase}.html`, publicada como artifact) ou numa
  linha só no chat: `1C 2A 3D ...`. Sem olhar o repositório.
- **Gabarito:** fora do repositório até a resposta acontecer.
- **As alternativas erradas são os erros reais da fase**, tirados do registro de aprendizado: quem não
  entendeu o assunto não elimina por eliminação.

> Gerado por `scripts/gate/gerar_gate.py`. Não edite este arquivo à mão: edite a fonte e gere de novo,
> senão a página e o `.md` passam a dizer coisas diferentes.
"""]
    parte_atual = None
    for i, (parte, enunciado, alternativas, _) in enumerate(questoes, start=1):
        if parte != parte_atual:
            partes.append(f"\n---\n\n## {parte}\n")
            parte_atual = parte
        partes.append(f"\n**{i}.** {enunciado}\n")
        for letra, alternativa in zip(LETRAS, alternativas):
            partes.append(f"- **{letra})** {alternativa}")
        partes.append("")
    partes.append("""
---

## Resultado

- [ ] Passou: a fase pode fechar.
- [ ] Revisar: listar os tópicos e repetir a aula com outra analogia.

> A avaliação, o gabarito e a nota entram aqui depois de você responder.
""")
    destino = RAIZ / f"docs/guias/gate-fase-{fase}.md"
    destino.write_text("\n".join(partes), encoding="utf-8")
    return destino


def escrever_pagina(fase: int, questoes: list[tuple]) -> Path:
    """A página clicável. O molde fica em `scripts/gate/molde.html`, com `__DADOS__` no lugar do JSON.

    A página NÃO recebe o gabarito: ela só registra o clique e monta a linha de respostas. Quem
    corrige é o Claude, no chat, com o gabarito que ficou fora do Git.
    """
    dados = [
        {"parte": parte, "enunciado": enunciado, "alternativas": list(alternativas)}
        for parte, enunciado, alternativas, _ in questoes
    ]
    molde = (Path(__file__).resolve().parent / "molde.html").read_text(encoding="utf-8")
    pagina = molde.replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
    pagina = pagina.replace("__FASE__", str(fase))
    destino = RAIZ / f"docs/guias/gate-fase-{fase}.html"
    destino.write_text(pagina, encoding="utf-8")
    return destino


def escrever_gabarito(fase: int, questoes: list[tuple], pasta: Path) -> Path:
    chave = " · ".join(f"{i} {LETRAS[q[3]]}" for i, q in enumerate(questoes, start=1))
    destino = pasta / f"gabarito-gate-fase-{fase}.md"
    destino.write_text(
        f"# Gabarito do gate da Fase {fase} (fora do Git, de propósito)\n\n{chave}\n\n"
        "Abrir este arquivo antes de responder é o mesmo que o Claude ter lido as perguntas lacradas.\n",
        encoding="utf-8",
    )
    return destino


def main() -> int:
    a = argparse.ArgumentParser(description="Gera o gate de uma fase: .md, página e gabarito.")
    a.add_argument("--fase", type=int, required=True)
    a.add_argument("--fonte", type=Path, required=True,
                   help="arquivo .py FORA do repositório, com a lista Q (inclui o gabarito)")
    args = a.parse_args()

    if RAIZ in args.fonte.resolve().parents:
        raise SystemExit(
            f"a fonte está DENTRO do repositório ({args.fonte}). Ela tem o gabarito: "
            "mova para fora antes de gerar."
        )

    questoes = ler_fonte(args.fonte)
    conferir_distribuicao(questoes)
    md = escrever_markdown(args.fase, questoes)
    pagina = escrever_pagina(args.fase, questoes)
    gabarito = escrever_gabarito(args.fase, questoes, args.fonte.resolve().parent)

    print(f"{len(questoes)} questões")
    print("md:      ", md.relative_to(RAIZ))
    print("página:  ", pagina.relative_to(RAIZ))
    print("gabarito:", gabarito, "(fora do repositório)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
