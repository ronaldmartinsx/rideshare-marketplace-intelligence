"""O laço do agente: pergunta → SQL → validação → Athena → resposta em português (Fase 6, passo 4).

ESTE ARQUIVO NÃO DECIDE NADA. Ele só liga os quatro que vieram antes, na ordem:

    contexto.py   monta o dicionário de dados   (uma vez, no começo do dia)
    prompt.py     monta o envelope das chamadas (o que é fixo, o que varia, onde fica a marca)
    validador.py  diz passa ou barra            (camada 3, de graça, antes de gastar)
    athena.py     executa o que foi aprovado    (camada 1 e 2, na AWS)

Se um dia for preciso mudar uma regra, nenhuma linha daqui é o lugar. É de propósito: o laço é a
peça mais fácil de quebrar sem perceber, porque é a única que fala com o dinheiro.

AS DUAS CHAMADAS E A ÚNICA SEGUNDA CHANCE (decisões D1 e D2, de 29/11/2026)

    chamada 1  →  o modelo escreve o SQL
                  pergunta de significado?  →  responde CONCEITO e para aqui (TAREFA 3)
                  validador barra?  →  chamada 1-bis, UMA vez, levando o motivo
                                       barrou de novo?  →  para aqui, sem gastar mais
    Athena     →  roda o SQL aprovado
    chamada 2  →  o modelo redige a resposta a partir do CSV

Por que UMA tentativa e não três: sem teto, uma pergunta ruim viraria cinco chamadas pagas e o
custo por pergunta deixaria de ser previsível. Com uma, o pior caso é conhecido: 3 chamadas.

AS CINCO SAÍDAS, E O QUE CADA UMA CUSTA
O agente não finge que deu certo. Cada saída tem nome e preço, porque "não sei" cobrado caro é um
defeito de engenharia. Só duas delas são resposta: o sucesso e o CONCEITO.

| saída              | o que aconteceu                              | chamadas pagas |
|--------------------|----------------------------------------------|----------------|
| NAO_RESPONDIVEL    | o modelo viu que as 10 tabelas não bastam    | 1              |
| CONCEITO           | a pergunta era de significado, não de número | 1              |
| BARRADO            | o validador barrou duas vezes                | 2              |
| ERRO_NO_ATHENA     | teto de bytes, coluna inexistente, timeout   | 1 ou 2         |
| (sucesso)          | —                                            | 2 ou 3         |

Repare que ERRO_NO_ATHENA NÃO paga a chamada 2. Pagar o modelo para ele escrever "a consulta deu
erro" seria gastar $0,02 para produzir uma frase que o próprio código já sabe escrever.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from include.llm import athena, config, prompt, validador

# O que o modelo responde quando as 10 tabelas do núcleo não alcançam a pergunta (instrução,
# TAREFA 1, item 6). Tratado como resposta legítima, não como falha: é o agente sabendo o que não
# sabe, que é exatamente o comportamento que se quer de um sistema que fala com número.
NAO_RESPONDIVEL = "NAO_RESPONDIVEL"

# O que o modelo responde quando a pergunta não pede NÚMERO, e sim o significado de um termo
# (instrução, TAREFA 3). Decisão do Ronald de 03/12/2026: o agente é o único componente do projeto
# que leu o campo `cuidado` do dicionário, e a definição que está lá não existe em nenhum outro
# lugar — "repasse_por_hora_de_corrida NÃO é o ganho por hora do motorista" é informação deste
# projeto, não do setor.
#
# POR QUE É UMA SAÍDA DA CHAMADA 1, E NÃO UMA TERCEIRA CHAMADA: a pergunta de conceito se responde
# com o que já está no prefixo cacheado. Não há SQL para validar nem Athena para executar, então
# ela custa UMA chamada e zero byte varrido — é a pergunta mais barata que o agente atende.
CONCEITO = "CONCEITO"

# Cerca de código markdown, que o modelo às vezes põe mesmo com a instrução dizendo para não pôr.
# Retirar aqui, e não deixar o validador barrar, é escolha: barrar custaria uma chamada inteira
# para corrigir três acentos graves. Mas a retirada é CIRÚRGICA — só a cerca sai, o SQL dentro dela
# vai para o validador exatamente como veio.
_CERCA = re.compile(r"^```(?:sql)?\s*\n(?P<sql>.*?)\n```\s*$", re.S | re.I)


class RespostaInutilizavel(RuntimeError):
    """O modelo respondeu, mas a resposta não serve para seguir.

    Dois casos, e os dois são bugs esperando, não acidentes:
      - `stop_reason="max_tokens"`: a resposta foi CORTADA no meio. Um SQL cortado pode ser SQL
        válido com sentido diferente (`where source_month = '2026-09' and valor > 10` cortado no
        `and` vira uma consulta mais larga). Nunca executar;
      - `stop_reason="refusal"`: o modelo se recusou. Seguir adiante com texto vazio produziria
        "aprovado pelo validador" sobre nada.
    """


@dataclass(frozen=True)
class Gasto:
    """Tokens e dólares de uma ou mais chamadas. Somável, para fechar a conta da pergunta."""

    entrada: int = 0
    escrita_cache: int = 0
    leitura_cache: int = 0
    saida: int = 0
    chamadas: int = 0

    @property
    def dolares(self) -> float:
        """A conta, com os preços do config. Quatro linhas porque são QUATRO preços diferentes."""
        return (
            self.entrada * config.PRECO["entrada"]
            + self.escrita_cache * config.PRECO["escrita_cache"]
            + self.leitura_cache * config.PRECO["leitura_cache"]
            + self.saida * config.PRECO["saida"]
        ) / 1_000_000

    @property
    def tokens_de_entrada(self) -> int:
        """A entrada de verdade é a SOMA das três.

        O `input_tokens` da API é só o RESTO não cacheado — a pegadinha da medição de 26/11/2026.
        Quem lê `input_tokens` sozinho num prefixo cacheado vê 20 tokens e acha que está de graça.
        """
        return self.entrada + self.escrita_cache + self.leitura_cache

    def __add__(self, outro: "Gasto") -> "Gasto":
        return Gasto(
            entrada=self.entrada + outro.entrada,
            escrita_cache=self.escrita_cache + outro.escrita_cache,
            leitura_cache=self.leitura_cache + outro.leitura_cache,
            saida=self.saida + outro.saida,
            chamadas=self.chamadas + outro.chamadas,
        )


def gasto_de(uso: Any) -> Gasto:
    """Lê o `usage` de uma resposta da API. `getattr` com 0 porque campo de cache pode vir None."""
    return Gasto(
        entrada=getattr(uso, "input_tokens", 0) or 0,
        escrita_cache=getattr(uso, "cache_creation_input_tokens", 0) or 0,
        leitura_cache=getattr(uso, "cache_read_input_tokens", 0) or 0,
        saida=getattr(uso, "output_tokens", 0) or 0,
        chamadas=1,
    )


@dataclass(frozen=True)
class Resposta:
    """Tudo que aconteceu numa pergunta. É esta peça que o Streamlit e a avaliação vão ler.

    Guarda o caminho inteiro, não só o fim: o SQL, o que o validador disse, quantos bytes o Athena
    varreu e quanto custou. Sem isso, as perguntas-ouro da avaliação diriam "acertou/errou" sem
    dizer POR QUE — e aí não há como melhorar a instrução.
    """

    pergunta: str
    situacao: str  # "ok", "conceito", "nao_respondivel", "barrado" ou "erro_no_athena"
    texto: str = ""
    sql: str = ""
    resultado: athena.Resultado | None = None
    gasto: Gasto = Gasto()
    tentativas_de_sql: int = 0
    motivo: str = ""

    @property
    def ok(self) -> bool:
        return self.situacao == "ok"

    def __bool__(self) -> bool:
        """Mesma conveniência do `Veredito`: `if resposta:` lê igual a `if resposta.ok:`."""
        return self.ok

    @property
    def bytes_varridos(self) -> int:
        return self.resultado.bytes_varridos if self.resultado else 0


def perguntar(
    pergunta: str,
    cliente_api: Any,
    cliente_athena: Any,
    contexto_texto: str,
    particoes: dict[str, list[str]],
    ambiente: str = "prod",
) -> Resposta:
    """Uma pergunta em português, uma `Resposta`. Nunca levanta por culpa do modelo ou do Athena.

    Os dois clientes entram prontos, de fora. Não é estilo: é o que permite testar o laço inteiro
    com dublês, sem rede, sem credencial e sem gastar — e é o que faz a DAG criar a sessão DENTRO
    da task, para cada task ganhar a sua credencial de 1 hora.

    `contexto_texto` e `particoes` também entram prontos porque custam I/O (Glue + leitura do
    _gold.yml) e NÃO mudam entre perguntas. Montar isso aqui dentro refaria o trabalho a cada
    pergunta e, pior, abriria a chance de o texto sair diferente entre duas perguntas — o que
    quebraria o cache de prefixo em toda chamada.
    """
    sistema = prompt.sistema(contexto_texto, ambiente)
    gasto = Gasto()

    # ---- chamada 1 (e a única segunda chance) --------------------------------
    mensagens = prompt.pedir_sql(pergunta)
    veredito = None
    sql = ""

    for tentativa in (1, 2):
        texto, gasto_da_chamada = _chamar(cliente_api, sistema, mensagens)
        gasto = gasto + gasto_da_chamada

        if texto.startswith(NAO_RESPONDIVEL):
            # O modelo já respondeu em português. Chamar a API de novo para ele repetir isso com
            # outras palavras seria pagar duas vezes pela mesma frase.
            return Resposta(
                pergunta=pergunta,
                situacao="nao_respondivel",
                texto=texto[len(NAO_RESPONDIVEL) :].lstrip(": ").strip(),
                gasto=gasto,
                tentativas_de_sql=tentativa,
            )

        if texto.startswith(CONCEITO):
            # TAREFA 3. Não há SQL, então não há o que validar nem o que executar: o validador e o
            # Athena nem são chamados. É de propósito que esta saída não seja "ok": uma pergunta
            # que pedia número e voltou como conceito é um ERRO na avaliação, e precisa dar para
            # distinguir uma coisa da outra sem ler o texto da resposta.
            return Resposta(
                pergunta=pergunta,
                situacao="conceito",
                texto=texto[len(CONCEITO) :].lstrip(": ").strip(),
                gasto=gasto,
                tentativas_de_sql=tentativa,
            )

        sql = _sem_cerca(texto)
        veredito = validador.validar(sql, particoes, ambiente)
        if veredito.ok:
            break

        if tentativa == 2:  # a segunda chance também barrou: para aqui (decisão D2)
            return Resposta(
                pergunta=pergunta,
                situacao="barrado",
                sql=sql,
                gasto=gasto,
                tentativas_de_sql=2,
                motivo=f"{veredito.regra}: {veredito.motivo}",
            )

        mensagens = prompt.pedir_correcao(pergunta, sql, veredito.motivo)

    assert veredito is not None and veredito.ok  # garantido pelo laço acima

    parcial = Resposta(
        pergunta=pergunta,
        situacao="ok",
        sql=veredito.sql_normalizado,
        gasto=gasto,
        tentativas_de_sql=1 if gasto.chamadas == 1 else 2,
    )

    # ---- Athena ------------------------------------------------------------
    try:
        resultado = athena.executar(veredito, cliente_athena, ambiente)
    except athena.ErroDoAthena as erro:
        # NÃO chama a API de novo. O código sabe escrever "deu erro" de graça.
        return replace(parcial, situacao="erro_no_athena", motivo=str(erro))

    # ---- chamada 2 ---------------------------------------------------------
    texto, gasto_da_chamada = _chamar(
        cliente_api,
        sistema,
        prompt.pedir_resposta(
            pergunta=pergunta,
            sql=resultado_sql(veredito),
            csv=resultado.csv,
            linhas=len(resultado),
            truncado=resultado.truncado,
        ),
    )
    return replace(
        parcial,
        texto=texto,
        resultado=resultado,
        gasto=parcial.gasto + gasto_da_chamada,
    )


def resultado_sql(veredito: validador.Veredito) -> str:
    """O SQL que foi de fato executado — o normalizado, o mesmo que o athena.py manda para a AWS.

    Existe como função de uma linha para que o SQL mostrado na tela, o SQL mandado na chamada 2 e
    o SQL executado sejam, por construção, o mesmo texto. Já aconteceu nesta fase (B9 e C1 da
    tabela de cenários): duas cópias da mesma verdade divergem.
    """
    return veredito.sql_normalizado


def _chamar(cliente_api: Any, sistema: list[dict], mensagens: list[dict]) -> tuple[str, Gasto]:
    """Uma chamada à API. Devolve o texto e o gasto.

    O formato é o mesmo que foi MEDIDO em 26/11/2026 no scripts/fase-6/medir_chamada.py, e não um
    formato novo: `output_config={"effort": ...}` em vez de parâmetro de raciocínio antigo. Trocar
    o formato da chamada é decisão, porque muda o cache e muda a qualidade do SQL.
    """
    resposta = cliente_api.messages.create(
        model=config.MODELO,
        max_tokens=config.MAX_TOKENS,
        output_config={"effort": config.ESFORCO},
        system=sistema,
        messages=mensagens,
    )

    motivo_da_parada = getattr(resposta, "stop_reason", None)
    if motivo_da_parada in ("max_tokens", "refusal"):
        raise RespostaInutilizavel(
            f"a chamada parou por {motivo_da_parada!r}: a resposta está cortada ou recusada, "
            "e seguir com ela executaria algo que ninguém escreveu inteiro."
        )

    return _texto(resposta), gasto_de(resposta.usage)


def _texto(resposta: Any) -> str:
    """Só os blocos de texto, concatenados e sem espaço nas pontas.

    O filtro por `type == "text"` não é zelo: com esforço de raciocínio, a resposta traz blocos de
    pensamento junto, e eles contam em `output_tokens` mas NÃO são a resposta. Juntar tudo mandaria
    o raciocínio do modelo para o validador como se fosse SQL.
    """
    partes = [b.text for b in resposta.content if getattr(b, "type", None) == "text"]
    return "\n".join(partes).strip()


def _sem_cerca(texto: str) -> str:
    """Retira a cerca ```sql ... ``` quando ela vem, e devolve o resto intacto."""
    achou = _CERCA.match(texto.strip())
    return achou.group("sql").strip() if achou else texto
