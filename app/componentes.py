"""Os pedaços de tela do app: cabeçalho, chips, painéis de contexto e rodapé.

PORTE DO `frotas/ui/componentes.py` do `dashboard-financeiro-frotas`, com os mesmos nomes de classe
CSS (prefixo `fv-` trocado por `ag-`) e as mesmas regras do design system Bancada:

  - rótulo em mono e versalete, acromático: no Bancada, cor pertence ao DADO, nunca ao cromo da
    interface;
  - separação por FIO e espaço, nunca por inversão de fundo nem por sombra;
  - glifo de plataforma acompanha o nome, herda a tinta e não entra em círculo preenchido.

Só desenho mora aqui. Nenhuma regra do agente, nenhuma chamada paga, nenhum acesso à AWS: é a mesma
fronteira que o `agente_streamlit.py` já respeitava (ADR 0024).
"""

from __future__ import annotations

from html import escape
from typing import Sequence

import streamlit as st
from streamlit.components.v1 import iframe

# ---------------------------------------------------------------------------
# Identidade (as mesmas constantes do rodapé do dashboard de frotas)
# ---------------------------------------------------------------------------
AUTOR = "Ronald Martins"
PORTFOLIO = "rmartinsdev.com.br"
GITHUB = "https://github.com/ronaldmartinsx"
LINKEDIN = "https://www.linkedin.com/in/ronaldmartinsx/"
REPOSITORIO = "https://github.com/ronaldmartinsx/rideshare-marketplace-intelligence"

# O relatório do Power BI publicado pelo "Publicar na Web" (público, sem login). O mesmo endereço
# que está no README.md e no powerbi/README.md, e o `test_app_tema.py` reprova se divergirem: três
# cópias de um link é o jeito mais fácil de ter duas erradas.
RELATORIO_PBI = (
    "https://app.powerbi.com/view?r=eyJrIjoiMmMwODgyYjUtNjYxOS00MjlkLTg3ZTctNGNlZTQ0MDU1ZjE1Iiwi"
    "dCI6IjJhNWJlYTI4LWFkNmItNDYxNi05ZjBkLWFmN2U5M2U5MDQyZCJ9"
)

# O sinal secundário da marca (direção A), igual ao rodapé do portfólio e do dashboard de frotas.
_SINAL_MARCA = """\
<svg viewBox="0 0 94 64" height="24" role="img" aria-label="Ronald Martins" style="display:block">
  <rect fill="currentColor" x="11" y="20" width="4.8" height="32"/>
  <path d="M13.4 29A9.6 9.6 0 0 1 23.6 20.6" fill="none" stroke="currentColor" stroke-width="4.8"/>
  <rect x="38" y="20" width="4.6" height="32" fill="currentColor" opacity=".55"/>
  <path d="M54 25.5 64.5 34 54 42.5" fill="none" stroke="currentColor" stroke-width="4.6" opacity=".55"/>
</svg>"""

_GLIFOS = {
    "github": '<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" '
              'aria-hidden="true" style="flex:none"><path d="M12 .297c-6.63 0-12 5.373-12 12 0 '
              '5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338'
              '.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729'
              '.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-'
              '.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22'
              '-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 '
              '1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 '
              '3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 '
              '2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 '
              '12.297c0-6.627-5.373-12-12-12"/></svg>',
    "linkedin": '<svg viewBox="0 0 448 512" width="13" height="13" fill="currentColor" '
                'aria-hidden="true" style="flex:none"><path d="M100.28 448H7.4V148.9h92.88zM53.79 '
                '108.1C24.09 108.1 0 83.5 0 53.8a53.79 53.79 0 0 1 107.58 0c0 29.7-24.1 54.3-53.79 '
                '54.3zM447.9 448h-92.68V302.4c0-34.7-.7-79.2-48.29-79.2-48.29 0-55.69 37.7-55.69 '
                '76.7V448h-92.78V148.9h89.08v40.8h1.3c12.4-23.5 42.69-48.3 87.88-48.3 94 0 111.28 '
                '61.9 111.28 142.3V448z"/></svg>',
}


# ---------------------------------------------------------------------------
# Número na tela
# ---------------------------------------------------------------------------
def dinheiro(valor: float, casas: int = 5) -> str:
    """`0.04162` vira `$0,04162`. Vírgula decimal, porque a tela toda fala português.

    Existe como função porque estava escrito à mão em cinco lugares com `f"${x:.4f}"`, e aí o app
    dizia `$0.0416` numa tela em que todo o resto usa vírgula. É formatação, não cálculo: os
    dígitos são os mesmos, na mesma ordem, que é a fronteira que este projeto inteiro respeita.
    """
    return f"${valor:.{casas}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Cabeçalho horizontal
# ---------------------------------------------------------------------------
def cabecalho(kicker: str, titulo: str, *, emoji: str = "") -> None:
    """Kicker em versalete, depois o título. Duas camadas, de cima para baixo.

    Substitui a barra lateral que existia até 08/12/2026. O motivo é de leitura: painel de métricas
    à esquerda é a gramática de dashboard, e promete filtro onde não há filtro nenhum. Num app de
    uma pergunta, o que o leitor precisa saber antes de digitar cabe numa faixa horizontal.
    """
    # O emoji fica FORA do `<span>` do versalete: dentro dele o `text-transform: uppercase` e o
    # `letter-spacing` de 0,14em se aplicam ao glifo também, e ele sai descolado da primeira
    # palavra. Fora, ele é só um ícone antes do rótulo.
    # O emoji vai num `<span>` PRÓPRIO, e não colado no do versalete. Dentro dele ele herdaria o
    # corpo de 12px e o `letter-spacing` de 0,14em: sai minúsculo, descolado e lavado, que foi
    # exatamente o que apareceu na primeira versão. Aqui ele tem corpo próprio de 20px.
    prefixo = f'<span class="ag-kicker__emoji">{emoji}</span>' if emoji else ""
    st.markdown(
        f'{prefixo}<span class="ag-kicker">{escape(kicker)}</span>', unsafe_allow_html=True
    )
    st.title(titulo)


def chip(texto: str, *, forte: bool = False) -> str:
    """Um chip de contexto, em HTML. `forte` escurece a tinta e o fio, para o que não é ambiente."""
    classe = "ag-chip ag-chip--forte" if forte else "ag-chip"
    return f'<span class="{classe}">{escape(texto)}</span>'


def linha_chips(chips: Sequence[str]) -> None:
    """A faixa de chips. Vem logo abaixo do título, nunca num rodapé de procedência.

    Contexto de apuração é o que se precisa saber ANTES de ler o número, e não depois.
    """
    if not chips:
        return
    st.markdown(f'<div class="ag-chips">{"".join(chips)}</div>', unsafe_allow_html=True)


def numero_br(valor: int) -> str:
    """`16198` vira `16.198`. Mesma fronteira do `dinheiro()`: formata, não calcula."""
    return f"{valor:,}".replace(",", ".")


_MESES = ("jan", "fev", "mar", "abr", "mai", "jun",
          "jul", "ago", "set", "out", "nov", "dez")


def mes_curto(aaaa_mm: str) -> str:
    """`2026-10` vira `out/2026`, para a linha de metadados caber numa linha só.

    O ARGUMENTO VEM DO `config.RECORTE_DOS_DADOS`, nunca escrito aqui à mão. Esta tela já publicou
    um recorte velho uma vez (10/12/2026): o mês estava copiado em dois lugares e só um foi
    atualizado. Formato é trabalho de tela; qual é o mês é fato do dado.
    """
    ano, _, mes = aaaa_mm.partition("-")
    return f"{_MESES[int(mes) - 1]}/{ano}"


def periodo_curto(de: str, ate: str) -> str:
    """`2024-01`, `2026-10` vira `jan/2024–out/2026`."""
    return f"{mes_curto(de)}–{mes_curto(ate)}"


def _com_separador(itens: Sequence[str]) -> str:
    return '<span class="ag-sep">·</span>'.join(itens)


def linha_de_metadados(itens: Sequence[str], *, com_relatorio: bool = True) -> None:
    """A linha cinza do topo: de que dado se trata, em uma linha, em mono.

    SUBSTITUIU OS TRÊS CHIPS em 13/12/2026. Os chips eram três blocos com fio, alinhados, e
    carregavam a mesma informação que cabe numa linha de texto: período, tabelas e ambiente. Três
    caixas para dizer isso empurravam a ação principal (as perguntas) para fora da primeira tela.

    O chip do GASTO não veio para cá, e isso é decisão: ele não é metadado do dado, é o estado da
    sessão de quem está gastando. Ele continua como chip, no modo vivo, logo abaixo desta faixa.
    """
    partes = list(itens)
    if com_relatorio:
        partes.append(
            f'<a href="{escape(RELATORIO_PBI)}" target="_blank" rel="noopener">Power BI</a>'
        )
    st.markdown(f'<div class="ag-meta">{_com_separador(partes)}</div>', unsafe_allow_html=True)


def linha_de_confianca() -> None:
    """O "como funciona por dentro" resumido numa linha, acima da dobra.

    POR QUE ELA EXISTE. O painel com as três barreiras continua no fim da página, inteiro, mas ele
    é recolhido: quem abre o app e vai embora em dez segundos nunca o vê. O que essa pessoa precisa
    saber é que o número não foi escrito pelo modelo. Isso cabe em quatro afirmações curtas, e cada
    uma delas é verificável no painel completo.
    """
    st.markdown(
        '<div class="ag-confianca">'
        + _com_separador(
            (
                "Só leitura",
                "teto de 1 GiB por consulta",
                "SQL validado antes de rodar",
                "o número sempre vem do banco",
            )
        )
        + "</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# A faixa do modo demonstração
# ---------------------------------------------------------------------------
def data_br(iso: str) -> str:
    """`2026-12-09` vira `09/12/2026`. A tela toda fala português, inclusive as datas."""
    ano, mes, dia = iso.split("-")
    return f"{dia}/{mes}/{ano}"


def aviso_de_demonstracao(gravado_em: str) -> None:
    """Diz, antes de qualquer resposta, que elas são gravadas, de quando, e onde roda ao vivo.

    POR QUE ELE É FIXO E NÃO UM AVISO RECOLHIDO. Uma resposta gravada que apareça como se o agente
    tivesse acabado de consultar o dado é registro fabricado, e nenhum rótulo escondido conserta
    isso. A pessoa tem de saber ANTES de clicar, não depois de procurar.

    DE CAIXA PARA LINHA, EM 13/12/2026, e o que ele afirma não mudou. O `st.info` ocupava quatro
    linhas de texto no topo, com véu azul, e empurrava as quatro perguntas para fora da primeira
    tela. O que ele precisa dizer cabe em duas frases: que é gravado, de quando, e que a pergunta
    livre existe na versão local. O resto (o SQL, o custo e os bytes daquela execução) está em cada
    resposta, que é onde se confere.

    ELE APARECE UMA VEZ SÓ NA PÁGINA, e tem teste: dois avisos dizendo a mesma coisa é o jeito mais
    rápido de quem lê parar de ler os dois.
    """
    st.markdown(
        '<div class="ag-demo"><strong>Modo demonstração:</strong> respostas reais gravadas em '
        f"{escape(data_br(gravado_em))}. A pergunta livre roda só na versão local."
        "</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Aba 1: o que este agente responde
# ---------------------------------------------------------------------------
# PARA QUEM ESTE PAINEL EXISTE: para quem abre o app sem saber o que é. Sem ele, a primeira
# pergunta de quem chega de fora tem boa chance de cair fora do escopo, receber um
# "não dá para responder com estas tabelas" e parecer que o app travou.
#
# O QUE O DADO NÃO TEM, E POR QUE ESTA LISTA É MAIS CURTA QUE A DO ANEXO A DAS PERGUNTAS-OURO:
# o Anexo A listava gorjeta e clima como ausentes, e a rodada lacrada de 06/12/2026 provou que as
# duas EXISTEM (`gorjetas_total` na `fct_demanda_zona_hora`, e as cinco colunas de clima na
# `dim_tempo_hora`, nulas nos meses que a Silver do clima ainda não tem). Pôr aqui uma lista com
# duas afirmações falsas seria publicar para recrutador o defeito que a fase achou. O anexo foi
# corrigido no mesmo commit.
NAO_RESPONDE = (
    "cancelamento de corrida",
    "identidade ou ganho líquido do motorista",
    "tempo ocioso entre corridas",
    "identidade do passageiro",
    "avaliação ou nota",
    "trânsito",
)

EXEMPLOS = (
    "Quantas corridas saíram do JFK em setembro de 2026?",
    "Qual foi o take rate da Uber em agosto de 2026?",
    "Quais as 5 zonas com mais corridas em julho de 2026?",
    "O que significa take rate neste projeto?",
)


def aba_do_que_responde() -> None:
    """O contexto do dado. Era um expander no topo até 13/12/2026, hoje é a primeira aba do fim.

    POR QUE DESCEU. Três painéis recolhidos antes da ação transformavam a primeira tela numa lista
    de coisas para abrir. Quem chega quer ver o agente responder; quem quiser saber de onde vem o
    dado desce a página e acha. O texto é o mesmo, palavra por palavra: só o lugar mudou.
    """
    # O recorte de tempo e o número de tabelas NÃO se repetem aqui: eles estão na linha de
    # metadados do topo, visível o tempo todo. Dizer de novo gastaria a atenção de quem veio
    # atrás do que ainda não sabe.
    st.markdown(
        f"""
O dado é de **corridas de aplicativo em Nova York** (Uber e Lyft), publicado pela **TLC**, a
agência de táxi e limusine da cidade.

**O número nunca é escrito pelo modelo.** Ele vem da consulta que roda no banco, e a consulta fica
à mostra em cada resposta, em "Como esta resposta foi produzida". As barreiras que garantem isso
estão na aba "Por dentro".

**O que o dado não tem,** e por isso ele vai recusar: {", ".join(NAO_RESPONDE)}. A previsão de
demanda existe no projeto, e fica **fora** do alcance do agente de propósito, para ele nunca somar
realizado com previsto.
"""
    )


def exemplos(
    *,
    com_convite: bool,
    opcoes: Sequence[str] = EXEMPLOS,
    convite_corpo: str = "Escreva a sua no campo abaixo, ou comece por uma destas:",
) -> str | None:
    """Os quatro exemplos clicáveis, e o convite quando ainda não há conversa.

    ELES FICAM NA TELA SEMPRE, e isso mudou em 09/12/2026. Antes sumiam depois da primeira
    pergunta, e o efeito prático era um defeito: quem clicava num segundo exemplo via as sugestões
    desaparecerem sem nada acontecer. O clique chegava numa reexecução em que este bloco já não
    era desenhado, então ninguém lia a escolha. Sumir depois do primeiro uso também era a decisão
    errada de produto: a segunda pergunta é a que mostra que o agente responde mais de uma coisa.

    COMO A SELEÇÃO É LIDA, e por que esta função NÃO escreve no estado do widget. O Streamlit
    reexecuta o script a cada interação e a seleção PERMANECE marcada. Ler o valor cru faria a
    mesma pergunta ser refeita, e PAGA, a cada tecla digitada no campo de conversa.

    A saída óbvia seria zerar a seleção depois de processar, escrevendo `None` na chave do widget
    no começo da reexecução seguinte. **Isso apagaria o clique seguinte**, e é o defeito que esta
    versão existe para consertar: quando a pessoa clica em outro exemplo, o novo valor chega do
    navegador ANTES de o script rodar, já dentro do `st.session_state`. Zerar ali em cima jogaria
    fora exatamente a escolha nova.

    Então o controle fica numa chave SEPARADA, `exemplo_ja_feito`, que guarda a última escolha
    processada. Clique em outro exemplo: valor diferente, processa. Reexecução por qualquer outro
    motivo: valor igual, não processa. Desmarcar o exemplo limpa a memória, e é isso que permite
    repetir a MESMA pergunta: desmarcar e marcar de novo.
    """
    if com_convite:
        st.markdown(
            '<div class="ag-convite">'
            '<p class="ag-convite__titulo">Nenhuma pergunta ainda</p>'
            f'<p class="ag-convite__corpo">{escape(convite_corpo)}</p>' 
            "</div>",
            unsafe_allow_html=True,
        )

    escolhido = st.pills(
        "Exemplos de pergunta",
        options=list(opcoes),
        selection_mode="single",
        key="exemplo",
        label_visibility="collapsed",
    )
    if not escolhido:
        # Desmarcou: libera o mesmo exemplo para ser pedido outra vez.
        st.session_state.pop("exemplo_ja_feito", None)
        return None
    if escolhido == st.session_state.get("exemplo_ja_feito"):
        return None

    st.session_state["exemplo_ja_feito"] = escolhido
    return escolhido


def botao_limpar() -> bool:
    """Limpa a conversa da tela. NÃO zera o gasto, e isso é decisão, não esquecimento.

    O dinheiro já saiu: um botão que apagasse o contador junto viraria o jeito mais fácil de
    passar por cima do teto da sessão, bastando limpar a tela a cada três perguntas. O que ele
    limpa é o que está na tela; o teto continua contando a sessão inteira, que é o que ele existe
    para contar.
    """
    esquerda, direita = st.columns([3, 1])
    with direita:
        return st.button(
            "Limpar conversa",
            icon=":material/mop:",
            use_container_width=True,
            help="Apaga as perguntas da tela. O gasto da sessão continua contando.",
        )


# ---------------------------------------------------------------------------
# Os cartões de pergunta (13/12/2026)
# ---------------------------------------------------------------------------
# A ETIQUETA DE CADA CARTÃO É DERIVADA DA RESPOSTA GRAVADA, NUNCA DO TEXTO DA PERGUNTA.
#
# A tentação era casar por pedaço do texto ("JFK" é contagem, "5 zonas" é ranking). No dia em que
# as quatro perguntas forem regravadas com outras palavras, essa tabela fica errada em silêncio,
# que é o defeito que esta fase passou inteira achando: nada falha, só passa a mentir. A situação e
# o número de linhas do resultado são o que a execução de verdade produziu, então a etiqueta é
# consequência do que aconteceu, e não um rótulo escrito à mão em cima.
def etiqueta_do_comportamento(situacao: str, linhas: int | None) -> str:
    """O que aquele clique demonstra, em duas palavras, para quem ainda não clicou."""
    if situacao == "ok":
        return "RANKING" if (linhas or 0) > 1 else "CONTAGEM"
    if situacao == "conceito":
        return "CONCEITO · sem consulta"
    if situacao == "nao_respondivel":
        return "RECUSA · dado que não existe"
    if situacao == "barrado":
        return "SQL BARRADO PELO VALIDADOR"
    if situacao == "erro_no_athena":
        return "ERRO NO ATHENA"
    return "RESPOSTA"


_MARCA_DO_CARTAO = '<span class="ag-cartao-marca"></span>'


def cartoes_de_pergunta(
    cartoes: Sequence[tuple[str, str]], *, selecionada: str | None = None
) -> str | None:
    """A grade 2x2 de perguntas clicáveis. Devolve a pergunta clicada NESTA execução, ou `None`.

    POR QUE BOTÃO E NÃO `st.pills`. O pill guarda a seleção e sobrevive à reexecução, e foi por isso
    que o código dos exemplos precisou de uma chave de controle (`exemplo_ja_feito`) para não refazer
    a mesma pergunta, PAGA, a cada tecla digitada. O botão não guarda nada: ele devolve `True` só na
    execução em que foi clicado. Aqui, onde cada clique troca a resposta que está na tela, isso é
    exatamente o que se quer, e acaba com a duplicação de clicar duas vezes na mesma pergunta.

    O TEXTO NÃO É TRUNCADO, e isso é CSS, não sorte: pergunta cortada obriga a adivinhar o que o
    clique vai perguntar. O destaque do cartão escolhido também é CSS, e se ele falhar (o seletor
    usa `data-testid`, que é interno do Streamlit) a escolha continua valendo: ela mora no
    `session_state`, não no desenho.
    """
    clicada: str | None = None
    for inicio in range(0, len(cartoes), 2):
        colunas = st.columns(2, gap="small")
        for passo, (etiqueta, pergunta) in enumerate(cartoes[inicio:inicio + 2]):
            indice = inicio + passo
            with colunas[passo], st.container(border=True):
                marca = _MARCA_DO_CARTAO if pergunta == selecionada else ""
                st.markdown(
                    f'<span class="ag-etiqueta">{escape(etiqueta)}</span>{marca}',
                    unsafe_allow_html=True,
                )
                if st.button(pergunta, key=f"cartao_{indice}", use_container_width=True):
                    clicada = pergunta
    return clicada


def linha_para_rodar_local() -> None:
    """O que ficou no lugar do campo de pergunta desativado, no modo demonstração.

    Campo desativado é um elemento que promete uma ação que não existe naquela página: a pessoa
    clica, nada acontece, e o motivo está escrito dentro do campo, que é o lugar onde ninguém lê.
    Uma linha com o caminho de verdade (rodar localmente) não promete nada que ela não cumpra.
    """
    st.markdown(
        '<div class="ag-convite-local">Quer fazer sua própria pergunta? Rode localmente → '
        f'<a href="{escape(REPOSITORIO)}#readme" target="_blank" rel="noopener">'
        "instruções no GitHub</a></div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# A área de resposta
# ---------------------------------------------------------------------------
def resposta_recusada(texto: str) -> None:
    """A recusa, com fio âmbar e ícone. Discreta de propósito.

    RECUSAR É COMPORTAMENTO ESPERADO, não falha. Pintar isso de vermelho, ou com a mesma cara de
    um erro do Athena, ensinaria a coisa errada a quem abre o app pela primeira vez: o agente que
    diz "este dado não existe" está fazendo exatamente o que se quer dele, e foi medido por isso
    (a família N do conjunto-ouro).
    """
    st.markdown(
        '<div class="ag-recusa">'
        '<span class="ag-recusa__icone">&#9888;</span>'
        '<span><span class="ag-recusa__titulo">Fora do que o dado responde</span>'
        f"{escape(texto)}</span>"
        "</div>",
        unsafe_allow_html=True,
    )


def nota_de_conceito() -> None:
    """A etiqueta pequena da resposta de conceito: ela não tocou no dado, e isso precisa aparecer."""
    st.markdown(
        '<span class="ag-etiqueta">Do dicionário de dados · nenhuma consulta foi executada</span>',
        unsafe_allow_html=True,
    )


def _inteiro(celula: object) -> int | None:
    texto = str(celula).strip()
    return int(texto) if texto.isdigit() else None


def tabela_do_resultado(
    colunas: Sequence[str], linhas: Sequence[Sequence[object]], *, maximo: int = 10
) -> None:
    """O resultado em tabela, com barra na coluna de valor. Só vale a pena com mais de uma linha.

    POR QUE EXISTE: cinco nomes e cinco números dentro de um parágrafo obrigam a pessoa a comparar
    de cabeça. A tabela é o mesmo dado, na ordem em que a consulta devolveu, e a barra transforma a
    comparação em coisa que se vê. O texto da resposta continua acima, inteiro: a tabela acrescenta,
    não substitui.

    POR QUE DESENHADA À MÃO e não `st.dataframe`: a ordem do ranking tem de ser a da consulta (o
    gráfico de barras do Streamlit reordena por categoria), o número tem de sair com separador de
    milhar em português, e a barra tem de ser o fio do design system, não o azul padrão.
    """
    if not linhas:
        return

    # A coluna de valor é a ÚLTIMA cujas células são todas inteiras. É ela que ganha a barra; se
    # não houver nenhuma (resultado só de texto), a tabela sai sem barra, e está certo assim.
    indice_valor = None
    for indice in reversed(range(len(colunas))):
        if all(_inteiro(linha[indice]) is not None for linha in linhas):
            indice_valor = indice
            break
    maior = (
        max(_inteiro(linha[indice_valor]) or 0 for linha in linhas)
        if indice_valor is not None
        else 0
    )

    cabecalho_html = "".join(f"<th>{escape(str(c))}</th>" for c in colunas)
    corpo = []
    for linha in linhas[:maximo]:
        celulas = []
        for indice, celula in enumerate(linha):
            valor = _inteiro(celula)
            if indice == indice_valor and valor is not None:
                largura = (valor / maior * 100) if maior else 0
                celulas.append(
                    '<td class="ag-tabela__valor">'
                    f'<span class="ag-tabela__barra" style="width:{largura:.1f}%"></span>'
                    f"<span>{numero_br(valor)}</span></td>"
                )
            elif valor is not None:
                celulas.append(f'<td class="ag-tabela__num">{numero_br(valor)}</td>')
            else:
                celulas.append(f"<td>{escape(str(celula))}</td>")
        corpo.append(f"<tr>{''.join(celulas)}</tr>")

    st.markdown(
        f'<table class="ag-tabela"><thead><tr>{cabecalho_html}</tr></thead>'
        f"<tbody>{''.join(corpo)}</tbody></table>",
        unsafe_allow_html=True,
    )


def sql_para_ler(sql: str) -> str:
    """O MESMO SQL, quebrado em linhas para caber na tela sem rolagem horizontal.

    O QUE ESTA FUNÇÃO NÃO PODE FAZER: mudar a consulta. Ela só mexe em espaço em branco, pelo
    próprio `sqlglot` que o validador usa para ler a árvore, e se o parse falhar ela devolve o texto
    cru. A tela diz "SQL executado no Athena": mostrar ali algo diferente do que foi executado
    seria a mesma categoria de defeito que esta fase passou o tempo todo consertando, com a
    agravante de estar numa página pública.
    """
    try:
        import sqlglot

        pronto = sqlglot.transpile(sql, read="athena", write="athena", pretty=True)
    except Exception:  # noqa: BLE001  (parse falhou: o texto cru é a verdade, e ele serve)
        return sql
    return pronto[0] if pronto else sql


def linha_de_metricas(
    *, dolares: float, megabytes: float | None, tentativas: int,
    chamadas: int, linhas_no_resultado: int | None, leitura_cache: int,
) -> None:
    """Uma linha com as três que importam, e uma linha menor com o resto.

    ERAM SEIS `st.metric` ATÉ 13/12/2026, em dois blocos de três. Métrica grande é o visual de
    destaque do Power BI, e dar esse peso a "chamadas à API" dentro de um painel técnico competia
    com a resposta, que é o que a pessoa veio ler. As três de cima são as que alguém usaria para
    auditar a execução: quanto custou, quanto varreu, e quantas vezes o SQL precisou ser reescrito.
    """
    varrido = f"{megabytes:.1f} MB varridos".replace(".", ",") if megabytes is not None else "sem consulta no Athena"
    st.markdown(
        '<div class="ag-metricas">'
        + _com_separador((f"Custo {dinheiro(dolares)}", varrido,
                          f"{tentativas} tentativa{'s' if tentativas != 1 else ''} de SQL"))
        + "</div>",
        unsafe_allow_html=True,
    )
    detalhe = [f"{chamadas} chamada{'s' if chamadas != 1 else ''} à API"]
    if linhas_no_resultado is not None:
        detalhe.append(f"{numero_br(linhas_no_resultado)} linha"
                       f"{'s' if linhas_no_resultado != 1 else ''} no resultado")
    detalhe.append(f"{numero_br(leitura_cache)} tokens lidos do cache")
    st.markdown(
        f'<div class="ag-metricas--detalhe">{_com_separador(detalhe)}</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Aba 3: o relatório do Power BI
# ---------------------------------------------------------------------------
def aba_do_relatorio(*, altura: int = 560) -> None:
    """O relatório publicado: o link sempre, o quadro só depois do clique.

    POR QUE O IFRAME NÃO NASCE NA TELA, e isto mudou com a chegada das abas (13/12/2026). O
    `st.expander` desenha o conteúdo recolhido, mas o `st.tabs` desenha as TRÊS abas de uma vez,
    então um `iframe` solto aqui passaria a carregar o relatório inteiro, de um terceiro, em toda
    abertura da página, para todo visitante, inclusive no celular. O link funciona em qualquer
    lugar, inclusive onde o quadro é bloqueado, e o relatório lido em tela cheia é melhor que o
    mesmo relatório num quadro de um terço do tamanho.
    """
    st.markdown(
        f"O mesmo dado, no formato em que ele se lê todo dia. "
        f"[Abrir em tela cheia]({RELATORIO_PBI}) (público, sem login).\n\n"
        "O agente é para a pergunta que ninguém previu ao desenhar o relatório. "
        "Para o que o relatório já responde, ele é melhor: mais rápido, de graça e igual "
        "toda vez."
    )
    if st.button("Mostrar o relatório aqui", key="mostrar_pbi", icon=":material/monitoring:"):
        st.session_state["relatorio_visivel"] = True
    if st.session_state.get("relatorio_visivel"):
        iframe(RELATORIO_PBI, height=altura, scrolling=False)


# ---------------------------------------------------------------------------
# Aba 2: como funciona por dentro
# ---------------------------------------------------------------------------
def aba_por_dentro(
    *, identidade: str, banco: str, workgroup: str, modelo: str, esforco: str,
    prefixo: int | None,
    autorizado_por: str | None, gravado: bool = False,
) -> None:
    """O que estava na barra lateral até 08/12/2026: papel, banco, workgroup e prefixo cacheado.

    POR QUE SECUNDÁRIO EM VEZ DE APAGADO. O Ronald está certo que papel do IAM e tamanho de prefixo
    não são informação de quem veio perguntar quantas corridas saíram do JFK. Mas são exatamente a
    prova do que esta fase construiu: identidade separada só de leitura, workgroup com teto de
    bytes e prefixo cacheado estável. Num projeto de portfólio, apagar a prova custa mais que
    guardar: no fim da página, ninguém tropeça nela e quem quer auditar acha em um clique.

    O RESUMO DELE SUBIU para a linha de confiança do topo (`linha_de_confianca`), em quatro
    afirmações curtas. Aqui fica o detalhe de cada uma, que é o que sustenta as quatro.
    """
    # A frase do prefixo é uma MEDIÇÃO, e só existe quando o contexto foi montado agora. No modo
    # demonstração não há o que medir, e inventar o número seria o oposto do que a faixa promete.
    cacheado = (
        f" **Prefixo cacheado:** {prefixo} caracteres, idênticos em toda chamada, o que faz cada "
        "leitura custar um vigésimo da entrada."
        if prefixo is not None
        else ""
    )
    if gravado:
        # No modo demonstração as barreiras não estão agindo AGORA: elas agiram quando as
        # respostas foram gravadas. A diferença é pequena na frase e grande no que se afirma.
        st.caption(
            "Foram estas as barreiras que produziram as respostas gravadas. "
            "Nesta página elas não estão agindo, porque nada está sendo consultado."
        )
    st.markdown(
        f"""
Três barreiras, nenhuma delas um pedido no prompt:

1. **Identidade** `{identidade}`: só leitura, só o banco `{banco}`, sessão de uma hora. Nem com o
   SQL perfeito ela consegue escrever em lugar nenhum.
2. **Workgroup** `{workgroup}`: teto de 1 GiB varrido por consulta. É a única barreira que barra um
   `SELECT` válido e caro, e ela conta bytes de verdade, não intenção.
3. **Validador de SQL**: seis regras lidas na árvore da consulta, com `sqlglot`, antes de qualquer
   execução. Só `SELECT`, só estas tabelas, filtro de partição obrigatório em tabela de fato.

**Modelo:** `{modelo}`, esforço {esforco}.{cacheado}
"""
    )
    if autorizado_por:
        st.caption(f"Gasto desta sessão autorizado por: {autorizado_por}")


def secao_sobre_o_projeto(
    *, identidade: str, banco: str, workgroup: str, modelo: str, esforco: str,
    prefixo: int | None, autorizado_por: str | None, gravado: bool = False,
) -> None:
    """O conteúdo secundário, abaixo da resposta, em três abas (13/12/2026).

    POR QUE ABAS E NÃO TRÊS EXPANDERS NO TOPO. Três painéis fechados antes da ação são três
    convites a clicar antes de entender para que serve a página, e empurram as perguntas para fora
    da primeira tela. Depois da resposta, o mesmo conteúdo responde a quem já viu o agente
    funcionar e quer saber como. Sem emoji nos rótulos: o rótulo é o nome da coisa.
    """
    st.markdown('<div class="ag-secundario">Sobre o projeto</div>', unsafe_allow_html=True)
    o_que, dentro, relatorio = st.tabs(["O que ele responde", "Por dentro", "Power BI"])
    with o_que:
        aba_do_que_responde()
    with dentro:
        aba_por_dentro(
            identidade=identidade, banco=banco, workgroup=workgroup, modelo=modelo,
            esforco=esforco, prefixo=prefixo, autorizado_por=autorizado_por, gravado=gravado,
        )
    with relatorio:
        aba_do_relatorio()


# ---------------------------------------------------------------------------
# Rodapé
# ---------------------------------------------------------------------------
def _link_plataforma(plataforma: str, href: str, rotulo: str) -> str:
    return (
        f'<a class="ag-rodape__plataforma" href="{escape(href)}" target="_blank" '
        f'rel="noopener">{_GLIFOS[plataforma]}{escape(rotulo)}</a>'
    )


def rodape() -> None:
    """Assinatura do app: quem fez e onde encontrar. Mesmo rodapé do portfólio e do frotas."""
    partes = [
        f"<span><strong>{escape(AUTOR)}</strong></span>",
        f'<span><a href="https://{PORTFOLIO}" target="_blank" rel="noopener">'
        f"{escape(PORTFOLIO)}</a></span>",
        f'<span>{_link_plataforma("github", GITHUB, "GitHub")}</span>',
        f'<span>{_link_plataforma("linkedin", LINKEDIN, "LinkedIn")}</span>',
        f'<span><a href="{escape(REPOSITORIO)}" target="_blank" rel="noopener">'
        "código deste projeto</a></span>",
    ]
    st.markdown(
        f'<div class="ag-rodape">'
        f'<div class="ag-rodape__linha">{"".join(partes)}</div>'
        f'<div class="ag-rodape__sinal">{_SINAL_MARCA}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )


def aviso_de_independencia() -> None:
    """A única frase fixa da tela, e ela existe porque a tela promete o que o agente não faz.

    O desenho é de conversa, e conversa sugere que a próxima pergunta continua a anterior. Não
    continua: cada pergunta vai sozinha para o modelo. Sem esta linha, "e em agosto?" recebe uma
    resposta confiante sobre outra coisa.

    O CUSTO SAIU DAQUI em 09/12/2026. Ele estava escrito em três lugares ao mesmo tempo: o chip do
    gasto, esta linha e o texto de dentro do campo. Ficaram os dois que respondem perguntas
    diferentes: o chip diz quanto a SESSÃO já gastou, o campo diz quanto a PRÓXIMA pergunta gasta.
    Repetir o mesmo número em três lugares não é reforço: é ruído que faz o leitor parar de ler os
    três.
    """
    st.markdown(
        '<div class="ag-aviso-custo">'
        "Cada pergunta é independente: o agente não lê as anteriores."
        "</div>",
        unsafe_allow_html=True,
    )
