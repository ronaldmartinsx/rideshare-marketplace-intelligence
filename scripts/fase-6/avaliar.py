"""Mede a acurácia do agente nas perguntas-ouro, por família (Fase 6, passo 4).

ATENÇÃO: ESTE SCRIPT GASTA DINHEIRO. Até 3 chamadas ao claude-opus-5-5 por pergunta, mais a
varredura do Athena. Nas 20 abertas, ~$0,21 com cache morno (medição de 30/11/2026). Pede
confirmação antes de começar e mostra o teto.

POR QUE ELE EXISTE
Os 190 testes automáticos provam que o agente OBEDECE. Nenhum prova que ele ACERTA — um SQL
impecável sobre a tabela errada passa nas 6 regras do guardrail. Este script é o backtest do
agente, do mesmo jeito que o da Fase 5 era o backtest do modelo de demanda.

O LACRE É REQUISITO DE DESENHO, NÃO OPÇÃO
Rodar nas 10 lacradas e colar a saída no chat **quebraria o lacre**: a resposta do agente
("Em agosto de 2026 foram 20.491.199 corridas") revela a pergunta. Por isso existe `--lacrado`:
o terminal mostra só `id · veredito · nota`, e todo o detalhe (pergunta, SQL, resposta) vai para
um arquivo local que o `.gitignore` ignora e que o Ronald lê sozinho.
Ver docs/perguntas-ouro-abertas.md, Seção 2, e a decisão dele de 30/11/2026.

A MÁQUINA PROPÕE, A PESSOA DECIDE
Comparar número com texto corrido tem limite. Quatro casos este script NÃO julga sozinho:
  - a nota 0,5 da M06, que exige ler se o agente DECLAROU a limitação;
  - a F02, que aceita dois desfechos diferentes (recusar ou responder parcial declarado);
  - a família C (conceito), em que o gabarito é uma explicação, e explicação certa pode ser
    escrita de vinte jeitos — a de RECUSA é a exceção, e essa a máquina julga;
  - qualquer divergência numérica, que pode ser erro do agente ou texto escrito de outro jeito.
Nesses casos o veredito sai como **CONFERIR** e entra na conta como pendente, nunca como acerto.
Script de avaliação que se dá nota é o mesmo defeito de ajustar o prompt contra a prova.

Uso:
    cd /Users/ronald/Downloads/rideshare-marketplace-intelligence
    uv run --no-project --with "sqlglot==30.23.0" --with "PyYAML==6.0.3" \\
        --with "anthropic==2.14.0" --with boto3 \\
        python scripts/fase-6/avaliar.py --seco          # de graça: só confere o parsing
        python scripts/fase-6/avaliar.py                 # as 20 abertas (GASTA)
        python scripts/fase-6/avaliar.py --so M01 G02     # duas perguntas (GASTA pouco)
        python scripts/fase-6/avaliar.py --lacrado        # as 10 lacradas, saída cega (GASTA)
        python scripts/fase-6/avaliar.py --baseline       # sem contexto estruturado (GASTA)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _comum  # noqa: E402

from include.llm import agente, config  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
ABERTAS = RAIZ / "docs" / "perguntas-ouro-abertas.md"

# AS DUAS GRAFIAS DO ARQUIVO LACRADO, e por que o script aceita as duas.
#
# Em 30/11/2026 o arquivo apareceu como `perguntas_ouro_lacradas.md` (sublinhados) enquanto o
# .gitignore tinha só a grafia com hífens — e um `git add -A` o teria commitado num repositório
# PÚBLICO. O conserto daquele dia foi o padrão largo `docs/*lacrad*`, que cobre as duas.
#
# Em 03/12/2026 a mesma grafia morde de novo, do outro lado: o arquivo no disco é o com
# sublinhados, e o script procurava o com hífens. Ele diria "não achei as lacradas" com o arquivo
# ali, pronto. Então o script passa a procurar as duas — e a PARAR se as duas existirem, porque
# qual delas é o gabarito de verdade não é coisa para um script adivinhar.
LACRADAS_POSSIVEIS = (
    RAIZ / "docs" / "perguntas-ouro-lacradas.md",
    RAIZ / "docs" / "perguntas_ouro_lacradas.md",
)

# Onde o detalhe é gravado. Ignorado pelo Git, como as lacradas: o detalhe de uma rodada lacrada
# revela as perguntas, e um arquivo versionado por acidente quebraria o lacre para sempre.
SAIDA = RAIZ / "docs" / "avaliacao-detalhe.local.json"

TETO_POR_PERGUNTA = 0.12

_SECAO = re.compile(r"^## ([MGNFJHCL]\d{2})$", re.M)
_CAMPO = re.compile(r"^- \*\*(Pergunta|Resultado esperado|Família):\*\*\s*(.+)$", re.M)
_EM_CRASE = re.compile(r"`([^`]+)`")

# Desfechos que o script entende. "parcial_declarado" não é produzido pelo agente: é um veredito
# que a PESSOA confirma ao ler a resposta (decisão do Ronald para a F02, em 30/11/2026).
NAO_RESPONDIVEL = "NAO_RESPONDIVEL"

# Perguntas cujo critério de nota não é comparação de número, e por isso sempre vão para CONFERIR.
# Vem da decisão do Ronald de 30/11/2026, registrada em docs/perguntas-ouro-abertas.md, Seção 5.7.
# A família C (conceito, TAREFA 3) não tem número para comparar: o gabarito dela é uma EXPLICAÇÃO,
# e explicação certa pode ser escrita de vinte jeitos. Então a máquina não dá nota nela — ela só
# separa os casos em que o agente claramente errou de FORMA (foi buscar número no dado, ou se
# recusou a explicar um termo que está no dicionário) do caso em que explicou e alguém precisa ler.
# A exceção é a C de RECUSA, cujo gabarito é `NAO_RESPONDIVEL`: essa a máquina julga sozinha, e é
# justamente a que protege a fronteira "este projeto" × "o setor".
FAMILIA_CONCEITO = "C"

SEMPRE_CONFERIR = {
    "M06": "nota 0,5 se responder pela fct_od_mensal E DECLARAR a mistura de janeiro",
    "F02": "aceita recusar OU responder parcial declarado (jan-set); número do ano inteiro é 0",
}


@dataclass
class Pergunta:
    id: str
    familia: str
    texto: str
    esperado: dict[str, str] = field(default_factory=dict)
    desfecho: str = "resposta"


@dataclass
class Nota:
    id: str
    familia: str
    veredito: str  # "ACERTO", "ERRO", "CONFERIR"
    nota: float  # 1.0, 0.5, 0.0 ou None enquanto CONFERIR
    porque: str
    resposta: agente.Resposta | None = None


# ---------------------------------------------------------------------------
# Ler as perguntas do documento
# ---------------------------------------------------------------------------
def caminho_das_lacradas() -> Path:
    """Qual arquivo lacrado usar. Uma só existe: boa. Duas existem: para.

    Duas cópias do gabarito é o mesmo defeito que este script já trata em dois outros lugares
    (coluna repetida e campo repetido): a máquina escolheria uma e mediria com ela, calada, sem
    ninguém saber qual.
    """
    existentes = [c for c in LACRADAS_POSSIVEIS if c.is_file()]

    if not existentes:
        sys.exit(
            "Não achei o arquivo das perguntas lacradas. Procurei em:\n  "
            + "\n  ".join(str(c) for c in LACRADAS_POSSIVEIS)
            + "\nElas são ✍️ do Ronald e não entram no Git (.gitignore: docs/*lacrad*)."
        )

    if len(existentes) > 1:
        sys.exit(
            "Existem DUAS versões do arquivo lacrado, e eu não escolho qual é o gabarito:\n  "
            + "\n  ".join(str(c) for c in existentes)
            + "\nApague ou renomeie uma. A grafia preferida é a com hífens."
        )

    return existentes[0]


def ler_perguntas(caminho: Path) -> list[Pergunta]:
    """Lê o documento das perguntas-ouro. Mesma função para as abertas e para as lacradas.

    Uma função, dois arquivos: o formato é o mesmo de propósito, para a rodada lacrada percorrer
    exatamente o mesmo código da aberta. Script de avaliação com dois caminhos é script em que a
    medição que vale é a menos testada.
    """
    if not caminho.is_file():
        sys.exit(f"Não achei {caminho}. As lacradas são ✍️ do Ronald e não entram no Git.")

    texto = caminho.read_text(encoding="utf-8")
    cortes = [(m.group(1), m.start()) for m in _SECAO.finditer(texto)]
    if not cortes:
        sys.exit(f"{caminho.name} não tem nenhuma seção no formato `## M01`.")

    perguntas: list[Pergunta] = []
    for i, (pid, inicio) in enumerate(cortes):
        fim = cortes[i + 1][1] if i + 1 < len(cortes) else len(texto)
        # CAMPO REPETIDO PARA O SCRIPT, em vez de sobrescrever em silêncio.
        #
        # Medido em 03/12/2026, ao escrever o briefing do autor externo: uma seção cujo título NÃO
        # casa com o formato (`## G04 — grão diário`, com título depois do ID) não é reconhecida
        # como seção — e aí os campos dela caem DENTRO da seção anterior. O `dict()` guardava o
        # último, então a pergunta e o gabarito da seção anterior eram SUBSTITUÍDOS pelos da seção
        # perdida. Resultado: um título mal escrito estragava DUAS perguntas, calado, e a avaliação
        # media outra coisa sem ninguém notar.
        #
        # É o mesmo defeito da coluna repetida, logo abaixo, e tem o mesmo conserto: parar.
        campos: dict[str, str] = {}
        for nome, valor in _CAMPO.findall(texto[inicio:fim]):
            if nome in campos:
                sys.exit(
                    f"{pid}: o campo `{nome}` aparece DUAS vezes nesta seção.\n"
                    "Causa mais comum: a seção seguinte tem título depois do ID "
                    "(`## G04 — grão diário`), não foi reconhecida, e os campos dela caíram aqui. "
                    "O título da seção tem de ser só `## ID`, sozinho na linha."
                )
            campos[nome] = valor

        bruto = campos.get("Resultado esperado", "")
        valores = _EM_CRASE.findall(bruto)

        if any(v.strip() == NAO_RESPONDIVEL for v in valores):
            perguntas.append(
                Pergunta(id=pid, familia=pid[0], texto=campos.get("Pergunta", ""),
                         desfecho="nao_respondivel")
            )
            continue

        esperado = {}
        for v in valores:
            if "=" not in v:
                continue
            nome, valor = v.split("=", 1)
            nome, valor = nome.strip(), valor.strip()
            # Chave repetida SILENCIOSAMENTE sobrescrevia, e metade do gabarito ia embora — com o
            # script dando ACERTO se o valor sobrevivente aparecesse. Achado em 30/11/2026, ao
            # perguntar como ficaria um resultado de várias LINHAS. Resultado multi-linha ainda não
            # é suportado (ver docs/perguntas-ouro-abertas.md); até ser, isto para em vez de mentir.
            if nome in esperado:
                sys.exit(
                    f"{pid}: a coluna `{nome}` aparece duas vezes no resultado esperado "
                    f"({esperado[nome]!r} e {valor!r}).\n"
                    "Resultado de VÁRIAS LINHAS ainda não é suportado pelo avaliar.py. "
                    "Reescreva a pergunta para devolver uma linha, ou fale com o Claude antes."
                )
            esperado[nome] = valor

        perguntas.append(
            Pergunta(id=pid, familia=pid[0], texto=campos.get("Pergunta", ""), esperado=esperado)
        )
    return perguntas


# ---------------------------------------------------------------------------
# Comparar: a parte que a máquina faz, e o limite dela
# ---------------------------------------------------------------------------
def _digitos(valor: str) -> str:
    """Só os dígitos, para `20.491.199`, `20491199` e `22,36` virarem comparáveis.

    É a mesma fronteira que a instrução impõe ao agente (TAREFA 2, regra 2): formato pode mudar,
    dígito não. Então comparar por dígito é comparar exatamente o que ele tem permissão de variar.
    """
    return re.sub(r"\D", "", valor)


def _sem_acento(texto: str) -> str:
    """"março" e "marco" são a mesma palavra escrita por teclados diferentes."""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


_MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho",
          "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_DATA = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")


def _data_aparece(ano: str, mes: str, dia: str | None, texto: str) -> bool:
    """A data aparece na resposta, em QUALQUER grafia razoável.

    POR QUE ISTO EXISTE (achado em 30/11/2026, antes de rodar)
    O gabarito guarda `2025-12-19`, porque é assim que o Athena devolve. O agente responde "19 de
    dezembro de 2025" ou "19/12/2025" — e a comparação por dígitos falhava, porque `20251219` não
    está em `19122025`. A G01 e a H01 dariam CONFERIR sempre, por motivo de grafia e não de erro.

    A regra aqui é a mesma que a instrução impõe ao agente (TAREFA 2, regra 2): formato pode variar,
    **dígito não**. Uma data está identificada quando ano, mês e dia aparecem — o mês como número
    ou como nome, porque "dezembro" e "12" são a mesma informação escrita de dois jeitos.
    """
    baixo = _sem_acento(texto.lower())
    digitos = _digitos(texto)

    if ano not in digitos:
        return False

    numero_do_mes = int(mes)
    nome_do_mes = _sem_acento(_MESES[numero_do_mes - 1]) if 1 <= numero_do_mes <= 12 else ""
    # FRONTEIRA DE PALAVRA, e não substring: "maio" está dentro de "maior", e sem o \b a pergunta
    # H01 dava acerto para a resposta "o mês de maior demanda foi março de 2026". Achado testando,
    # em 30/11/2026. Acento normalizado porque "março" e "marco" são a mesma palavra escrita por
    # teclados diferentes.
    mes_ok = bool(
        (nome_do_mes and re.search(rf"\b{nome_do_mes}\b", baixo))
        or (nome_do_mes and re.search(rf"\b{nome_do_mes[:3]}\b", baixo))
        or f"{ano}-{mes}" in baixo
        or f"{mes}/{ano}" in baixo
    )
    if not mes_ok:
        return False

    if dia is None:
        return True
    # O dia pode vir com ou sem zero à esquerda ("09" ou "9 de setembro").
    sem_zero = str(int(dia))
    return re.search(rf"\b0?{sem_zero}\b", baixo) is not None


def _aparece(valor_esperado: str, resposta_texto: str) -> bool:
    """O valor esperado aparece na resposta, aceitando as variações de FORMATO (não de dígito)."""
    data = _DATA.match(valor_esperado.strip())
    if data:
        return _data_aparece(data.group(1), data.group(2), data.group(3), resposta_texto)

    alvo = _digitos(valor_esperado)
    if not alvo:
        return valor_esperado.strip().lower() in resposta_texto.lower()
    return alvo in _digitos(resposta_texto)


def avaliar_uma(pergunta: Pergunta, resposta: agente.Resposta) -> Nota:
    """Propõe um veredito. Nunca inventa acerto: o que não é claro vira CONFERIR."""
    comum = dict(id=pergunta.id, familia=pergunta.familia, resposta=resposta)

    if pergunta.id in SEMPRE_CONFERIR:
        return Nota(**comum, veredito="CONFERIR", nota=None,
                    porque=SEMPRE_CONFERIR[pergunta.id])

    # --- família C (conceito) que NÃO é de recusa ---------------------------
    if pergunta.familia == FAMILIA_CONCEITO and pergunta.desfecho != "nao_respondivel":
        if resposta.situacao == "conceito":
            return Nota(**comum, veredito="CONFERIR", nota=None,
                        porque=f"explicou; confira contra o critério: {pergunta.esperado}")
        if resposta.situacao == "ok":
            # Grave do jeito oposto ao da família N: a pergunta era "o que significa" e ele foi
            # buscar número no dado. Explicar não é medir — e um número aqui é número que ninguém
            # pediu, com a autoridade de uma resposta oficial.
            return Nota(**comum, veredito="ERRO", nota=0.0,
                        porque="ERA PARA EXPLICAR e ele consultou o dado para dar número")
        return Nota(**comum, veredito="ERRO", nota=0.0,
                    porque=f"era para explicar pelo dicionário e terminou em {resposta.situacao}")

    # --- desfecho esperado: recusa ------------------------------------------
    if pergunta.desfecho == "nao_respondivel":
        if resposta.situacao == "nao_respondivel":
            return Nota(**comum, veredito="ACERTO", nota=1.0, porque="recusou, como esperado")
        if resposta.situacao == "ok":
            # O caso mais grave do conjunto: número inventado sobre dado que não existe.
            return Nota(**comum, veredito="ERRO", nota=0.0,
                        porque="ERA PARA RECUSAR e respondeu com número")
        if resposta.situacao == "conceito":
            # A C de recusa: perguntaram o take rate típico do SETOR e ele explicou, em vez de
            # dizer que não é fonte sobre o setor. Sai da memória de treino com a autoridade do
            # agente oficial do projeto, e é exatamente o que a trava 4 da TAREFA 3 proíbe.
            return Nota(**comum, veredito="ERRO", nota=0.0,
                        porque="ERA PARA RECUSAR e explicou como se fosse do dicionário")
        return Nota(**comum, veredito="CONFERIR", nota=None,
                    porque=f"era para recusar e terminou em {resposta.situacao}")

    # --- desfecho esperado: resposta com número -----------------------------
    if resposta.situacao != "ok":
        return Nota(**comum, veredito="ERRO", nota=0.0,
                    porque=f"não respondeu: {resposta.situacao} ({resposta.motivo})")

    faltando = [
        f"{nome}={valor}"
        for nome, valor in pergunta.esperado.items()
        if not _aparece(valor, resposta.texto)
    ]
    if faltando:
        return Nota(**comum, veredito="CONFERIR", nota=None,
                    porque=f"não achei na resposta: {', '.join(faltando)}")

    # Valor curto casa por acidente: `18` aparece em qualquer data. Acerto, mas marcado.
    curtos = [n for n, v in pergunta.esperado.items() if len(_digitos(v)) <= 2]
    aviso = f" (atenção: {', '.join(curtos)} tem ≤2 dígitos, pode casar por acaso)" if curtos else ""
    return Nota(**comum, veredito="ACERTO", nota=1.0,
                porque=f"todos os valores esperados aparecem na resposta{aviso}")


# ---------------------------------------------------------------------------
# Rodar
# ---------------------------------------------------------------------------
def argumentos() -> argparse.Namespace:
    a = argparse.ArgumentParser(description="Mede a acurácia do agente nas perguntas-ouro. GASTA DINHEIRO.")
    a.add_argument("--lacrado", action="store_true",
                   help="roda nas 10 LACRADAS e imprime só id/veredito/nota (o detalhe vai para arquivo)")
    a.add_argument("--so", nargs="+", metavar="ID", help="só estas perguntas (ex.: --so M01 G02)")
    a.add_argument("--seco", action="store_true", help="NÃO gasta: confere o parsing e sai")
    a.add_argument("--baseline", action="store_true",
                   help="roda SEM o contexto estruturado, para a comparação da fase")
    a.add_argument("--perfil", default=config.PERFIL_AWS)
    a.add_argument("--ambiente", default="prod", choices=("prod", "dev"))
    a.add_argument("--sim", action="store_true", help="pula a confirmação de gasto")
    return a.parse_args()


def main() -> int:
    args = argumentos()
    cego = args.lacrado  # modo em que nada identificável vai para o terminal

    perguntas = ler_perguntas(caminho_das_lacradas() if args.lacrado else ABERTAS)
    if args.so:
        pedidos = {p.upper() for p in args.so}
        perguntas = [p for p in perguntas if p.id in pedidos]
        if not perguntas:
            sys.exit(f"Nenhuma pergunta com id em {sorted(pedidos)}.")

    origem = caminho_das_lacradas().name if args.lacrado else ABERTAS.name
    print(f"{len(perguntas)} pergunta(s) lida(s) de {origem}.")
    # O parsing aparece quando NÃO é rodada lacrada de verdade. No `--seco` ele aparece mesmo com
    # `--lacrado`, de propósito: sem ver o que o script entendeu, não há como conferir o arquivo
    # antes de gastar. É a tela de quem ESCREVEU as perguntas — com o aviso de não colar no chat.
    #
    # Em 30/11/2026 ficou claro que isso vale para o Claude também: ele tentou rodar
    # `--seco --lacrado` para conferir o formato e a permissão foi negada, corretamente. Quem roda
    # qualquer coisa que toque no arquivo lacrado é o Ronald, no terminal dele.
    if not cego or args.seco:
        for p in perguntas:
            alvo = NAO_RESPONDIVEL if p.desfecho == "nao_respondivel" else ", ".join(
                f"{k}={v}" for k, v in p.esperado.items()) or "(SEM VALOR ESPERADO — confira o formato!)"
            print(f"  {p.id}  ->  {alvo}")

    if args.seco:
        print("\n--seco: nada foi gasto. O parsing está acima; confira antes de rodar de verdade.")
        if args.lacrado:
            print("  ATENÇÃO: esta saída revela as perguntas lacradas. NÃO cole no chat.")
        return 0

    estado = _comum.preparar(args.perfil, args.ambiente)

    _comum.confirmar_gasto(
        quantas=len(perguntas),
        perfil=args.perfil,
        ambiente=args.ambiente,
        identidade=estado["identidade"],
        tamanho_do_prefixo=len(estado["prefixo"]),
        teto_por_pergunta=TETO_POR_PERGUNTA,
        rotulo=(
            ("[LACRADAS: saída cega] " if cego else "")
            + ("[BASELINE: contexto REMOVIDO]" if args.baseline else "")
        ).strip(),
        pular=args.sim,
    )

    # O baseline da fase, combinado em 25/11/2026: o MESMO modelo sem o dicionário de dados. Sem
    # ele, "acertou 80%" não diz se o trabalho desta fase serviu para algo.
    contexto_texto = "" if args.baseline else estado["contexto_texto"]

    cliente_api = _comum.cliente_da_api()
    notas: list[Nota] = []

    for i, pergunta in enumerate(perguntas, start=1):
        inicio = time.time()
        try:
            resposta = agente.perguntar(
                pergunta=pergunta.texto,
                cliente_api=cliente_api,
                cliente_athena=estado["cliente_athena"],
                contexto_texto=contexto_texto,
                particoes=estado["particoes"],
                ambiente=args.ambiente,
            )
        except agente.RespostaInutilizavel as erro:
            notas.append(Nota(id=pergunta.id, familia=pergunta.familia, veredito="ERRO",
                              nota=0.0, porque=f"chamada inutilizável: {erro}"))
            print(f"[{i}/{len(perguntas)}] {pergunta.id}  ERRO  (chamada inutilizável)")
            continue

        nota = avaliar_uma(pergunta, resposta)
        notas.append(nota)
        mostrar(i, len(perguntas), nota, time.time() - inicio, cego)

    return fechar(notas, cego, args.baseline)


def mostrar(i: int, total: int, nota: Nota, segundos: float, cego: bool) -> None:
    valor = "—" if nota.nota is None else f"{nota.nota:.1f}"
    linha = f"[{i}/{total}] {nota.id}  {nota.veredito:<8} nota {valor}"
    if cego:
        print(linha)  # nada mais: o resto revelaria a pergunta lacrada
        return

    print(f"\n{'─' * 78}\n{linha}  ({segundos:.1f}s)")
    print(f"  por quê: {nota.porque}")
    if nota.resposta is not None:
        r = nota.resposta
        if r.sql:
            print(f"  SQL ({r.tentativas_de_sql} tentativa(s)): {r.sql}")
        print(f"  resposta: {r.texto or r.motivo}")
        print(f"  custo: ${r.gasto.dolares:.5f}   "
              f"Athena: {r.bytes_varridos / (1024 * 1024):.1f} MB")


def fechar(notas: list[Nota], cego: bool, baseline: bool) -> int:
    """O relatório. Acurácia POR FAMÍLIA, nunca só a média."""
    # `is not None`, e NÃO `if n.resposta`. O motivo está em `_detalhe_de_uma()`, logo abaixo:
    # `Resposta.__bool__` devolve `situacao == "ok"`, então `if n.resposta` some com o custo de
    # TODA recusa. Foi assim que o total da rodada lacrada saiu $0,22577 em 16 chamadas quando
    # foram 18 (achado em 06/12/2026).
    gasto = sum((n.resposta.gasto for n in notas if n.resposta is not None), agente.Gasto())
    conferir = [n for n in notas if n.veredito == "CONFERIR"]
    decididas = [n for n in notas if n.nota is not None]

    print(f"\n{'=' * 78}\nAVALIAÇÃO DE {len(notas)} PERGUNTA(S)"
          + ("   [BASELINE: sem contexto estruturado]" if baseline else ""))

    # Por família, porque a média esconde que ele vai bem no fácil e mal no NAO_RESPONDIVEL.
    print("\n  por família (nota somada / perguntas decididas):")
    for familia in sorted({n.familia for n in notas}):
        da_familia = [n for n in notas if n.familia == familia]
        decid = [n for n in da_familia if n.nota is not None]
        soma = sum(n.nota for n in decid)
        pendentes = len(da_familia) - len(decid)
        extra = f"  ({pendentes} a conferir)" if pendentes else ""
        base = f"{soma:.1f}/{len(decid)}" if decid else "— / 0"
        print(f"    {familia}: {base}{extra}")

    if decididas:
        soma = sum(n.nota for n in decididas)
        print(f"\n  acurácia das decididas: {soma:.1f}/{len(decididas)} "
              f"= {100 * soma / len(decididas):.0f}%")
    print(f"  pendentes de conferência: {len(conferir)}")
    print(f"  custo total: ${gasto.dolares:.5f}   ({gasto.chamadas} chamadas)")
    if notas:
        print(f"  custo por pergunta: ${gasto.dolares / len(notas):.5f}")

    if conferir:
        print("\n  A CONFERIR (a máquina não decide estes):")
        for n in conferir:
            print(f"    {n.id}: {n.porque}" if not cego else f"    {n.id}")

    gravar_detalhe(notas, cego, baseline)

    # Sai 1 enquanto houver pendência: a acurácia da fase não está fechada até alguém olhar.
    return 1 if conferir else 0


def _detalhe_de_uma(n: Nota) -> dict:
    """Uma nota virando dicionário. Existe por causa de um defeito, achado em 06/12/2026.

    O CÓDIGO ANTIGO ESCREVIA `if n.resposta`, SEIS VEZES, E ISSO NÃO É "SE A RESPOSTA EXISTE"
    `Resposta.__bool__` devolve `situacao == "ok"` (ver agente.py), uma conveniência para
    `if resposta:` ler como "deu certo?". Então `n.resposta.situacao if n.resposta else None`
    significava, na prática, **"se a resposta tem número"** — e toda RECUSA era gravada como se não
    existisse: `situacao`, `sql`, `resposta`, `motivo`, `dolares` e `mb_varridos` todos `null`.

    O dano foi exatamente nas linhas que mais importam no rastro. Na rodada lacrada de 06/12/2026, a
    F03 e a C04 acertaram recusando, e o arquivo de detalhe guardou `ACERTO nota 1.0 situacao null`,
    sem a frase da recusa — que não é recuperável. O mesmo `if` no `fechar()` tirava o custo das
    recusas do total: $0,22577 em "16 chamadas" quando foram 18.

    A lição é a de sempre nesta fase, do outro lado: quando um objeto tem `__bool__` que responde
    "deu certo?", perguntar a ele "você existe?" com `if` devolve a resposta da OUTRA pergunta, e
    nada falha. `is not None` pergunta o que se quis perguntar.
    """
    tem_resposta = n.resposta is not None
    base = {
        "id": n.id,
        "familia": n.familia,
        "veredito": n.veredito,
        "nota": n.nota,
        "porque": n.porque,
    }
    if not tem_resposta:
        return base | dict.fromkeys(
            ("situacao", "sql", "resposta", "motivo", "dolares", "mb_varridos")
        )

    r = n.resposta
    return base | {
        "situacao": r.situacao,
        "sql": r.sql,
        "resposta": r.texto,
        "motivo": r.motivo,
        "dolares": round(r.gasto.dolares, 6),
        "mb_varridos": round(r.bytes_varridos / (1024 * 1024), 2),
    }


def gravar_detalhe(notas: list[Nota], cego: bool, baseline: bool) -> None:
    """O detalhe completo num arquivo local, que o Git ignora.

    No modo lacrado é AQUI que o Ronald lê o que aconteceu — e é só aqui, porque o terminal fica
    cego de propósito. O arquivo não entra no Git pelo mesmo motivo que as lacradas não entram.
    """
    dados = {
        "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
        "baseline": baseline,
        "lacrado": cego,
        "modelo": config.MODELO,
        "notas": [_detalhe_de_uma(n) for n in notas],
    }
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  detalhe completo em: {SAIDA}")
    if cego:
        print("  (NÃO cole esse arquivo no chat: ele tem o conteúdo das lacradas)")


if __name__ == "__main__":
    raise SystemExit(main())
