"""O app do agente NL2SQL: uma conversa em cima da Gold (Fase 6, ADR 0010).

POR QUE UM APP, E NÃO O TERMINAL
O `scripts/fase-6/perguntar.py` já faz tudo isto. O que ele não faz é ser usável por quem não tem
Python, perfil SSO e disposição para colar um comando de quatro linhas. A decisão de interface é o
ADR 0010, de 15/10/2026: Streamlit, e o Power BI segue como o dashboard de negócio.

O QUE ESTE ARQUIVO PODE E NÃO PODE FAZER
Ele é CONSUMIDOR, não módulo. Nenhuma regra mora aqui: o contexto é do `contexto.py`, a instrução é
do `prompt.py`, o passa/barra é do `validador.py`, a execução é do `athena.py` e o laço é do
`agente.py`. O desenho é do `tema.py` e do `componentes.py`. Se alguma coisa precisar ser decidida,
o lugar é lá — este arquivo só monta a página.
É o que o ADR 0024 comprou ao exigir que todo I/O entre por parâmetro: o agente não sabe que
existe uma tela.

A PEGADINHA DO STREAMLIT, QUE AQUI É DINHEIRO
A cada interação (tecla, clique, troca de aba) o Streamlit roda ESTE SCRIPT INTEIRO outra vez, de
cima a baixo. Não existe "evento de clique": o campo de chat só devolve texto na execução em que o
Enter foi apertado. Então tudo que é caro ou que precisa ser IDÊNTICO entre perguntas tem de estar
atrás de `@st.cache_resource`, que roda uma vez por processo.

No nosso caso o "idêntico" é o que importa, mais que o "caro": o bloco `system` é cacheado pela API
por PREFIXO EXATO, byte a byte. Remontar o contexto a cada pergunta custaria a leitura da Glue de
novo (lento, barato) e, pior, trocaria a garantia de prefixo igual por uma coincidência — o
`_gold.yml` pode ser editado com o app aberto, e já apareceu tabela na Glue sem passar pelo dbt (as
`ml_*`). Prefixo diferente é entrada nova a $4,00 por milhão em vez de leitura a $0,20: 20x mais
caro, com a resposta certa na tela e nenhum erro em lugar nenhum.

A CONVERSA É DESENHO, E O AGENTE NÃO TEM MEMÓRIA
O histórico vive no `st.session_state` e serve para a pessoa comparar respostas na tela. Ele NÃO vai
para o modelo: `agente.perguntar()` recebe uma pergunta solta, sempre. São duas razões, e as duas
são da fase: mandar o histórico mudaria o prefixo cacheado em toda chamada, e as perguntas-ouro
foram medidas com perguntas independentes, então um agente com memória seria outro sistema, medido
por nenhum número. No modo vivo a tela diz isso em voz alta, abaixo do chip do gasto: sem esse
aviso, "e em agosto?" recebe uma resposta confiante sobre outra coisa. No modo demonstração a
frase não existe, porque lá cada clique substitui a resposta anterior e não há conversa nenhuma
para sugerir continuidade.

COMO SUBIR
    ./scripts/subir_app.sh
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# OS TRÊS CAMINHOS SÃO DECLARADOS AQUI, e o primeiro já foi um defeito (09/12/2026).
#
# Até o modo demonstração existir, `airflow/` entrava no caminho como EFEITO COLATERAL do
# `import _comum`, que fazia isso lá dentro. Ao tirar o `_comum` do topo (ele é a porta da AWS e
# da API, e não pode ser carregado na versão pública), o `import demo` passou a acontecer sem
# `airflow/` no caminho, e o app quebrou com `ModuleNotFoundError: No module named 'include'`.
#
# A lição é a de sempre: quem depende de um caminho declara o caminho. Efeito colateral de import
# funciona até alguém reordenar os imports, e aí falha longe de onde foi causado.
sys.path.insert(0, str(RAIZ / "airflow"))             # include.llm (agente, athena, config)
sys.path.insert(0, str(RAIZ / "scripts" / "fase-6"))  # _comum, só no modo vivo
sys.path.insert(0, str(RAIZ / "app"))                 # componentes, demo, tema

import streamlit as st  # noqa: E402

import componentes  # noqa: E402
import demo  # noqa: E402
import tema  # noqa: E402

from include.llm import agente, config  # noqa: E402

AMBIENTE = "prod"

# O MODO VEM DE VARIÁVEL DE AMBIENTE EXPLÍCITA, e o padrão é o app de verdade.
#
# Por que não deduzir da falta de credencial: um dia a sessão SSO expira na máquina do dono e o app
# viraria demonstração sem ninguém notar, servindo resposta gravada com cara de resposta nova. Erro
# que não falha é o que esta fase inteira passou achando. Para ser demonstração, alguém tem de
# dizer que é, e fica escrito onde o app foi publicado.
def modo_configurado() -> str:
    """O modo pedido, lido das duas portas que um deploy do Streamlit oferece.

    POR QUE DUAS. Na máquina, o modo vem de variável de ambiente
    (`RIDESHARE_APP_MODO=demo ./scripts/subir_app.sh`). No Streamlit Community Cloud, o que a tela
    de configuração oferece é a caixa de **Secrets**, em TOML, que vira `st.secrets`. Ler só uma
    das duas transformaria o deploy numa caça ao motivo de a página subir em modo vivo, procurar
    credencial e mostrar erro.

    `st.secrets` LEVANTA quando não existe arquivo de segredos, que é o caso normal no Mac. Por
    isso o acesso é protegido, e o padrão continua sendo `vivo` nos dois caminhos: para ser
    demonstração, alguém tem de dizer que é.
    """
    do_ambiente = os.environ.get("RIDESHARE_APP_MODO")
    if do_ambiente:
        return do_ambiente.strip().lower()
    try:
        return str(st.secrets.get("RIDESHARE_APP_MODO", "vivo")).strip().lower()
    except Exception:  # noqa: BLE001  (sem arquivo de segredos: é o caso normal fora da nuvem)
        return "vivo"


DEMONSTRACAO = modo_configurado() == "demo"

# O `_comum` NÃO é importado no topo de propósito: é ele que abre a porta da AWS e da API. No modo
# demonstração nenhum caminho da tela pode alcançá-lo, e o `test_app_demo.py` cobra isso lendo a
# árvore. Quem precisa dele importa dentro da função.

# Nem o modo sem dicionário (o comparador da medição) nem o seletor dev/prod aparecem na tela. O
# comparador é instrumento de MEDIÇÃO da fase, não função de usuário: um botão desses na tela
# convida a publicar como número do agente uma rodada feita sem o dicionário. Quem mede é o
# scripts/fase-6/avaliar.py.


@st.cache_resource(show_spinner="Montando o dicionário de dados (Glue + _gold.yml)...")
def preparar() -> dict:
    """Sessão, identidade, contexto e partições. UMA vez por processo — leia a docstring do módulo.

    `cache_resource` e não `cache_data`: o que volta aqui tem cliente do boto3 dentro, que é objeto
    vivo com credencial que se renova. `cache_data` serializaria o retorno e devolveria uma CÓPIA,
    o que para um cliente de nuvem não faz sentido.
    """
    import _comum

    return _comum.preparar(perfil=config.PERFIL_AWS, ambiente=AMBIENTE)


def main() -> None:
    st.set_page_config(
        page_title="Agente da Gold",
        page_icon="🚕",
        layout="centered",
        # Não há barra lateral desde 08/12/2026. `collapsed` fica escrito para o caso de uma
        # versão futura do Streamlit voltar a abrir alguma coisa ali por conta própria.
        initial_sidebar_state="collapsed",
    )
    tema.estilos()
    _topo()

    if DEMONSTRACAO:
        return _tela_de_demonstracao()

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

    # A IDENTIDADE ERRADA É PIOR QUE NENHUMA. Rodar como rideshare-admin funciona — e passa por
    # cima da camada 1 do guardrail, que é justamente o que o papel do agente prova. Uma resposta
    # certa vinda da identidade errada diria "passou" sobre uma camada desligada.
    #
    # A conferência ficou, o letreiro saiu: até 08/12/2026 o papel aparecia na barra lateral. Papel
    # do IAM não é informação de quem veio perguntar quantas corridas saíram do JFK. Ele continua
    # visível em "Como funciona por dentro", no fim da página.
    if "RideshareAgenteGold" not in identidade:
        st.error(
            f"Identidade inesperada: `{identidade}`. O app tem de rodar com o papel "
            "RideshareAgenteGold (só leitura da Gold). Rodar como admin funciona e é PIOR que não "
            "rodar: desliga a camada 1 do guardrail sem avisar."
        )
        return

    st.session_state.setdefault("gasto", 0.0)
    st.session_state.setdefault("perguntas", 0)
    st.session_state.setdefault("conversa", [])

    teto = config.TETO_SESSAO_DOLARES
    gasto = st.session_state["gasto"]
    estourou = gasto >= teto
    primeira = st.session_state["perguntas"] == 0
    previsto = config.CUSTO_DA_PRIMEIRA_PERGUNTA if primeira else config.CUSTO_POR_PERGUNTA_MORNA

    # O CHIP DO GASTO É O ÚNICO QUE SOBROU, e ele existe só no modo vivo. Os outros dois (recorte e
    # número de tabelas) viraram a linha de metadados do topo em 13/12/2026, porque eram metadado
    # do DADO. Este aqui é outra coisa: é o estado da sessão de quem está gastando, e a emenda do
    # ADR 0010 de 09/12/2026 decidiu que o custo mora no chip e no campo de conversa.
    # A largura máxima já está reservada: $0,00000 tem o mesmo tamanho de $0,12345.
    componentes.linha_chips(
        [
            componentes.chip(
                f"gasto: {componentes.dinheiro(gasto)} de {componentes.dinheiro(teto, 2)}",
                forte=True,
            )
        ]
    )
    # Esta frase FICA no modo vivo, onde o histórico de conversa continua existindo: sem ela,
    # "e em agosto?" recebe resposta confiante sobre outra coisa. No modo demonstração ela saiu,
    # porque lá cada clique SUBSTITUI a resposta anterior e não há conversa nenhuma para sugerir
    # continuidade. Ver `_tela_de_demonstracao`.
    componentes.aviso_de_independencia()

    # Os exemplos ficam SEMPRE; o convite em volta deles, só enquanto não há conversa.
    exemplo = componentes.exemplos(com_convite=not st.session_state["conversa"])

    for turno in st.session_state["conversa"]:
        _desenhar_turno(turno["pergunta"], turno["resposta"])

    if st.session_state["conversa"] and componentes.botao_limpar():
        # Só a conversa. O gasto e a contagem de perguntas sobrevivem de propósito: o dinheiro já
        # saiu, e zerar o contador aqui seria abrir um caminho para passar do teto da sessão
        # limpando a tela. Ver `componentes.botao_limpar`.
        st.session_state["conversa"] = []
        st.rerun()

    if estourou:
        st.warning(
            f"Esta sessão já gastou {componentes.dinheiro(gasto)}, e o teto é "
            f"{componentes.dinheiro(teto, 2)}. Feche e abra o app para começar outra."
        )

    # O CAMPO VAI DENTRO DE UM CONTÊINER, E ISSO É O QUE DECIDE ONDE ELE APARECE.
    # O `st.chat_input` chamado no corpo do app é FIXADO no pé da janela pelo Streamlit, e aí
    # nada consegue ficar abaixo dele: o rodapé ficava no meio da página, com o campo flutuando
    # por cima. Dentro de qualquer contêiner de layout, ele entra no fluxo do documento (está no
    # código do próprio Streamlit: `position = "bottom"` no corpo, `"inline"` aninhado).
    # O preço dessa escolha: numa conversa longa o campo desce com a página, em vez de ficar
    # sempre à mão. Numa sessão de poucas perguntas, que é o uso deste app, a ordem de leitura
    # vale mais.
    with st.container():
        # O TEXTO DO CAMPO É O QUE ELE PEDIU EM 13/12/2026, e o preço continua nele. A versão de
        # 09/12 evitava repetir o título ("Sua pergunta (gasta ~$0,0059)"); a de agora diz o que se
        # pode perguntar, que é o que ajuda quem nunca usou. O que não pode sair daqui é o custo do
        # Enter: a emenda do ADR 0010 põe o custo em dois lugares, e este é o único que responde
        # "quanto custa a PRÓXIMA pergunta", antes de ela ser feita.
        digitada = st.chat_input(
            f"Pergunte algo sobre as corridas (gasta ~{componentes.dinheiro(previsto, 4)})",
            disabled=estourou,
        )

    # O ENTER (ou o clique num exemplo) É A AUTORIZAÇÃO DE GASTO. No terminal se autoriza a rodada
    # inteira uma vez; aqui, cada pergunta. Ver `_comum.autorizar` e a emenda do ADR 0010.
    pergunta = (digitada or exemplo or "").strip()
    if pergunta and not estourou:
        _responder(pergunta, estado, teto)

    # O CONTEÚDO SECUNDÁRIO VEM DEPOIS DA RESPOSTA desde 13/12/2026. Até aqui eram três expanders
    # antes da conversa, e isso fazia a primeira tela ser uma lista de coisas para abrir.
    import _comum

    componentes.secao_sobre_o_projeto(
        identidade=identidade,
        banco=config.BANCO[AMBIENTE],
        workgroup=config.WORKGROUP,
        modelo=config.MODELO,
        esforco=config.ESFORCO,
        prefixo=len(estado["prefixo"]),
        autorizado_por=_comum.quem_autorizou(),
    )
    componentes.rodape()


def _topo() -> None:
    """Eyebrow, título, uma linha de metadados e uma linha de confiança. Igual nos dois modos.

    A LINHA DE METADADOS É DERIVADA DO `config`, nunca escrita à mão: o recorte sai do
    `RECORTE_DOS_DADOS` e o número de tabelas sai do `TABELAS_NUCLEO`. Esta tela já publicou um
    recorte velho uma vez, em 10/12/2026, porque o mesmo mês estava copiado em dois lugares.
    """
    componentes.cabecalho(
        "Agente de dados · texto → SQL",
        "Pergunte em português sobre as corridas de Nova York",
        emoji="🤖",
    )
    de, ate = config.RECORTE_DOS_DADOS
    componentes.linha_de_metadados(
        [
            "Corridas de app em NYC (TLC)",
            componentes.periodo_curto(de, ate),
            f"{len(config.TABELAS_NUCLEO)} tabelas",
            "Athena + Claude",
        ]
    )
    componentes.linha_de_confianca()


def _tela_de_demonstracao() -> None:
    """A versão pública: quatro perguntas gravadas, nenhuma chamada a nada.

    O QUE ESTA FUNÇÃO NÃO TEM, e é o ponto dela: `_comum`, boto3, anthropic, credencial, teto de
    gasto. Não é que ela evita usar; é que não existe caminho daqui até lá. Por isso o app pode
    ficar de pé num servidor público sem nenhuma chave.

    O que ela tem é o MESMO `_desenhar_turno` do app vivo, com o mesmo `_mostrar`. A tela que a
    pessoa vê é a tela de verdade, com SQL, custo e megabytes da execução que foi gravada.
    """
    try:
        gravado_em, gravadas = demo.carregar()
    except (FileNotFoundError, ValueError) as erro:
        st.error(f"Modo demonstração sem respostas para mostrar: {erro}")
        return

    # O AVISO APARECE UMA VEZ SÓ NA PÁGINA, e é a primeira coisa depois do topo: quem clica tem de
    # saber que a resposta é gravada ANTES de clicar. Era um `st.info` de quatro linhas até
    # 13/12/2026, e ele sozinho empurrava as quatro perguntas para fora da primeira tela.
    componentes.aviso_de_demonstracao(gravado_em)

    # A ETIQUETA DE CADA CARTÃO SAI DA RESPOSTA GRAVADA (situação e número de linhas do resultado),
    # nunca do texto da pergunta: regravar as quatro com outras palavras não pode deixar a etiqueta
    # errada em silêncio. Ver `componentes.etiqueta_do_comportamento`.
    cartoes = [
        (
            componentes.etiqueta_do_comportamento(
                r.situacao, None if r.resultado is None else len(r.resultado)
            ),
            pergunta,
        )
        for pergunta, r in gravadas.items()
    ]

    escolhida = st.session_state.get("demo_escolhida")
    clicada = componentes.cartoes_de_pergunta(cartoes, selecionada=escolhida)
    if clicada and clicada != escolhida:
        # UMA RESPOSTA POR VEZ: o clique SUBSTITUI a anterior, em vez de empilhar como conversa.
        # Aqui não há conversa de verdade (o agente nunca lê a pergunta anterior), e empilhar
        # respostas gravadas fazia a página crescer para baixo e duplicar a mesma resposta quando
        # alguém clicava duas vezes no mesmo cartão.
        #
        # O `rerun` existe para o DESTAQUE do cartão: o botão só devolve `True` na execução em que
        # foi clicado, e os cartões já tinham sido desenhados com a escolha anterior. Sem ele, o
        # cartão certo só acenderia na interação seguinte. No modo demonstração reexecutar não
        # custa nada: não existe chamada paga em caminho nenhum desta tela.
        st.session_state["demo_escolhida"] = clicada
        st.rerun()

    if escolhida:
        _desenhar_turno(escolhida, gravadas[escolhida])

    # NENHUM ELEMENTO DESATIVADO NA TELA. Aqui havia um `st.chat_input(disabled=True)` com o motivo
    # escrito dentro dele, que é o lugar onde ninguém lê: campo desativado promete uma ação que a
    # página não tem. A linha abaixo diz onde a pergunta livre existe de verdade.
    componentes.linha_para_rodar_local()

    componentes.secao_sobre_o_projeto(
        # O papel e o workgroup são fatos do repositório (infra/terraform), não leitura ao vivo.
        # O tamanho do prefixo é medição, e por isso não aparece aqui: ver `aba_por_dentro`.
        identidade="RideshareAgenteGold",
        banco=config.BANCO[AMBIENTE],
        workgroup=config.WORKGROUP,
        modelo=config.MODELO,
        esforco=config.ESFORCO,
        prefixo=None,
        autorizado_por=None,
        gravado=True,
    )
    componentes.rodape()


def _responder(pergunta: str, estado: dict, teto: float) -> None:
    """Uma pergunta: autoriza, desenha a pergunta, chama o agente e guarda o turno.

    A pergunta é desenhada ANTES da chamada, e a resposta no mesmo lugar onde o rodinha de espera
    aparece. É o que faz a espera de alguns segundos parecer uma conversa em vez de uma tela
    congelada.
    """
    import _comum

    try:
        _comum.autorizar(
            origem="envio no campo de conversa do app Streamlit",
            gasto_acumulado=st.session_state["gasto"],
            teto=teto,
        )
    except _comum.TetoDaSessaoEstourado as erro:
        st.error(str(erro))
        return

    with st.chat_message("user", avatar=":material/person:"):
        st.write(pergunta)

    with st.chat_message("assistant", avatar=":material/local_taxi:"):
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
                # A chamada foi paga e a resposta não serve (cortada ou recusada). Dizer isso é
                # melhor que mostrar meia resposta: SQL cortado pode ser SQL válido com outro
                # sentido. O turno NÃO entra no histórico: não há resposta para guardar.
                st.error(f"A chamada à API não deu resposta utilizável: {erro}")
                return
        _mostrar(resposta)

    st.session_state["gasto"] += resposta.gasto.dolares
    st.session_state["perguntas"] += 1
    st.session_state["conversa"].append({"pergunta": pergunta, "resposta": resposta})


def _desenhar_turno(pergunta: str, resposta: agente.Resposta) -> None:
    """Um turno do histórico, redesenhado a cada reexecução do script."""
    with st.chat_message("user", avatar=":material/person:"):
        st.write(pergunta)
    with st.chat_message("assistant", avatar=":material/local_taxi:"):
        _mostrar(resposta)


def _mostrar(resposta: agente.Resposta) -> None:
    """As cinco saídas do agente, cada uma com a cara do que ela é.

    Nenhuma delas é escondida nem maquiada: "não sei" dito na cara é o comportamento que se quer de
    um sistema que fala com número. Esconder o barrado ou o erro do Athena faria o app parecer mais
    inteligente e ser menos confiável.
    """
    resultado = resposta.resultado

    if resposta.situacao == "ok":
        st.markdown(resposta.texto)
        # A TABELA SÓ APARECE COM MAIS DE UMA LINHA. Com uma linha, a frase já é a resposta inteira
        # e a tabela seria a mesma coisa duas vezes. Com cinco, o parágrafo obriga quem lê a
        # comparar cinco números de cabeça, que é o trabalho que a tabela faz melhor.
        if resultado is not None and len(resultado) > 1:
            componentes.tabela_do_resultado(resultado.colunas, resultado.linhas)
    elif resposta.situacao == "conceito":
        # TAREFA 3: respondeu pelo dicionário, sem tocar no dado. É resposta, não falha.
        st.markdown(resposta.texto)
        componentes.nota_de_conceito()
    elif resposta.situacao == "nao_respondivel":
        # Recusa tem cara própria, discreta: é comportamento esperado, não erro. Ver
        # `componentes.resposta_recusada`.
        componentes.resposta_recusada(resposta.texto)
    elif resposta.situacao == "barrado":
        st.error(f"O SQL foi reprovado pelo validador duas vezes: {resposta.motivo}")
    elif resposta.situacao == "erro_no_athena":
        st.error(f"O Athena recusou a consulta: {resposta.motivo}")

    with st.expander("Como esta resposta foi produzida", expanded=False):
        if resposta.sql:
            st.caption(
                "SQL executado no Athena (o mesmo texto que foi para a AWS, só quebrado em linhas "
                "para caber na tela):"
            )
            st.code(componentes.sql_para_ler(resposta.sql), language="sql")
        else:
            st.caption("Nenhum SQL: a pergunta não virou consulta.")

        g = resposta.gasto
        componentes.linha_de_metricas(
            dolares=g.dolares,
            megabytes=None if resultado is None else resultado.megabytes_varridos,
            tentativas=resposta.tentativas_de_sql,
            chamadas=g.chamadas,
            linhas_no_resultado=None if resultado is None else len(resultado),
            leitura_cache=g.leitura_cache,
        )

        if resultado is not None and resultado.truncado:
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


main()
