"""O resumo mensal automático (spec 9.3 "b"): o SQL calcula, o modelo redige, a checagem confere.

A REGRA INVIOLÁVEL DESTA PEÇA
O modelo NUNCA calcula número. Todo valor que aparece no texto é calculado em SQL, arredondado em
SQL e convertido em texto em SQL. O modelo recebe esses números prontos e só escreve a narrativa.

Ponte com o que você já conhece: é a diferença entre a medida DAX e o rótulo do visual. A medida
calcula; o rótulo só mostra. Aqui o SQL é a medida e o modelo é o rótulo. Um rótulo que faz conta
por conta própria é um rótulo que um dia mostra um número que não existe em lugar nenhum.

POR QUE O MÓDULO NÃO FALA COM NINGUÉM
Nada aqui importa boto3, pandas ou anthropic. O módulo monta texto (SQL, instrução, documento) e
confere texto. Quem lê o Athena e quem chama a API é a DAG. É a mesma escolha do ADR 0024 para o
agente, e é o que permite testar a peça inteira, inclusive a checagem de números, sem nuvem, sem
credencial e sem gastar.

AS TRÊS TRAVAS, E POR QUE CADA UMA EXISTE

  1. TODO NÚMERO SAI DO SQL JÁ EM TEXTO. Cada coluna numérica das duas consultas vem embrulhada em
     `cast(... as varchar)`. Não é capricho: o caminho do número até o texto passa por pandas, e
     pandas que recebe inteiro com nulo devolve `20491199.0`. Aí o texto do modelo diria "20.491.199"
     e a checagem compararia com "204911990", que não casa. Com o cast, o que o modelo lê e o que a
     checagem usa como verdade são o MESMO texto, produzido num lugar só.
  2. O ARREDONDAMENTO É O DA REGRA 6 DO AGENTE, de propósito. Percentual arredonda em 2 casas,
     dinheiro que vem de divisão arredonda em centavos, contagem não arredonda. Duas peças do mesmo
     projeto respondendo diferente à mesma pergunta foi o defeito de 06/12/2026 (buraco de
     especificação se preenche sozinho, diferente em cada lugar).
  3. A CHECAGEM É PRÉ-REQUISITO DA PUBLICAÇÃO, não um passo depois dela. `documento()` se recusa a
     existir com número reprovado dentro. Mesma régua do `athena.executar`, que recebe um `Veredito`
     e não uma string, e do `cliente_da_api()`, que se recusa a existir sem autorização: trava que é
     um passo, um dia é esquecida; trava que é pré-requisito, não.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from include.llm import config

# ---------------------------------------------------------------------------
# Os meses do recorte
# ---------------------------------------------------------------------------

FORMATO_MES = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")

# Quantas zonas entram no ranking, de cada lado (subiu e caiu).
ZONAS_NO_RANKING = 5

# Piso de corridas no mês anterior para uma zona entrar no ranking.
#
# POR QUE EXISTE: o ranking é por variação ABSOLUTA, então zona minúscula não domina a ordem. Mas a
# coluna de variação percentual vai no mesmo CSV, e uma zona que foi de 3 para 9 corridas é "+200%".
# O modelo não tem como saber que aquele percentual não significa nada, e a frase sairia ridícula
# com um número verdadeiro. Mil corridas no mês é o piso de "zona com movimento".
PISO_DE_CORRIDAS = 1000


class MesInvalido(ValueError):
    """O mês não está em AAAA-MM. Levanta antes de qualquer SQL."""


def validar_mes(mes: str) -> str:
    """AAAA-MM, ou levanta. É a única barreira entre um parâmetro e o texto do SQL.

    O SQL desta peça é fixo e revisado, mas os meses entram nele por interpolação de texto. Sem esta
    função, um parâmetro da DAG escrito errado (ou mal-intencionado) viraria SQL. Com ela, o único
    formato que atravessa é quatro dígitos, hífen, mês de 01 a 12.
    """
    mes = (mes or "").strip()
    if not FORMATO_MES.match(mes):
        raise MesInvalido(
            f"mês {mes!r} não está no formato AAAA-MM (por exemplo '2026-09'). "
            "É este o formato da coluna de partição source_month."
        )
    return mes


def mes_anterior(mes: str) -> str:
    """O mês anterior, sem biblioteca de data: aritmética de 12 meses é mais simples que fuso.

    Usar `datetime` aqui pediria um dia do mês, e dia é coisa que esta peça não tem. O cálculo é o
    mesmo que o Power Query faz com um mês de referência: subtrai 1, e se passou de janeiro, volta
    para dezembro do ano anterior.
    """
    ano, mm = validar_mes(mes).split("-")
    numero = int(mm) - 1
    return f"{int(ano) - 1}-12" if numero == 0 else f"{ano}-{numero:02d}"


def mesmo_mes_ano_passado(mes: str) -> str:
    ano, mm = validar_mes(mes).split("-")
    return f"{int(ano) - 1}-{mm}"


def meses_do_recorte(mes: str) -> tuple[str, str, str]:
    """(mês de referência, mês anterior, mesmo mês do ano passado). Nesta ordem, sempre."""
    return validar_mes(mes), mes_anterior(mes), mesmo_mes_ano_passado(mes)


# ---------------------------------------------------------------------------
# As duas consultas: o único lugar onde se calcula
# ---------------------------------------------------------------------------


def sql_totais(mes: str, ambiente: str = "prod") -> str:
    """Corridas, take rate e receita por milha nos três meses, com as duas variações já calculadas.

    FORMATO LONGO (uma linha por métrica), e não largo (uma coluna por métrica). O motivo é a
    unidade da variação: o take rate varia em PONTOS PERCENTUAIS (de 27,44% para 28,01% é +0,57 pp,
    nunca +0,57%), e contagem e dinheiro variam em percentual. No formato longo cada linha carrega a
    sua unidade na coluna `unidade_da_variacao`, e o modelo lê a unidade ao lado do número em vez de
    deduzir qual é qual. Confundir pp com % é o erro de narrativa mais comum que existe com take
    rate, e ele não parece erro.

    As fórmulas são as do `_gold.yml` (spec 2.5): take rate é razão das SOMAS, nunca média de take
    rates, e receita por milha usa numerador e denominador das MESMAS corridas (as de tarifa válida).
    """
    banco = config.BANCO[ambiente]
    ref, ant, passado = meses_do_recorte(mes)
    return f"""with mensal as (
    select
        source_month                        as mes,
        sum(qtd_corridas)                   as corridas,
        sum(tarifa_base_total)              as tarifa,
        sum(repasse_motorista_total)        as repasse,
        sum(milhas_tarifa_valida_total)     as milhas
    from {banco}.fct_demanda_zona_hora
    where source_month in ('{ref}', '{ant}', '{passado}')
    group by source_month
),
metricas as (
    select
        mes,
        cast(corridas as double)                            as corridas,
        (tarifa - repasse) / nullif(tarifa, 0) * 100        as take_rate_pct,
        tarifa / nullif(milhas, 0)                          as receita_por_milha_usd
    from mensal
),
longa as (
    select mes, 'corridas' as metrica, 'contagem' as unidade, corridas as valor from metricas
    union all
    select mes, 'take_rate_pct', 'percentual', take_rate_pct from metricas
    union all
    select mes, 'receita_por_milha_usd', 'dolar', receita_por_milha_usd from metricas
),
comparada as (
    select
        metrica,
        unidade,
        max(case when mes = '{ref}' then valor end)     as valor_mes,
        max(case when mes = '{ant}' then valor end)     as valor_anterior,
        max(case when mes = '{passado}' then valor end) as valor_ano_passado
    from longa
    group by metrica, unidade
)
select
    metrica,
    '{ref}' as mes,
    case unidade when 'contagem' then cast(cast(valor_mes as bigint) as varchar)
                 else cast(round(valor_mes, 2) as varchar) end          as valor_mes,
    '{ant}' as mes_anterior,
    case unidade when 'contagem' then cast(cast(valor_anterior as bigint) as varchar)
                 else cast(round(valor_anterior, 2) as varchar) end     as valor_mes_anterior,
    '{passado}' as mes_ano_passado,
    case unidade when 'contagem' then cast(cast(valor_ano_passado as bigint) as varchar)
                 else cast(round(valor_ano_passado, 2) as varchar) end  as valor_ano_passado,
    case unidade
        when 'percentual' then cast(round(valor_mes - valor_anterior, 2) as varchar)
        else cast(round((valor_mes - valor_anterior) / nullif(valor_anterior, 0) * 100, 2) as varchar)
    end                                                                 as variacao_mes_anterior,
    case unidade
        when 'percentual' then cast(round(valor_mes - valor_ano_passado, 2) as varchar)
        else cast(round((valor_mes - valor_ano_passado) / nullif(valor_ano_passado, 0) * 100, 2) as varchar)
    end                                                                 as variacao_ano_passado,
    case unidade when 'percentual' then 'pp' else '%' end               as unidade_da_variacao
from comparada
order by metrica"""


def sql_zonas(mes: str, ambiente: str = "prod", quantas: int = ZONAS_NO_RANKING) -> str:
    """As zonas que mais subiram e as que mais caíram em corridas, contra o mês anterior.

    Ranking por variação ABSOLUTA, não percentual: a pergunta de operação é "onde entrou e onde
    saiu volume", e volume é número de corridas. O percentual vai no CSV como contexto, com o piso
    de `PISO_DE_CORRIDAS` para não comparar zona de 3 corridas com zona de 300 mil.

    A zona 264 ("Unknown") fica fora pelo `is_zona_conhecida` da dim_zona: ela é um lugar que não
    existe no mapa, e uma narrativa que diz "a zona que mais cresceu foi Unknown" está certa no
    número e inútil para quem lê.
    """
    banco = config.BANCO[ambiente]
    ref, ant, _ = meses_do_recorte(mes)
    quantas = int(quantas)
    return f"""with por_zona as (
    select
        zona_origem_id,
        source_month        as mes,
        sum(qtd_corridas)   as corridas
    from {banco}.fct_demanda_zona_hora
    where source_month in ('{ref}', '{ant}')
    group by zona_origem_id, source_month
),
comparada as (
    select
        zona_origem_id,
        -- COALESCE PARA ZERO, e isto conserta a queda mais grave de todas.
        -- Zona sem nenhuma corrida no mês não tem linha na Gold, então `max(case ...)` devolve
        -- NULO, não zero. Sem o coalesce, a zona que ia de 5.000 corridas para ZERO desaparecia
        -- do ranking: a maior queda possível era justamente a invisível. Com ele, a variação é
        -- -5.000 e ela aparece no topo das quedas, que é onde ela tem de estar.
        coalesce(max(case when mes = '{ref}' then corridas end), 0) as corridas_mes,
        coalesce(max(case when mes = '{ant}' then corridas end), 0) as corridas_anterior
    from por_zona
    group by zona_origem_id
),
com_nome as (
    select
        z.zona                                      as zona,
        z.borough                                   as borough,
        c.corridas_mes                              as corridas_mes,
        c.corridas_anterior                         as corridas_anterior,
        c.corridas_mes - c.corridas_anterior        as variacao
    from comparada c
    join {banco}.dim_zona z on z.zona_id = c.zona_origem_id
    -- O piso olha o MAIOR dos dois meses, não só o anterior: assim a zona que nasceu (0 -> 5.000)
    -- e a que morreu (5.000 -> 0) entram as duas, e a zona que sempre foi minúscula fica fora.
    where greatest(c.corridas_mes, c.corridas_anterior) >= {PISO_DE_CORRIDAS}
      and z.is_zona_conhecida
),
ranqueada as (
    select
        zona, borough, corridas_mes, corridas_anterior, variacao,
        row_number() over (order by variacao desc) as posicao_subiu,
        row_number() over (order by variacao asc)  as posicao_caiu
    from com_nome
)
select
    case when posicao_subiu <= {quantas} then 'subiu' else 'caiu' end   as direcao,
    zona,
    borough,
    cast(corridas_mes as varchar)                                       as corridas_mes,
    cast(corridas_anterior as varchar)                                  as corridas_mes_anterior,
    cast(variacao as varchar)                                           as variacao_corridas,
    -- `nullif`: a zona que nasceu tem zero no denominador, e aí o percentual não existe. A
    -- célula vem vazia e a regra 7 da instrução manda declarar a ausência em vez de inventar.
    cast(round(variacao * 100.0 / nullif(corridas_anterior, 0), 2) as varchar) as variacao_pct
from ranqueada
where posicao_subiu <= {quantas} or posicao_caiu <= {quantas}
order by variacao desc"""


# ---------------------------------------------------------------------------
# O pedido ao modelo: a única tarefa dele é escrever
# ---------------------------------------------------------------------------
#
# POR QUE ESTA INSTRUÇÃO NÃO É A DO AGENTE, E NÃO LEVA O DICIONÁRIO DE DADOS
# O agente escreve SQL, então ele precisa do schema e das fórmulas. Aqui o SQL já rodou: o modelo
# recebe números prontos e nada mais. Mandar o dicionário de 5,7 mil tokens junto pagaria pelo que
# ninguém vai usar e, pior, abriria a porta para ele "conferir" a fórmula e recalcular.
#
# POR QUE NÃO TEM BLOCO DE CACHE
# O cache de prompt vale 5 minutos e casa por prefixo exato. Esta DAG roda UMA vez por mês, numa
# chamada (duas no caso da correção). Marcar o bloco como cacheável pagaria 1,25x de escrita para
# um cache que ninguém leria. O agente cacheia porque as perguntas se repetem numa sessão; aqui não
# se repete nada. Mesma decisão, dado diferente.

MAX_PALAVRAS = 130

# Piso de caracteres da narrativa, cobrado no `documento()`. Não é régua de qualidade: é a tapa de um
# buraco que a conferência de números deixa aberta por construção, e que está explicada lá embaixo.
MINIMO_DE_CARACTERES = 120


def instrucao() -> str:
    """O que o modelo pode e não pode fazer. As regras 1 e 2 são as da TAREFA 2 do agente."""
    return f"""Você escreve o resumo mensal de operação de um marketplace de corridas em Nova York, \
para quem vai ler em trinta segundos. Você recebe DOIS CSV com números já calculados em SQL, e eles \
são a sua única fonte de número.

1. NÃO CALCULE NADA. Não some, não subtraia, não divida, não arredonde e não converta unidade. Se
   uma frase que você quer escrever exige uma conta que o CSV não traz pronta, escreva outra frase.
2. FORMATAR É PERMITIDO; MUDAR DÍGITO NÃO É. Se os dígitos da sua frase são os mesmos do CSV, na
   mesma ordem, é formato e pode. Se algum dígito muda, aparece ou desaparece, é cálculo e não pode.
   - PODE: `20491199` escrito `20.491.199`; `27.44` escrito `27,44%`; `-3.52` escrito `queda de 3,52%`.
   - NÃO PODE: `20491199` escrito `20,5 milhões` nem `20 milhões`; `27.44` escrito `27%`.
3. NENHUM NÚMERO QUE NÃO ESTEJA NOS CSV, em algarismo. Quantidade sua vai em palavras: "as cinco
   zonas que mais subiram", nunca "as 5 zonas". Todo número do seu texto é conferido contra os CSV
   depois, um por um, e o resumo é RECUSADO se sobrar algum que não esteja lá.
4. A UNIDADE DA VARIAÇÃO ESTÁ NA COLUNA `unidade_da_variacao`. `pp` é ponto percentual e `%` é
   percentual: são coisas diferentes e não se trocam. Take rate que vai de 27,44% para 28,01% subiu
   0,57 **pp**, e escrever "subiu 0,57%" ali é erro de leitura, não de estilo.
5. O SINAL IMPORTA. Número negativo é queda, positivo é alta. Diga a direção com a palavra ("caiu",
   "subiu") e o número sem o sinal, ou o número com o sinal e sem a palavra: nunca os dois trocados.
6. NÃO EXPLIQUE A CAUSA. Você não recebeu nada sobre clima, preço, evento, feriado ou concorrência.
   Dizer por que algo subiu seria invenção com cara de análise, e é o pior defeito possível num
   resumo de operação, porque não parece defeito. Descreva o movimento, não o motivo.
7. CÉLULA VAZIA É DADO QUE NÃO EXISTE para aquele recorte. Diga isso com estas palavras ("não há
   dado de setembro de 2025 para comparar") e nunca trate vazio como zero. O mesmo vale para um CSV
   que venha só com o cabeçalho, sem nenhuma linha: nesse caso diga que não há movimento por zona a
   relatar, e não escreva o parágrafo das zonas.
8. FORMATO: dois parágrafos curtos, no máximo {MAX_PALAVRAS} palavras no total, português do Brasil,
   texto puro, sem markdown, sem título e sem lista. O primeiro parágrafo é o mês inteiro (corridas,
   take rate, receita por milha); o segundo é o movimento por zona."""


def sistema() -> list[dict]:
    """O bloco `system`. Sem `cache_control`, de propósito (o motivo está acima)."""
    return [{"type": "text", "text": instrucao()}]


def pedir_narrativa(mes: str, csv_totais: str, csv_zonas: str) -> list[dict]:
    """A mensagem com os números. É tudo que o modelo vê do dado: dois CSV e o mês."""
    return [
        {
            "role": "user",
            "content": (
                f"Escreva o resumo de {mes}.\n\n"
                f"CSV 1 — totais do mês, contra o mês anterior e contra o mesmo mês do ano "
                f"passado:\n{csv_totais}\n\n"
                f"CSV 2 — zonas de origem que mais subiram e que mais caíram em corridas, contra o "
                f"mês anterior:\n{csv_zonas}"
            ),
        }
    ]


def pedir_correcao(
    mes: str, csv_totais: str, csv_zonas: str, texto_reprovado: str, reprovados: tuple[str, ...]
) -> list[dict]:
    """A única segunda chance, quando a checagem reprova. Mesma decisão D2 do agente.

    Uma tentativa só, e o teto é de custo: sem ele, um resumo ruim viraria cinco chamadas pagas. O
    recado diz EXATAMENTE quais números não existem na entrada, porque "refaça" sem dizer o que
    estava errado costuma devolver o mesmo texto com outras palavras.
    """
    lista = ", ".join(reprovados)
    return pedir_narrativa(mes, csv_totais, csv_zonas) + [
        {"role": "assistant", "content": texto_reprovado},
        {
            "role": "user",
            "content": (
                f"RECUSADO pela conferência automática. Estes números do seu texto NÃO existem nos "
                f"CSV: {lista}.\n"
                f"Cada um deles é conta sua ou número inventado, e as duas coisas são proibidas. "
                f"Reescreva o resumo inteiro usando apenas números que estejam nos CSV, copiados "
                f"como estão. Se a frase exigia uma conta, troque a frase."
            ),
        },
    ]


# ---------------------------------------------------------------------------
# A conferência: todo número do texto existe na entrada?
# ---------------------------------------------------------------------------
#
# Esta é a "avaliação" que a spec 9.3 "b" pede. Ela não julga se o texto é bom: ela responde uma
# pergunta só, e responde sozinha, sem modelo e sem pessoa: TODO NÚMERO DO TEXTO ESTÁ NA ENTRADA?
#
# A comparação é por DÍGITO, não por caractere, pelo mesmo motivo do `avaliar.py`: formato pode
# mudar (`20491199` → `20.491.199`), dígito não. O sinal de menos é descartado dos dois lados.

_NUMERO_NO_TEXTO = re.compile(r"\d[\d.,]*\d|\d")
_SO_DIGITOS = re.compile(r"\D")
_GRUPO_DE_DIGITOS = re.compile(r"\d+")

# Célula que é DATA, e só ela, também libera os pedaços. O padrão é estreito de propósito: ver a
# explicação em `numeros_permitidos`, que é onde isto quase virou um buraco.
_CELULA_DE_DATA = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?$")


def _digitos(valor: str) -> str:
    return _SO_DIGITOS.sub("", valor)


def numeros_do_texto(texto: str) -> list[str]:
    """Os números que o texto cita, só dígitos, na ordem, sem repetir.

    O padrão exige que o número COMECE e TERMINE em dígito, então o ponto final da frase não entra
    ("em 2026." devolve "2026") e dois números separados por vírgula não viram um só.
    """
    vistos: list[str] = []
    for achado in _NUMERO_NO_TEXTO.findall(texto):
        digitos = _digitos(achado)
        if digitos and digitos not in vistos:
            vistos.append(digitos)
    return vistos


def numeros_permitidos(*csvs: str) -> set[str]:
    """Tudo que o modelo tem permissão de citar: cada célula dos CSV, em dígitos.

    De uma célula de DATA (`2026-09`) saem três coisas: `202609`, `2026` e `09`. Os pedaços entram
    porque a narrativa escreve o mês em palavras, "setembro de 2026", e o `2026` sozinho tem de ser
    permitido. Sem isso a checagem reprovaria a frase mais natural do resumo.

    DE QUALQUER OUTRA CÉLULA SAI SÓ O NÚMERO INTEIRO, e o motivo é um buraco que o teste achou em
    08/12/2026. A primeira versão liberava os pedaços de TODA célula, e aí `27.44` liberava o `27`:
    o modelo podia escrever "o take rate ficou em 27%", que é arredondamento feito por ele, e a
    conferência aprovava. Exatamente o cálculo que esta peça existe para impedir, liberado pela
    regra que servia para escrever "setembro de 2026". Por isso o padrão de data é estreito: quatro
    dígitos, hífen, dois dígitos. Decimal e número negativo não passam por ele.
    """
    permitidos: set[str] = set()
    for texto in csvs:
        for linha in csv.reader(io.StringIO(texto)):
            for celula in linha:
                celula = (celula or "").strip()
                inteiro = _digitos(celula)
                if inteiro:
                    permitidos.add(inteiro)
                if _CELULA_DE_DATA.match(celula):
                    permitidos.update(_GRUPO_DE_DIGITOS.findall(celula))
    return permitidos


@dataclass(frozen=True)
class Conferencia:
    """O resultado da checagem. SEM `__bool__`, de propósito.

    O `Resposta.__bool__` do agente devolve `situacao == "ok"`, e em 06/12/2026 isso fez
    `if n.resposta` significar "a resposta TEM número" em vez de "a resposta existe": toda recusa
    foi gravada no rastro como se não existisse. Objeto que responde "deu certo?" quando perguntam
    "você existe?" não falha, só mente. Aqui quem quer saber o resultado escreve `conferencia.ok`.
    """

    citados: tuple[str, ...]
    reprovados: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.reprovados


def conferir(texto: str, *csvs: str) -> Conferencia:
    """Todo número do texto existe nos CSV? Devolve os citados e os que não existem."""
    permitidos = numeros_permitidos(*csvs)
    citados = tuple(numeros_do_texto(texto))
    return Conferencia(
        citados=citados,
        reprovados=tuple(n for n in citados if n not in permitidos),
    )


# ---------------------------------------------------------------------------
# O documento publicado
# ---------------------------------------------------------------------------


def nome_do_arquivo(mes: str) -> str:
    """`resumo-2026-09.md`. Um arquivo por mês, sobrescrito a cada rodada do mesmo mês.

    Sobrescrever é o comportamento certo aqui, e é o requisito de idempotência da Seção 7 da spec:
    rodar duas vezes o mesmo mês tem de dar o mesmo resultado. Nome com data de geração criaria dois
    resumos do mesmo mês, e aí alguém leria o antigo.
    """
    return f"resumo-{validar_mes(mes)}.md"


def documento(
    *,
    mes: str,
    narrativa: str,
    conferencia: Conferencia,
    csv_totais: str,
    csv_zonas: str,
    sql_dos_totais: str,
    sql_das_zonas: str,
    gerado_em: str,
    execucao: str = "",
    chamadas: int = 1,
    dolares: float | None = None,
) -> str:
    """O Markdown que vai para o S3. SE RECUSA A EXISTIR com número reprovado dentro.

    Esta é a trava 3 do módulo. A checagem não é um passo depois da publicação: ela é
    PRÉ-REQUISITO da publicação, do mesmo jeito que `athena.executar` exige um `Veredito` e
    `cliente_da_api()` exige autorização. Se um dia alguém reordenar a DAG, o documento não sai: não
    há como publicar texto reprovado sem apagar esta linha, e apagar uma linha aparece no diff.
    """
    if not conferencia.ok:
        raise ValueError(
            "resumo REPROVADO na conferência de números e por isso não tem documento: "
            f"{', '.join(conferencia.reprovados)} não existem na entrada. "
            "Todo número do texto tem de vir dos CSV calculados em SQL (spec 9.3 b)."
        )

    # NARRATIVA VAZIA PASSA NA CONFERÊNCIA DE NÚMEROS, porque texto sem número não tem número
    # errado. É o buraco óbvio de uma checagem que só olha dígitos: a resposta vazia é a mais
    # "aprovada" de todas. Se o modelo devolver só blocos de raciocínio, ou uma frase de três
    # palavras, o documento sai com cabeçalho, CSV, conferência e nada no meio.
    if len(narrativa.strip()) < MINIMO_DE_CARACTERES:
        raise ValueError(
            f"a narrativa tem {len(narrativa.strip())} caracteres, e o mínimo é "
            f"{MINIMO_DE_CARACTERES}. Resumo de dois parágrafos não cabe nisso: o que veio é "
            "resposta cortada, bloco de raciocínio sem texto, ou recusa. Nada é publicado."
        )

    custo = f"${dolares:.5f}" if dolares is not None else "não medido"
    rodada = f" · execução `{execucao}`" if execucao else ""
    return f"""# Resumo mensal: {mes}

> Gerado pela DAG `llm_monthly_summary` em {gerado_em}{rodada}.
> **Os números não foram escritos por um modelo de linguagem.** Eles são calculados em SQL sobre a
> camada Gold, arredondados em SQL e convertidos em texto em SQL. O modelo recebeu os dois CSV
> abaixo e escreveu apenas a narrativa, sem permissão de calcular. Os
> {len(conferencia.citados)} números citados no texto foram conferidos um por um contra a entrada.

{narrativa.strip()}

## Os números que entraram (calculados em SQL)

São exatamente os dois CSV que o modelo recebeu, byte por byte. Quem quiser auditar a narrativa
compara as frases com estas tabelas, e as tabelas com as consultas do fim do documento.

### Totais do mês, contra o mês anterior e contra o mesmo mês do ano passado

```csv
{csv_totais.strip()}
```

A coluna `unidade_da_variacao` diz como ler a variação: `%` é percentual e `pp` é ponto percentual.
Take rate varia em pontos percentuais, porque ele já É um percentual.

### Zonas de origem que mais subiram e que mais caíram

```csv
{csv_zonas.strip()}
```

## Conferência automática dos números

| o que foi conferido | resultado |
|---|---|
| números citados na narrativa | {len(conferencia.citados)} |
| números que não existem na entrada | {len(conferencia.reprovados)} |
| chamadas ao modelo | {chamadas} |
| custo do modelo nesta rodada | {custo} |

A checagem compara por **dígito**, não por caractere: `20491199` escrito `20.491.199` passa, porque
formato pode mudar e dígito não. `20,5 milhões` não passa, porque os dígitos mudaram.

**O que esta checagem NÃO cobre, e por isso está escrito aqui:** ela não confere a DIREÇÃO (um
texto que diga "subiu" sobre uma queda cita um número que existe), não julga se a narrativa é boa, e
não impede uma frase de causa inventada. O que impede essas três coisas são as regras 5, 6 e 8 da
instrução, que são instrução e não garantia. A garantia é só sobre o número.

## As consultas que produziram os números

### Totais

```sql
{sql_dos_totais.strip()}
```

### Zonas

```sql
{sql_das_zonas.strip()}
```
"""


def caminho_s3(mes: str) -> str:
    """`s3://.../llm/resumos/resumo-2026-09.md`. O destino decidido na spec 9.3 "b"."""
    return f"s3://{config.BUCKET_RESUMOS}/{config.PREFIXO_RESUMOS}/{nome_do_arquivo(mes)}"


def cliente_da_api(origem: str):
    """O cliente da Anthropic. Exige dizer QUEM autorizou o gasto, e se recusa a existir sem isso.

    POR QUE ESTA FUNÇÃO EXISTE AQUI, se o `scripts/fase-6/_comum.py` já tem uma
    O `scripts/` não entra no contêiner do Astro (o `astro dev pytest` e a imagem copiam só
    `airflow/`), então a DAG não tem como importar aquela. O que se repete aqui é o PRINCÍPIO, não o
    código: não existe cliente da API sem autorização registrada. Ele nasceu do incidente de
    30/11/2026, em que uma refatoração engoliu o bloco da confirmação e o script gastou $0,04830 sem
    perguntar.

    No terminal a origem é o "SIM" digitado; no app, o clique num botão que mostra o custo antes;
    aqui é a execução da DAG (`dag_run_id`), que é o registro de quem disparou e quando. Numa DAG
    agendada não há ninguém no teclado para perguntar, então a autorização é o agendamento em si, e
    o que importa é ficar ESCRITO qual rodada gastou.
    """
    if not (origem or "").strip():
        raise RuntimeError(
            "cliente_da_api() foi chamado sem dizer a origem da autorização. Autorização anônima é "
            "o mesmo que nenhuma: depois de um gasto inesperado, ninguém sabe por onde ele entrou."
        )

    import anthropic

    return anthropic.Anthropic()  # lê a chave do ambiente; nada de chave no código
