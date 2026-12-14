"""As respostas GRAVADAS do modo demonstração: como se escreve o arquivo e como se lê.

POR QUE ESTE MODO EXISTE
Publicar o app funcionando para qualquer pessoa exigiria credencial AWS de vida longa num servidor
público e a chave da API num serviço de terceiro, e qualquer visitante gastaria o crédito um clique
por vez. Foi por isso que o ADR 0010 deixou o app como "roda no Mac, para uma pessoa".

O modo demonstração resolve por outro caminho: ele não chama a AWS nem a API. Ele mostra quatro
respostas que já aconteceram, gravadas de uma execução real.

A REGRA QUE SEGURA TUDO: NADA AQUI É ESCRITO À MÃO
Toda resposta deste arquivo saiu do agente de verdade, com a identidade de verdade, consultando o
Athena de verdade. O texto, o SQL normalizado que foi executado, as linhas que voltaram, os bytes
varridos e o custo em dólar são os daquela execução. Resposta redigida por alguém, com a cara de
resposta do agente, seria registro fabricado, e nenhum rótulo conserta isso.

A tela diz, em faixa fixa, que as respostas são gravadas e em que data. Gravação rotulada é o que
um print ou um vídeo já seriam (o ADR 0010 previa os dois como plano B para o portfólio), com a
vantagem de ser clicável e de mostrar o SQL.

UM LUGAR SÓ PARA O FORMATO
`gravar()` e `carregar()` moram neste arquivo de propósito, embora quem grave seja um script e quem
leia seja o app. Duas definições do mesmo formato divergem, e aqui a divergência apareceria como
uma página pública mostrando campo vazio.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from include.llm import agente, athena

CAMINHO = Path(__file__).resolve().parent / "demo" / "respostas.json"

VERSAO_DO_FORMATO = 1


def _resultado_em_dicionario(resultado: athena.Resultado | None) -> dict[str, Any] | None:
    if resultado is None:
        return None
    return {
        "colunas": list(resultado.colunas),
        # As linhas entram inteiras. São poucas (uma, ou cinco no ranking) e é o dado que de fato
        # produziu a frase: guardar só a contagem deixaria o painel "Como esta resposta foi
        # produzida" com metade da evidência. É resultado agregado da TLC, que já é público.
        "linhas": [list(linha) for linha in resultado.linhas],
        "bytes_varridos": resultado.bytes_varridos,
        "milissegundos": resultado.milissegundos,
        "truncado": resultado.truncado,
    }


def _resultado_de_dicionario(cru: dict[str, Any] | None) -> athena.Resultado | None:
    if cru is None:
        return None
    return athena.Resultado(
        colunas=tuple(cru["colunas"]),
        linhas=tuple(tuple(linha) for linha in cru["linhas"]),
        bytes_varridos=cru["bytes_varridos"],
        milissegundos=cru["milissegundos"],
        # O identificador da execução no Athena NÃO é gravado: ele não acrescenta nada a quem lê a
        # demonstração e é identificador interno de uma conta. O que prova a execução é o resto.
        id_execucao="",
        truncado=cru["truncado"],
    )


def gravar(respostas: Sequence[agente.Resposta], caminho: Path = CAMINHO) -> Path:
    """Escreve as respostas de uma execução real. Chamado pelo `perguntar.py --gravar`."""
    conteudo = {
        "versao": VERSAO_DO_FORMATO,
        "gravado_em": date.today().isoformat(),
        "respostas": [
            {
                "pergunta": r.pergunta,
                "situacao": r.situacao,
                "texto": r.texto,
                "sql": r.sql,
                "motivo": r.motivo,
                "tentativas_de_sql": r.tentativas_de_sql,
                "resultado": _resultado_em_dicionario(r.resultado),
                "gasto": {
                    "entrada": r.gasto.entrada,
                    "escrita_cache": r.gasto.escrita_cache,
                    "leitura_cache": r.gasto.leitura_cache,
                    "saida": r.gasto.saida,
                    "chamadas": r.gasto.chamadas,
                },
            }
            for r in respostas
        ],
    }
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return caminho


def carregar(caminho: Path = CAMINHO) -> tuple[str, dict[str, agente.Resposta]]:
    """Devolve a data da gravação e as respostas por pergunta, prontas para a tela desenhar.

    O `agente.Resposta` é remontado inteiro, e não um dicionário solto, porque é ele que o
    `_mostrar()` do app sabe desenhar. Assim a tela da demonstração é, literalmente, a mesma tela
    do app vivo: um caminho de código só, e nada que exista apenas na versão pública.
    """
    if not caminho.is_file():
        raise FileNotFoundError(
            f"modo demonstração sem o arquivo de respostas ({caminho}). "
            "Grave com: python scripts/fase-6/perguntar.py --gravar <pergunta> ..."
        )

    cru = json.loads(caminho.read_text(encoding="utf-8"))
    if cru.get("versao") != VERSAO_DO_FORMATO:
        raise ValueError(
            f"respostas gravadas na versão {cru.get('versao')!r}, e este código lê a "
            f"{VERSAO_DO_FORMATO}. Grave de novo em vez de adivinhar o que mudou."
        )

    respostas = {
        r["pergunta"]: agente.Resposta(
            pergunta=r["pergunta"],
            situacao=r["situacao"],
            texto=r["texto"],
            sql=r["sql"],
            motivo=r["motivo"],
            tentativas_de_sql=r["tentativas_de_sql"],
            resultado=_resultado_de_dicionario(r["resultado"]),
            gasto=agente.Gasto(**r["gasto"]),
        )
        for r in cru["respostas"]
    }
    return cru["gravado_em"], respostas
