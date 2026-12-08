"""Testes do resumo mensal (Fase 6, spec 9.3 "b", 08/12/2026).

POR QUE ESTE ARQUIVO EXISTE
A regra inviolável do resumo é "o modelo nunca calcula número", e essa regra não se prova lendo o
código: ela se prova em dois lugares, e os dois estão aqui.

  1. A CONSULTA é o único lugar onde se calcula, e ela devolve número JÁ EM TEXTO. Se um `cast as
     varchar` cair fora, o número passa por pandas e volta diferente (`20491199.0`), e aí o texto
     do modelo deixa de casar com a conferência. Nada quebra: só para de conferir.
  2. A CONFERÊNCIA tem de aceitar formato e recusar cálculo, e a fronteira é exatamente a mesma da
     TAREFA 2 do agente: dígito igual, na mesma ordem, é formato; dígito diferente é conta.

Nada aqui toca a AWS nem a API. O módulo `include/llm/resumo.py` não importa boto3, pandas nem
anthropic de propósito (ADR 0024), e é isso que permite testar a peça inteira de graça.
"""

from __future__ import annotations

import pytest

from include.llm import resumo


# ---------------------------------------------------------------------------
# Os meses: a única entrada que vem de fora
# ---------------------------------------------------------------------------


def test_mes_anterior_atravessa_a_virada_do_ano():
    assert resumo.mes_anterior("2026-09") == "2026-08"
    assert resumo.mes_anterior("2026-01") == "2025-12"
    assert resumo.mesmo_mes_ano_passado("2026-01") == "2025-01"
    assert resumo.meses_do_recorte("2025-03") == ("2025-03", "2025-02", "2024-03")


@pytest.mark.parametrize(
    "ruim",
    ["", "2026-13", "2026-00", "202609", "2026-9", "setembro", "2026-09-01",
     "2026-09' or '1'='1"],
)
def test_mes_fora_do_formato_levanta_antes_de_virar_sql(ruim):
    """A validação é a única barreira entre um parâmetro da DAG e o texto do SQL.

    O último caso da lista não é paranoia barata: o mês entra no SQL por interpolação de texto,
    porque o SQL é fixo e revisado. Com a validação, o que atravessa é quatro dígitos, hífen e mês
    de 01 a 12. Sem ela, atravessaria qualquer coisa.
    """
    with pytest.raises(resumo.MesInvalido):
        resumo.validar_mes(ruim)


# ---------------------------------------------------------------------------
# As consultas: o único lugar onde se calcula
# ---------------------------------------------------------------------------


def test_sql_dos_totais_filtra_a_particao_dos_tres_meses():
    sql = resumo.sql_totais("2026-09")
    assert "where source_month in ('2026-09', '2026-08', '2025-09')" in sql
    assert "gold.fct_demanda_zona_hora" in sql


def test_sql_usa_o_banco_do_ambiente():
    """Mesma convenção do dbt e do include/ml: dev lê `dev_gold`, prod lê `gold`."""
    assert "dev_gold.fct_demanda_zona_hora" in resumo.sql_totais("2026-09", "dev")
    assert "dev_gold.dim_zona" in resumo.sql_zonas("2026-09", "dev")


def test_take_rate_e_razao_das_somas_e_nao_media_de_razoes():
    """A fórmula é a do `_gold.yml` (spec 2.5), com o `cuidado` que ela carrega.

    Média de take rates por hora e zona daria outro número, parecido o bastante para ninguém
    desconfiar. É o primeiro aviso de CUIDADO do dicionário, e vale para esta DAG como vale para as
    medidas DAX e para o agente: uma fórmula, três lugares.
    """
    sql = resumo.sql_totais("2026-09")
    assert "(tarifa - repasse) / nullif(tarifa, 0) * 100" in sql
    assert "avg(" not in sql


NUMERICAS_DOS_TOTAIS = (
    "valor_mes", "valor_mes_anterior", "valor_ano_passado",
    "variacao_mes_anterior", "variacao_ano_passado",
)
NUMERICAS_DAS_ZONAS = (
    "corridas_mes", "corridas_mes_anterior", "variacao_corridas", "variacao_pct",
)


def _projecoes(sql: str) -> dict[str, str]:
    """As colunas do SELECT final, lidas com parser e não com `split`.

    Pelo mesmo motivo do validador do agente: a primeira versão deste teste procurava `as varchar)`
    na mesma LINHA do apelido, e o `case ... end as valor_mes` tem o cast três linhas acima. O teste
    passava a reprovar SQL correto. Ler a árvore responde "esta projeção tem cast", e não "a linha
    tem a palavra".
    """
    import sqlglot

    arvore = sqlglot.parse_one(sql, dialect="athena")
    return {e.alias_or_name: e.sql(dialect="athena").lower() for e in arvore.expressions}


def test_todo_numero_sai_do_sql_em_texto():
    """Nenhuma coluna numérica escapa do `cast(... as varchar)`, em nenhum ramo do CASE.

    É a trava 1 do módulo. O caminho do número até o prompt passa por pandas, e pandas que recebe
    inteiro com nulo devolve `20491199.0`: o modelo escreveria "20.491.199" e a conferência
    compararia com "204911990", que não casa. Nada falharia, só pararia de conferir.

    A contagem de `as varchar)` contra a de `then` existe porque o CASE tem dois ramos (contagem não
    arredonda, percentual e dólar arredondam em 2 casas), e um ramo sem cast seria invisível.
    """
    for sql, numericas in (
        (resumo.sql_totais("2026-09"), NUMERICAS_DOS_TOTAIS),
        (resumo.sql_zonas("2026-09"), NUMERICAS_DAS_ZONAS),
    ):
        projecoes = _projecoes(sql)
        for nome in numericas:
            assert nome in projecoes, f"a coluna {nome} desapareceu do SELECT final"
            texto = projecoes[nome]
            assert "as varchar)" in texto, f"{nome} volta como número: {texto}"
            assert texto.count("as varchar)") >= max(1, texto.count(" then ")), (
                f"{nome} tem ramo de CASE sem cast: {texto}"
            )


def test_ranking_de_zonas_tem_piso_e_exclui_a_zona_desconhecida():
    sql = resumo.sql_zonas("2026-09")
    assert f"greatest(c.corridas_mes, c.corridas_anterior) >= {resumo.PISO_DE_CORRIDAS}" in sql
    assert "z.is_zona_conhecida" in sql
    assert f"posicao_subiu <= {resumo.ZONAS_NO_RANKING}" in sql


def test_a_zona_que_zerou_entra_no_ranking_das_quedas():
    """A queda mais grave de todas era a única que não aparecia.

    Zona sem nenhuma corrida no mês não tem linha na Gold, então o `max(case ...)` devolve NULO.
    Sem `coalesce`, a zona que ia de 5.000 corridas para zero saía do ranking, e o piso aplicado só
    ao mês anterior deixava de fora também a zona que nasceu. As duas são notícia.
    """
    sql = resumo.sql_zonas("2026-09")
    assert sql.count("coalesce(max(case when mes") == 2
    assert "nullif(corridas_anterior, 0)" in sql, "zona que nasceu dividiria por zero no percentual"


# ---------------------------------------------------------------------------
# A conferência de números: a avaliação que a spec 9.3 "b" pede
# ---------------------------------------------------------------------------

CSV_TOTAIS = (
    "metrica,mes,valor_mes,mes_anterior,valor_mes_anterior,variacao_mes_anterior,unidade\n"
    "corridas,2026-09,20491199,2026-08,21245000,-3.55,%\n"
    "take_rate_pct,2026-09,27.44,2026-08,26.87,0.57,pp\n"
)


def test_formato_passa_e_conta_nao_passa():
    """A fronteira é a mesma da TAREFA 2 do agente: dígito igual é formato; dígito diferente é conta."""
    pode = resumo.conferir(
        "Setembro de 2026 fechou com 20.491.199 corridas, 3,55% abaixo de agosto. "
        "O take rate foi de 27,44%, 0,57 pp acima.",
        CSV_TOTAIS,
    )
    assert pode.ok, pode.reprovados

    nao_pode = resumo.conferir("Setembro de 2026 teve 20,5 milhões de corridas.", CSV_TOTAIS)
    assert not nao_pode.ok
    assert "205" in nao_pode.reprovados


def test_arredondar_por_conta_propria_e_reprovado():
    """`27.44` escrito "27%" é conta, não formato: um dígito desapareceu."""
    conferencia = resumo.conferir("O take rate ficou em 27%.", CSV_TOTAIS)
    assert not conferencia.ok
    assert conferencia.reprovados == ("27",)


def test_o_mes_escrito_em_palavras_passa():
    """"setembro de 2026" cita o 2026, que só existe na entrada dentro de `2026-09`.

    Sem permitir os grupos de dígitos de cada célula, a conferência reprovaria a frase mais natural
    do resumo inteiro, e o instrumento erraria contra o texto certo.
    """
    assert resumo.conferir("Em setembro de 2026 o volume caiu.", CSV_TOTAIS).ok


def test_numero_negativo_citado_sem_o_sinal_passa():
    """A direção é palavra ("caiu"), o número é dígito. A conferência é sobre dígito."""
    assert resumo.conferir("As corridas caíram 3,55% contra agosto.", CSV_TOTAIS).ok


def test_dois_numeros_separados_por_virgula_nao_viram_um_so():
    """"27,44, e o volume" não pode ser lido como o número 27,44 seguido de outro dígito colado."""
    assert resumo.numeros_do_texto("ficou em 27,44, e caiu 3,55%") == ["2744", "355"]


def test_numero_no_fim_da_frase_nao_engole_o_ponto():
    assert resumo.numeros_do_texto("foram 20.491.199 corridas em 2026.") == ["20491199", "2026"]


def test_conferencia_nao_tem_bool():
    """De propósito, e o motivo é o defeito de 06/12/2026.

    O `Resposta.__bool__` do agente devolve `situacao == "ok"`, e `if n.resposta` passou a
    significar "a resposta tem número" em vez de "a resposta existe": toda recusa foi gravada no
    rastro como se não existisse. Objeto que responde "deu certo?" quando perguntam "você existe?"
    não falha, só mente. Aqui `bool()` é o padrão do Python (todo objeto é verdadeiro), e quem quer
    o resultado escreve `.ok`.
    """
    reprovada = resumo.Conferencia(citados=("205",), reprovados=("205",))
    assert not reprovada.ok
    assert bool(reprovada) is True, "ninguém deve perguntar 'deu certo?' com `if conferencia:`"


# ---------------------------------------------------------------------------
# O documento: a trava que é pré-requisito, não passo
# ---------------------------------------------------------------------------


def _documento(conferencia: resumo.Conferencia) -> str:
    return resumo.documento(
        mes="2026-09",
        narrativa=(
            "Setembro de 2026 fechou com 20.491.199 corridas, 3,55% abaixo de agosto. "
            "O take rate ficou em 27,44%, 0,57 pp acima do mês anterior."
        ),
        conferencia=conferencia,
        csv_totais=CSV_TOTAIS,
        csv_zonas="direcao,zona,corridas_mes\nsubiu,JFK Airport,120000\n",
        sql_dos_totais="select 1",
        sql_das_zonas="select 2",
        gerado_em="2026-12-08 21:00 UTC",
        execucao="manual__2026-12-08T21:00:00",
        chamadas=1,
        dolares=0.0123,
    )


def test_documento_se_recusa_a_existir_com_numero_reprovado():
    """A conferência é PRÉ-REQUISITO da publicação, não um passo depois dela.

    Mesma régua do `athena.executar`, que recebe um `Veredito` e não uma string, e do
    `cliente_da_api()`, que não existe sem autorização: trava que é um passo, um dia é esquecida.
    Para publicar texto reprovado, alguém tem de apagar esta verificação, e isso aparece no diff.
    """
    with pytest.raises(ValueError, match="REPROVADO"):
        _documento(resumo.Conferencia(citados=("205",), reprovados=("205",)))


def test_narrativa_vazia_nao_vira_documento():
    """Texto sem número passa na conferência de números: é o buraco óbvio de uma checagem de dígitos.

    A resposta vazia é a mais "aprovada" de todas, e sem este piso o documento sairia com cabeçalho,
    CSV, tabela de conferência e nada no meio. Acontece de verdade quando o modelo devolve só blocos
    de raciocínio.
    """
    aprovada = resumo.Conferencia(citados=(), reprovados=())
    assert aprovada.ok, "texto sem número não tem número errado: a conferência aprova"

    with pytest.raises(ValueError, match="mínimo"):
        resumo.documento(
            mes="2026-09",
            narrativa="   ",
            conferencia=aprovada,
            csv_totais=CSV_TOTAIS,
            csv_zonas="",
            sql_dos_totais="select 1",
            sql_das_zonas="select 2",
            gerado_em="2026-12-08 21:00 UTC",
        )


def test_documento_mostra_a_entrada_a_conferencia_e_o_sql():
    """O artefato tem de se auditar sozinho: a narrativa, os CSV que a geraram e as consultas."""
    texto = _documento(resumo.Conferencia(citados=("20491199", "2026"), reprovados=()))

    assert texto.startswith("# Resumo mensal: 2026-09")
    assert "20.491.199" in texto
    assert "metrica,mes,valor_mes" in texto, "o CSV da entrada vai no documento, byte por byte"
    assert "select 1" in texto and "select 2" in texto
    assert "$0.01230" in texto
    # A honestidade do que a checagem NÃO cobre fica escrita no próprio resumo
    assert "não confere a DIREÇÃO" in texto


def test_nome_e_caminho_do_arquivo_sao_por_mes():
    """Um arquivo por mês, sobrescrito: é o requisito de idempotência da Seção 7 da spec."""
    assert resumo.nome_do_arquivo("2026-09") == "resumo-2026-09.md"
    assert resumo.caminho_s3("2026-09").endswith("/llm/resumos/resumo-2026-09.md")
    assert resumo.caminho_s3("2026-09").startswith("s3://")


# ---------------------------------------------------------------------------
# A trava de gasto
# ---------------------------------------------------------------------------


def test_cliente_da_api_se_recusa_a_existir_sem_origem():
    """Autorização anônima é o mesmo que nenhuma.

    Só o caminho da RECUSA é testado: o caminho de sucesso importaria o SDK da Anthropic, e o
    princípio desta fase é que nenhum teste tenha como gastar um centavo.
    """
    with pytest.raises(RuntimeError, match="origem"):
        resumo.cliente_da_api("")
    with pytest.raises(RuntimeError, match="origem"):
        resumo.cliente_da_api("   ")


# ---------------------------------------------------------------------------
# A instrução: contrato, porque é ela que segura o modelo
# ---------------------------------------------------------------------------


def test_a_instrucao_proibe_calcular_e_explica_pp():
    """Teste de contrato. Estas três regras são a razão de a peça existir.

    Confundir ponto percentual com percentual é o erro de narrativa mais comum que existe com take
    rate, e inventar a causa ("subiu por causa da chuva") é o mais grave, porque não parece erro.
    """
    texto = resumo.instrucao()
    assert "NÃO CALCULE NADA" in texto
    assert "pp" in texto and "ponto percentual" in texto
    assert "NÃO EXPLIQUE A CAUSA" in texto
    assert str(resumo.MAX_PALAVRAS) in texto


def test_a_correcao_diz_quais_numeros_nao_existem():
    """"Refaça" sem dizer o que estava errado devolve o mesmo texto com outras palavras."""
    mensagens = resumo.pedir_correcao(
        "2026-09", CSV_TOTAIS, "", "O volume foi de 20,5 milhões.", ("205",)
    )
    assert mensagens[-1]["role"] == "user"
    assert "205" in mensagens[-1]["content"]
    assert mensagens[-2]["role"] == "assistant", "o texto recusado volta como turno do modelo"


def test_a_instrucao_nao_leva_o_dicionario_de_dados():
    """O modelo não escreve SQL aqui: mandar o dicionário pagaria pelo que ninguém usa.

    E abriria a porta para ele "conferir" a fórmula e recalcular, que é exatamente o proibido.
    """
    texto = resumo.instrucao()
    assert "fct_demanda_zona_hora" not in texto
    assert "cache_control" not in str(resumo.sistema()), "uma chamada por mês não reusa cache"
