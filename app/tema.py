"""Os tokens visuais e a folha de estilo do app (design system Bancada, camada de dados).

DE ONDE ISTO VEM, E POR QUE NÃO FOI INVENTADO AQUI
O Ronald tem um design system próprio, `ronaldmartinsx/bancada-design-system`, e um espelho dele
já aplicado em Streamlit no `dashboard-financeiro-frotas` (`frotas/ui/theme.py` e
`frotas/ui/componentes.py`). Este arquivo é um porte enxuto daquele, com os mesmos valores e os
mesmos nomes de classe, só com o prefixo trocado de `fv-` para `ag-`. O que não é usado aqui
(cartão de KPI, tabela com barra, matriz de status) não foi trazido.

A TESE DO SISTEMA, que é o que decide o tema deste app
"A bancada é escura, os artefatos são claros." O site de portfólio é a mesa de trabalho, escura;
tudo que o trabalho produz, relatório do Power BI, planilha, painel, app de dados, tem fundo claro,
para a captura de tela ler como coisa produzida em vez de se dissolver no fundo da página. Este app
é artefato. Então ele é claro, e isso não é exceção à tese: é ela sendo cumprida.

AS DUAS PORTAS DE APARÊNCIA DO STREAMLIT, E POR QUE AS DUAS SÃO NECESSÁRIAS
  - `.streamlit/config.toml` pinta o que o Streamlit já desenha: fundo, tinta, raio, borda, e as
    cores de `st.success`, `st.info`, `st.warning` e `st.error`. É o tema JSON do Power BI;
  - esta folha faz o que o `config.toml` não alcança: carregar as três famílias de fonte (ele
    aceita o NOME da fonte e não aceita URL), o rótulo em versalete, o chip, o rodapé e os ajustes
    do balão de conversa. É a caixa de texto com HTML do relatório.

A REGRA DE MANUTENÇÃO: nenhum hex nasce no `config.toml`. Todo valor existe primeiro aqui, e o
`test_app_tema.py` reprova se os dois divergirem. Duas cópias da mesma verdade divergem, e esta
fase já gastou um dia inteiro com isso.
"""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

@dataclass(frozen=True)
class Tokens:
    """A camada de dados do Bancada, só o que este app usa.

    `frozen=True` pelo mesmo motivo do `Veredito` e do `Resultado`: token é decisão registrada, não
    rascunho para alguém ajustar na página.
    """

    # Superfícies. O canvas é mais ESCURO que a superfície, de propósito: o cartão é o --papel, a
    # coisa iluminada. Inverter isso apaga a tese (erro listado no GUIA do Bancada, seção 7).
    canvas: str = "#E6EBEF"        # --claro-canvas
    superficie: str = "#F4F6F8"    # --claro-superficie, o --papel
    elevada: str = "#FBFCFD"       # --claro-elevada: hover, popover
    afundada: str = "#DDE3E8"      # --claro-afundada: trilha de barra

    # Tinta, com o contraste medido no sistema.
    tinta: str = "#101A24"         # --claro-titulo, ~16,2:1
    tinta_2: str = "#2B3A47"       # --claro-corpo, ~9,8:1
    tinta_3: str = "#5B6B78"       # --claro-secundario, ~4,7:1

    # Fios. O de controle é mais forte porque responde ao WCAG 1.4.11 (~3,1:1).
    fio: str = "#DDE4EA"           # --claro-grade
    fio_controle: str = "#7C8B98"  # --claro-fio-controle

    # Ação e marca. Prússia saturado, o --dado-1. Única cor do app.
    marca: str = "#1C4468"

    # Sinais recalibrados para fundo claro (os do tema escuro não sobrevivem aqui: o verde cai de
    # ~9,9:1 para ~1,7:1 sobre papel).
    positivo: str = "#1D6F5C"
    negativo: str = "#A8321C"
    atencao: str = "#8A5A00"

    # O VÉU de cada sinal: a cor a 10% sobre o papel, para fundo de aviso. Sinal como véu, nunca
    # como bloco cheio. É o que o `st.success`, o `st.info`, o `st.warning` e o `st.error` usam,
    # pelo `config.toml`.
    #
    # Eles existem aqui, e não só lá, por causa da regra de manutenção deste par de arquivos:
    # nenhum hex nasce no `config.toml`. Quando o `test_app_tema.py` foi escrito, estes quatro
    # eram os únicos que violavam a regra que o próprio comentário do `config.toml` anuncia.
    positivo_veu: str = "#DEE8E8"
    negativo_veu: str = "#ECE2E2"
    atencao_veu: str = "#E9E6DF"
    marca_veu: str = "#DEE4EA"


CLARO = Tokens()

# Escala de 4 px do sistema.
ESPACO = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 40}

# Escala tipográfica, em px. `nota` é o corpo de rótulo, chip e rodapé.
TIPOGRAFIA = {"nota": 12, "corpo": 14, "titulo": 28, "kicker": 12}

RAIO_BLOCO = 3    # px, raio de bloco
RAIO_CONTROLE = 2  # px, raio de controle

FONTE = "'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif"
FONTE_DISPLAY = "'Archivo', 'Arial Narrow', system-ui, sans-serif"
FONTE_MONO = "'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, monospace"


def estilos() -> None:
    """Injeta a folha de estilo. Chamada UMA vez por reexecução, no topo do app.

    ESTA FUNÇÃO JÁ TEVE UM GUARD EM `st.session_state`, E ELE ERA UM DEFEITO (achado em
    09/12/2026, na primeira resposta do chat). O raciocínio errado era "não injetar duas vezes".
    Mas o Streamlit não acrescenta à página anterior: a cada reexecução ele RECONSTRÓI a página
    inteira, do zero, com o que o script emitir desta vez. O `st.session_state`, ao contrário,
    sobrevive à reexecução. Então o guard acertava na primeira execução e, da segunda em diante,
    dizia "já apliquei" e não emitia nada: a página voltava SEM FOLHA DE ESTILO.

    O sintoma foi o rodapé virando uma linha de links colados, logo depois da primeira resposta.
    O rodapé não tinha nada de errado: ele era o pedaço que mais depende de CSS, então foi onde o
    sumiço apareceu primeiro. Os chips e o versalete tinham sumido junto.

    A lição é a mesma da fase inteira, de novo: estado que sobrevive a um ciclo tomando decisão
    sobre o que precisa ser refeito a cada ciclo. Nada falha, só para de aparecer.
    """
    t, esp, tp = CLARO, ESPACO, TIPOGRAFIA
    st.markdown(
        f"""
<style>
/* O @IMPORT TEM DE SER A PRIMEIRA REGRA DA FOLHA. Depois de qualquer seletor o navegador o
   descarta, e aí as três fontes simplesmente não carregam: nenhum erro, nenhum aviso, só a
   tipografia do sistema operacional no lugar da do design system. */
@import url("https://fonts.googleapis.com/css2?family=Archivo:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap");

:root {{
  --ag-canvas: {t.canvas};
  --ag-superficie: {t.superficie};
  --ag-elevada: {t.elevada};
  --ag-afundada: {t.afundada};
  --ag-tinta: {t.tinta};
  --ag-tinta-2: {t.tinta_2};
  --ag-tinta-3: {t.tinta_3};
  --ag-fio: {t.fio};
  --ag-fio-controle: {t.fio_controle};
  --ag-marca: {t.marca};
  --ag-raio: {RAIO_BLOCO}px;
  --ag-raio-controle: {RAIO_CONTROLE}px;
  --ag-mono: {FONTE_MONO};
  --ag-display: {FONTE_DISPLAY};
}}

/* Todo número é tabular: é `tabular-nums` que alinha coluna, não a monoespaçada. */
body, .stMarkdown, [data-testid="stMetricValue"] {{
  font-variant-numeric: tabular-nums; font-feature-settings: "tnum";
}}

/* O título é display (Archivo), como no portfólio. */
h1 {{
  font-family: var(--ag-display) !important;
  font-weight: 600 !important; letter-spacing: -0.01em;
  color: var(--ag-tinta) !important;
}}

/* Rótulo em versalete, só em mono. No sistema isto é o "kicker": diz onde o leitor está. */
.ag-kicker {{
  font-family: var(--ag-mono);
  font-size: {tp['kicker']}px; font-weight: 500;
  letter-spacing: .14em; text-transform: uppercase;
  color: var(--ag-tinta-3);
}}

/* O emoji do kicker, com corpo próprio. Dentro do `.ag-kicker` ele herdaria 12px e o
   letter-spacing do versalete, e sai minúsculo e descolado. */
.ag-kicker__emoji {{
  font-size: 20px; line-height: 1;
  margin-right: {esp['sm']}px; vertical-align: -3px;
}}

/* O ESTADO VAZIO, que no sistema é conteúdo e não ausência dele: ele diz o que fazer agora.
   Fio e superfície, sem sombra e sem cor, como todo bloco. */
.ag-convite {{
  border: 1px solid var(--ag-fio);
  border-radius: var(--ag-raio);
  background: var(--ag-superficie);
  padding: {esp['lg']}px {esp['lg']}px {esp['md']}px;
  margin: {esp['lg']}px 0 {esp['sm']}px;
}}
.ag-convite__titulo {{
  margin: 0; font-family: var(--ag-mono);
  font-size: {tp['nota']}px; font-weight: 500;
  letter-spacing: .14em; text-transform: uppercase;
  color: var(--ag-tinta-3);
}}
.ag-convite__corpo {{
  margin: {esp['xs']}px 0 0; color: var(--ag-tinta-2);
  font-size: {tp['corpo']}px; line-height: 1.5;
}}

/* Chip de contexto: mono, acromático. No Bancada, cor pertence ao dado, nunca ao cromo. */
.ag-chips {{ display: flex; flex-wrap: wrap; gap: {esp['xs']}px; margin: {esp['sm']}px 0 {esp['xl']}px; }}
.ag-chip {{
  display: inline-flex; align-items: center; gap: {esp['xs']}px;
  font-family: var(--ag-mono); font-size: {tp['nota']}px; line-height: 1.4;
  background: var(--ag-afundada); color: var(--ag-tinta-2);
  border: 1px solid var(--ag-fio); border-radius: var(--ag-raio-controle);
  padding: 2px {esp['sm']}px; white-space: nowrap;
}}
.ag-chip--forte {{ color: var(--ag-tinta); border-color: var(--ag-fio-controle); }}

/* A CONVERSA, no desenho do claude.ai: a pergunta vai numa caixa, a resposta vai solta na página.
   Resposta dentro de balão compete com a pergunta pela atenção; solta, ela lê como texto do
   documento, que é o que ela é.

   ATENÇÃO, e está escrito porque é o ponto frágil desta folha: os dois seletores abaixo usam
   `data-testid`, que é interno do Streamlit e pode mudar de versão. Se mudar, a conversa volta ao
   balão padrão e NADA deixa de funcionar. É por isso que nenhuma garantia do app depende daqui. */
[data-testid="stChatMessage"] {{ background: transparent; padding-left: 0; padding-right: 0; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background: var(--ag-canvas);
  border: 1px solid var(--ag-fio);
  border-radius: var(--ag-raio);
  padding: {esp['md']}px {esp['lg']}px;
}}

/* Legenda sob o campo de chat: é onde o custo da próxima pergunta aparece ANTES do envio. */
.ag-aviso-custo {{
  font-family: var(--ag-mono); font-size: {tp['nota']}px;
  color: var(--ag-tinta-3); line-height: 1.5;
  margin-top: -{esp['sm']}px;
}}
.ag-aviso-custo b {{ color: var(--ag-tinta-2); font-weight: 500; }}

/* Rodapé de assinatura. Separado do conteúdo por FIO, nunca por inversão de fundo: é a regra do
   Footer do Bancada. Acromático, porque a cor pertence ao dado. */
.ag-rodape {{
  border-top: 1px solid var(--ag-fio);
  margin-top: {esp['xxl']}px; padding-top: {esp['lg']}px; padding-bottom: {esp['lg']}px;
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: {esp['lg']}px; flex-wrap: wrap;
  font-family: var(--ag-mono); font-size: {tp['nota']}px; line-height: 1.5;
  color: var(--ag-tinta-3);
}}
.ag-rodape__linha {{
  display: flex; flex-wrap: wrap; align-items: center;
  gap: {esp['xs']}px {esp['lg']}px; min-width: 0;
}}
.ag-rodape strong {{ color: var(--ag-tinta-2); font-weight: 500; }}
/* Link sem cromático: sobe para a tinta do título e sublinha no fio. */
.ag-rodape a {{
  color: var(--ag-tinta); text-decoration: none;
  border-bottom: 1px solid var(--ag-fio-controle);
}}
.ag-rodape a:hover {{ border-bottom-color: var(--ag-marca); }}
/* Glifo de plataforma: acompanha o nome, herda a tinta, não entra em círculo preenchido. São as
   três regras que o Bancada põe sobre marca de terceiro. */
.ag-rodape__plataforma {{ display: inline-flex; align-items: center; gap: {esp['xs']}px; }}
.ag-rodape__sinal {{ flex: none; color: var(--ag-tinta-2); margin-top: 2px; }}
</style>
""",
        unsafe_allow_html=True,
    )
