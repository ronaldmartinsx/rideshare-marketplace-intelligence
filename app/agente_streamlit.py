"""O app do agente NL2SQL: uma caixa de texto em cima da Gold (Fase 6, ADR 0010).

POR QUE UM APP, E NÃO O TERMINAL
O `scripts/fase-6/perguntar.py` já faz tudo isto. O que ele não faz é ser usável por quem não tem
Python, perfil SSO e disposição para colar um comando de quatro linhas. A decisão de interface é o
ADR 0010, de 15/10/2026: Streamlit, e o Power BI segue como o dashboard de negócio.

O QUE ESTE ARQUIVO PODE E NÃO PODE FAZER
Ele é CONSUMIDOR, não módulo. Nenhuma regra mora aqui: o contexto é do `contexto.py`, a instrução é
do `prompt.py`, o passa/barra é do `validador.py`, a execução é do `athena.py` e o laço é do
`agente.py`. Se alguma coisa precisar ser decidida, o lugar é lá — este arquivo só desenha.
É o que o ADR 0024 comprou ao exigir que todo I/O entre por parâmetro: o agente não sabe que
existe uma tela.

A PEGADINHA DO STREAMLIT, QUE AQUI É DINHEIRO
A cada interação (tecla, clique, troca de aba) o Streamlit roda ESTE SCRIPT INTEIRO outra vez, de
cima a baixo. Não existe "evento de clique": o botão só devolve `True` na execução em que foi
apertado. Então tudo que é caro ou que precisa ser IDÊNTICO entre perguntas tem de estar atrás de
`@st.cache_resource`, que roda uma vez por processo.

No nosso caso o "idêntico" é o que importa, mais que o "caro": o bloco `system` é cacheado pela API
por PREFIXO EXATO, byte a byte. Remontar o contexto a cada pergunta custaria a leitura da Glue de
novo (lento, barato) e, pior, trocaria a garantia de prefixo igual por uma coincidência — o
`_gold.yml` pode ser editado com o app aberto, e já apareceu tabela na Glue sem passar pelo dbt (as
`ml_*`). Prefixo diferente é entrada nova a $4,00 por milhão em vez de leitura a $0,20: 20x mais
caro, com a resposta certa na tela e nenhum erro em lugar nenhum.

COMO SUBIR
    ./scripts/subir_app.sh
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "fase-6"))  # _comum (que já põe airflow/ no path)

import streamlit as st

import _comum  # noqa: E402

from include.llm import agente, config  # noqa: E402

AMBIENTE = "prod"

# Nem baseline (contexto desligado) nem seletor dev/prod aparecem na tela. Baseline é instrumento
# de MEDIÇÃO da fase, não função de usuário: um botão desses na tela convida a publicar como número
# do agente uma rodada feita sem o dicionário. Quem mede é o scripts/fase-6/avaliar.py --baseline.


@st.cache_resource(show_spinner="Montando o dicionário de dados (Glue + _gold.yml)...")
def preparar() -> dict:
    """Sessão, identidade, contexto e partições. UMA vez por processo — leia a docstring do módulo.

    `cache_resource` e não `cache_data`: o que volta aqui tem cliente do boto3 dentro, que é objeto
    vivo com credencial que se renova. `cache_data` serializaria o retorno e devolveria uma CÓPIA,
    o que para um cliente de nuvem não faz sentido.
    """
    return _comum.preparar(perfil=config.PERFIL_AWS, ambiente=AMBIENTE)


def main() -> None:
    st.set_page_config(page_title="Agente da Gold", page_icon="🚕", layout="centered")
    st.title("🚕 Agente da Gold")
    st.caption(
        "Pergunte em português sobre as corridas de Nova York. O agente escreve o SQL, "
        "um validador confere, o Athena executa e a resposta vem com o SQL à mostra."
    )

    try:
        estado = preparar()
    # SystemExit entra na lista de propósito: `_comum.conferir_o_ambiente` chama `sys.exit` com
    # instrução escrita (falta a chave da API, por exemplo), e SystemExit NÃO é Exception. Sem ele
    # aqui, a falha mais provável do app apareceria como rastro de pilha no navegador, escondendo
    # a única coisa que interessa, que é a instrução de como consertar.
    except (Exception, SystemExit) as erro:  # noqa: BLE001
        st.error(f"Não consegui preparar o ambiente: {erro}")
        st.info(
            "O mais comum é a sessão do SSO ter expirado. No terminal:\n\n"
            f"`aws sso login --profile {config.PERFIL_AWS}`"
        )
        return

    identidade = estado["identidade"]
    st.session_state.setdefault("gasto", 0.0)
    st.session_state.setdefault("perguntas", 0)

    _barra_lateral(estado, identidade)

    # A IDENTIDADE ERRADA É PIOR QUE NENHUMA. Rodar como rideshare-admin funciona — e passa por
    # cima da camada 1 do guardrail, que é justamente o que o papel do agente prova. Uma resposta
    # certa vinda da identidade errada diria "passou" sobre uma camada desligada.
    if "RideshareAgenteGold" not in identidade:
        st.error(
            f"Identidade inesperada: `{identidade}`. O app tem de rodar com o papel "
            "RideshareAgenteGold (só leitura da Gold). Rodar como admin funciona e é PIOR que não "
            "rodar: desliga a camada 1 do guardrail sem avisar."
        )
        return

    pergunta = st.text_input(
        "Sua pergunta",
        placeholder="Quantas corridas saíram do JFK em setembro de 2026?",
        key="pergunta",
    )

    teto = config.TETO_SESSAO_DOLARES
    gasto = st.session_state["gasto"]
    estourou = gasto >= teto

    if estourou:
        st.warning(
            f"Esta sessão já gastou ${gasto:.4f}, e o teto é ${teto:.2f}. "
            "Feche e abra o app para começar outra."
        )

    # O CLIQUE É A AUTORIZAÇÃO DE GASTO, e o custo aparece no próprio botão. No terminal se autoriza
    # a rodada inteira uma vez; aqui, cada pergunta. Ver _comum.autorizar.
    primeira = st.session_state["perguntas"] == 0
    previsto = (
        config.CUSTO_DA_PRIMEIRA_PERGUNTA if primeira else config.CUSTO_POR_PERGUNTA_MORNA
    )
    clicou = st.button(
        f"Perguntar  (gasta ~${previsto:.4f})",
        type="primary",
        disabled=estourou or not pergunta.strip(),
        help=(
            "A primeira pergunta da sessão ESCREVE o cache de prompt e custa ~7x; as seguintes "
            "leem o cache. Números medidos em 29/11/2026."
        ),
    )

    if clicou:
        _responder(pergunta.strip(), estado, teto)

    if st.session_state.get("ultima") is not None:
        _mostrar(st.session_state["ultima"])


def _responder(pergunta: str, estado: dict, teto: float) -> None:
    """Uma pergunta. Autoriza, chama o agente e guarda o resultado no estado da sessão."""
    try:
        _comum.autorizar(
            origem="clique no botão do app Streamlit",
            gasto_acumulado=st.session_state["gasto"],
            teto=teto,
        )
    except _comum.TetoDaSessaoEstourado as erro:
        st.error(str(erro))
        return

    with st.spinner("Escrevendo o SQL, conferindo e consultando o Athena..."):
        try:
            resposta = agente.perguntar(
                pergunta=pergunta,
                cliente_api=_comum.cliente_da_api(),
                cliente_athena=estado["cliente_athena"],
                contexto_texto=estado["contexto_texto"],
                particoes=estado["particoes"],
                ambiente=AMBIENTE,
            )
        except agente.RespostaInutilizavel as erro:
            # A chamada foi paga e a resposta não serve (cortada ou recusada). Dizer isso é melhor
            # que mostrar meia resposta: SQL cortado pode ser SQL válido com outro sentido.
            st.session_state["ultima"] = None
            st.error(f"A chamada à API não deu resposta utilizável: {erro}")
            return

    st.session_state["gasto"] += resposta.gasto.dolares
    st.session_state["perguntas"] += 1
    st.session_state["ultima"] = resposta


def _mostrar(resposta: agente.Resposta) -> None:
    """As cinco saídas do agente, cada uma com a cara do que ela é.

    Nenhuma delas é escondida nem maquiada: "não sei" dito na cara é o comportamento que se quer de
    um sistema que fala com número. Esconder o barrado ou o erro do Athena faria o app parecer mais
    inteligente e ser menos confiável.
    """
    if resposta.situacao == "ok":
        st.success(resposta.texto)
    elif resposta.situacao == "conceito":
        # TAREFA 3: respondeu pelo dicionário, sem tocar no dado. É resposta, não falha.
        st.success(resposta.texto)
        st.caption("Explicação vinda do dicionário de dados. Nenhuma consulta foi executada.")
    elif resposta.situacao == "nao_respondivel":
        st.info(f"Não dá para responder com as 10 tabelas da Gold: {resposta.texto}")
    elif resposta.situacao == "barrado":
        st.error(f"O SQL foi reprovado pelo validador duas vezes: {resposta.motivo}")
    elif resposta.situacao == "erro_no_athena":
        st.error(f"O Athena recusou a consulta: {resposta.motivo}")

    with st.expander("Como esta resposta foi produzida", expanded=False):
        if resposta.sql:
            st.caption("SQL executado (o normalizado — o mesmo texto que foi para a AWS):")
            st.code(resposta.sql, language="sql")
        else:
            st.caption("Nenhum SQL: a pergunta não virou consulta.")

        g = resposta.gasto
        esquerda, direita = st.columns(2)
        with esquerda:
            st.metric("Custo desta pergunta", f"${g.dolares:.5f}")
            st.metric("Chamadas à API", g.chamadas)
            st.metric("Tentativas de SQL", resposta.tentativas_de_sql)
        with direita:
            if resposta.resultado is not None:
                st.metric("Linhas no resultado", len(resposta.resultado))
                st.metric("Varrido no Athena", f"{resposta.resultado.megabytes_varridos:.1f} MB")
            st.metric("Lido do cache (tokens)", g.leitura_cache)

        if resposta.resultado is not None and resposta.resultado.truncado:
            st.warning(
                f"O resultado foi cortado em {config.TETO_LINHAS} linhas e existem mais. "
                "A resposta acima fala de uma amostra."
            )
        if g.leitura_cache == 0:
            # Cache que não acerta não dá erro: só chega a fatura. Ver prompt.py.
            st.warning(
                "Esta pergunta NÃO leu o cache de prompt: o prefixo mudou, e isso custa ~20x. "
                "Se repetir, o contexto está sendo remontado entre perguntas."
            )


def _barra_lateral(estado: dict, identidade: str) -> None:
    with st.sidebar:
        st.subheader("Esta sessão")
        st.metric("Gasto", f"${st.session_state['gasto']:.5f}")
        st.progress(min(st.session_state["gasto"] / config.TETO_SESSAO_DOLARES, 1.0))
        st.caption(f"Teto da sessão: ${config.TETO_SESSAO_DOLARES:.2f}")
        st.metric("Perguntas", st.session_state["perguntas"])

        st.divider()
        st.subheader("De onde vem a resposta")
        st.caption(f"Modelo: `{config.MODELO}` (esforço {config.ESFORCO})")
        st.caption(f"Banco: `{config.BANCO[AMBIENTE]}`")
        st.caption(f"Workgroup: `{config.WORKGROUP}` (teto de 1 GiB por consulta)")
        st.caption(f"Papel: `{identidade}`")
        st.caption(f"Prefixo cacheado: {len(estado['prefixo'])} caracteres")
        autorizou = _comum.quem_autorizou()
        if autorizou:
            st.caption(f"Gasto autorizado por: {autorizou}")

        st.divider()
        st.caption(
            "As 10 tabelas do núcleo. As `ml_*` (previsão) ficam fora de propósito, "
            "para o agente não somar realizado com previsto."
        )


main()
