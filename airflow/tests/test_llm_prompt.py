"""Testes do envelope das chamadas (Fase 6, passo 4). Nenhuma chamada à API: zero custo.

O que estes testes guardam, e por que cada um existe:
  - a FRONTEIRA DO CACHE (o que é fixo fica no `system`, o que varia fica fora). Um teste que
    quebra aqui significa conta mais alta, não erro — é a falha mais silenciosa da fase;
  - o DETERMINISMO do prefixo: um byte volátil (data, uuid, contador) custaria $0,0286 de escrita
    em toda pergunta, em vez de $0,00114 de leitura;
  - a SINCRONIA entre a instrução e o validador: instrução que não cita uma regra produz agente
    barrado tentando acertar.
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest

from include.llm import config, prompt

CONTEXTO_DE_MENTIRA = "TABELAS\n- dim_zona: uma linha por zona\n" * 20
PERGUNTA = "Qual foi o take rate em setembro de 2026?"


# ---------------------------------------------------------------------------
# A fronteira do cache
# ---------------------------------------------------------------------------
def test_o_system_e_um_bloco_so_com_o_breakpoint_no_fim():
    blocos = prompt.sistema(CONTEXTO_DE_MENTIRA)
    assert len(blocos) == 1
    assert blocos[0]["cache_control"] == {"type": "ephemeral"}


def test_a_pergunta_nao_entra_no_system():
    """Se a pergunta entrasse no prefixo, cada pergunta nova reescreveria o cache."""
    texto = prompt.sistema(CONTEXTO_DE_MENTIRA)[0]["text"]
    assert PERGUNTA not in texto


def test_o_system_e_identico_nas_duas_tarefas():
    """A razão de a instrução descrever as DUAS tarefas: prefixo compartilhado byte a byte.

    Quebrar isto não dá erro nenhum — só troca a leitura de cache da chamada 2 por uma escrita.
    """
    um = prompt.sistema(CONTEXTO_DE_MENTIRA)[0]["text"]
    dois = prompt.sistema(CONTEXTO_DE_MENTIRA)[0]["text"]
    assert hashlib.sha256(um.encode()).hexdigest() == hashlib.sha256(dois.encode()).hexdigest()


def test_o_system_e_deterministico_entre_execucoes():
    """Nada de `datetime.now()`, `uuid` ou iteração sobre set dentro do prefixo."""
    impressoes = {
        hashlib.sha256(prompt.sistema(CONTEXTO_DE_MENTIRA)[0]["text"].encode()).hexdigest()
        for _ in range(5)
    }
    assert len(impressoes) == 1


def test_o_contexto_vem_depois_da_instrucao():
    """Ordem fixa: instrução, linha vazia, dicionário. Trocar a ordem troca o prefixo."""
    texto = prompt.sistema(CONTEXTO_DE_MENTIRA)[0]["text"]
    assert texto.index("TAREFA 1") < texto.index("TABELAS")


# ---------------------------------------------------------------------------
# A instrução diz o que o validador cobra
# ---------------------------------------------------------------------------
def test_a_instrucao_cita_o_teto_do_limit_vindo_do_config():
    """O número não é escrito à mão: mudar config.TETO_LIMIT muda a instrução no mesmo commit."""
    assert str(config.TETO_LIMIT) in prompt.instrucao()


def test_a_instrucao_cita_as_10_tabelas_do_nucleo():
    texto = prompt.instrucao()
    for tabela in config.TABELAS_NUCLEO:
        assert tabela in texto, f"{tabela} não foi citada na instrução"


def test_a_instrucao_nao_cita_nenhuma_tabela_de_ml():
    """As ml_* ficam fora do contexto (decisão de 25/11). A instrução não pode reabrir a porta."""
    assert "ml_" not in prompt.instrucao()


@pytest.mark.parametrize(
    "regra",
    ["UNION", "partição", "LIMIT", "comentário", "razão de somas", "NAO_RESPONDIVEL"],
)
def test_a_instrucao_cobre_cada_regra_do_validador(regra: str):
    assert regra in prompt.instrucao()


def test_a_instrucao_anuncia_as_tres_tarefas():
    """A TAREFA 3 entrou em 03/12/2026. A abertura tem de contá-la, senão o modelo não a procura."""
    assert "TRÊS tarefas" in prompt.instrucao()


def test_o_marcador_da_tarefa_3_e_o_MESMO_que_o_agente_procura():
    """A GUARDA QUE IMPORTA NA TAREFA 3.

    O `prompt.py` ENSINA o modelo a responder `CONCEITO: ...` e o `agente.py` PROCURA esse prefixo
    para desviar do SQL. São dois arquivos escrevendo a mesma palavra, e divergir é silencioso: o
    modelo obedeceria, o agente não reconheceria, e o texto "CONCEITO: take rate é..." iria para o
    validador como se fosse SQL — barrado por ParseError, com duas chamadas pagas e nenhum erro
    que aponte a causa. Mesmo risco que já existe no NAO_RESPONDIVEL, e mesma forma de fechar.
    """
    from include.llm import agente

    assert f"{agente.CONCEITO}: <a explicação>" in prompt.instrucao()


@pytest.mark.parametrize(
    "trava",
    [
        "NENHUM NÚMERO na explicação",   # trava 2: explicar não é medir
        "pelo dicionário da camada Gold",  # trava 3: diz de onde veio
        "o mercado, o setor ou outra empresa",  # trava 4: a fronteira que protege a autoridade
        "sem markdown",  # trava 5: a resposta é lida em terminal e em app
    ],
)
def test_a_tarefa_3_leva_as_travas_que_o_ronald_aprovou(trava: str):
    """As travas de 30/11/2026, aprovadas em 03/12: sem elas a TAREFA 3 vira risco, não recurso.

    A trava 4 é a razão de a C04 lacrada ser de RECUSA: "qual o take rate típico do setor" sai da
    memória de treino do modelo, não do dicionário, e sairia com a autoridade do agente oficial.
    """
    assert trava in prompt.instrucao()


def test_a_instrucao_so_manda_explicar_o_que_esta_no_dicionario():
    """A fronteira da TAREFA 3 em uma frase: o dicionário é a fonte, não a memória do modelo."""
    texto = prompt.instrucao()
    assert "Use SÓ o dicionário de dados abaixo" in texto
    assert "Você não é fonte sobre o setor" in texto


def test_a_instrucao_permite_limit_com_agregacao():
    """Achado A de 30/11/2026: a instrução dizia "com agregação, não use LIMIT" e a R5 ACEITA.

    As perguntas-ouro G01, G02 e H01 são de "top 1" e o SQL certo PRECISA de `limit 1`. A instrução
    proibia o uso legítimo (ranking) junto com o abusivo (truncar resposta completa). Instrução mais
    estrita que o validador faz o modelo evitar SQL que passaria — e aí ele devolve 31 linhas para a
    TAREFA 2 escolher o máximo, onde ele não pode calcular.
    """
    texto = prompt.instrucao()
    assert "SEMPRE permitido" in texto
    assert "ranking" in texto
    assert "nunca reprova" in texto
    assert "não use `LIMIT`" not in texto, "a proibição absoluta não pode voltar"


def test_a_tarefa_1_manda_converter_unidade_na_consulta():
    """Decidido em 29/11/2026, depois da 1a medição real: `0.2236326527629818` na resposta.

    A regra 1 da TAREFA 2 proíbe o modelo de converter para 22,36% — isso é multiplicar e
    arredondar, ou seja, calcular. Então a conversão tem de acontecer onde calcular é permitido e
    auditável: dentro do SQL que o validador leu e aprovou.
    """
    texto = prompt.instrucao()
    assert "round(" in texto
    assert "* 100, 2" in texto
    assert "_pct" in texto, "o nome da coluna tem de dizer a unidade"


def test_a_tarefa_1_diz_quantas_casas_tem_dinheiro_dividido():
    """Achado na 1a rodada completa das 24 abertas, em 06/12/2026, nas perguntas M02 e M03.

    A regra 6 tinha dois casos: razão em percentual arredonda em 2, dinheiro não arredonda. Dólar
    por milha não é nenhum dos dois — é dinheiro, mas vem de uma DIVISÃO, e "não arredondar" daria
    `5.770311203319502` na resposta. O buraco não fez o agente errar: fez cada um preencher de um
    jeito. O agente escolheu 2 casas, o gabarito da M02 tinha 4, e o da M04 (também dinheiro
    dividido) tinha 2. Três artefatos discordando, e nenhum errado, porque nada dizia qual era.

    O Ronald decidiu em 06/12/2026: dinheiro dividido se lê em CENTAVOS, 2 casas. Gabaritos da M02
    e da M03 passaram de `5.7703`/`1.3937` para `5.77`/`1.39`.

    Este teste existe porque a regra 6 é uma lista, e lista com dois itens parecidos convida a
    "simplificar" de volta para um — que é exatamente o estado que produziu o desalinhamento.
    """
    texto = prompt.instrucao()
    assert "dinheiro que vem de uma DIVISÃO" in texto
    assert "`round(<formula>, 2)`" in texto, "a forma do arredondamento tem de estar escrita"
    assert "receita_por_milha_usd" in texto, "o nome da coluna tem de dizer a unidade"
    assert "dinheiro: deixe como estão" not in texto, (
        "o item antigo juntava contagem e dinheiro dividido num caso só; não pode voltar"
    )


def test_a_tarefa_2_define_a_fronteira_entre_formatar_e_calcular():
    """A fronteira que o Ronald aprovou: os DÍGITOS são os mesmos ou não são.

    Sem um critério verificável, "formate o número" virava licença para o modelo escrever
    "20,5 milhões" — que é arredondar, ou seja, inventar um número que não está no CSV.
    """
    texto = prompt.instrucao()
    assert "PODE" in texto and "NÃO PODE" in texto
    assert "20.491.199" in texto, "o exemplo do que pode: só separador de milhar"
    assert "20,5 milhões" in texto, "o contraexemplo: dígito que desaparece"


def test_a_tarefa_2_proibe_markdown():
    """A resposta é lida em terminal e em app, não em renderizador de markdown."""
    texto = prompt.instrucao()
    assert "sem markdown" in texto.lower()


def test_a_instrucao_proibe_calcular_na_tarefa_2():
    """O coração do "LLM não calcula": o número vem do Athena, o modelo só redige em volta."""
    texto = prompt.instrucao()
    assert "NÃO CALCULE" in texto
    assert "tem de aparecer no CSV" in texto


@pytest.mark.parametrize("ambiente,banco", [("prod", "gold"), ("dev", "dev_gold")])
def test_a_instrucao_usa_o_banco_do_ambiente(ambiente: str, banco: str):
    assert f"`{banco}`" in prompt.instrucao(ambiente)


# ---------------------------------------------------------------------------
# As mensagens que ficam fora do prefixo
# ---------------------------------------------------------------------------
def test_pedir_sql_leva_a_pergunta_e_diz_a_tarefa():
    (mensagem,) = prompt.pedir_sql(PERGUNTA)
    assert mensagem["role"] == "user"
    assert PERGUNTA in mensagem["content"]
    assert "TAREFA 1" in mensagem["content"]


def test_pedir_correcao_leva_o_motivo_e_o_sql_barrado():
    (mensagem,) = prompt.pedir_correcao(
        PERGUNTA,
        "SELECT count(*) FROM gold.fct_od_mensal",
        "A tabela `fct_od_mensal` é um fato e está sem filtro de partição",
    )
    conteudo = mensagem["content"]
    assert "sem filtro de partição" in conteudo
    assert "FROM gold.fct_od_mensal" in conteudo
    assert "REPROVADA" in conteudo


def test_pedir_correcao_e_uma_mensagem_so_sem_historico():
    """Histórico de turnos cresceria e empurraria a fronteira do cache a cada tentativa."""
    assert len(prompt.pedir_correcao(PERGUNTA, "SELECT 1", "motivo")) == 1


def test_pedir_resposta_leva_csv_sql_e_numero_de_linhas():
    (mensagem,) = prompt.pedir_resposta(
        PERGUNTA, "SELECT 1", "take_rate\n0.264", linhas=1
    )
    conteudo = mensagem["content"]
    assert "TAREFA 2" in conteudo
    assert "take_rate\n0.264" in conteudo
    assert "1 linha(s)" in conteudo


def test_pedir_resposta_avisa_quantas_linhas_para_amostra_nao_virar_total():
    """Com LIMIT, o CSV pode ser amostra. O modelo tem de saber para não falar como se fosse tudo."""
    (mensagem,) = prompt.pedir_resposta(PERGUNTA, "SELECT 1", "a\n1", linhas=100)
    assert "100 linha(s)" in mensagem["content"]


# ---------------------------------------------------------------------------
# Guarda estática: nada que mude sozinho pode entrar no prefixo
# ---------------------------------------------------------------------------
# POR QUE ESTA GUARDA EXISTE (achado em 29/11/2026, respondendo a uma pergunta do Ronald)
# O teste de determinismo acima roda sistema() cinco vezes e compara o sha256. Isso pega
# `datetime.now()`, que muda a cada microssegundo — mas NÃO pega `date.today()`, porque as cinco
# execuções acontecem no mesmo dia. E `date.today()` no prefixo é um problema real: não pelo custo
# (o cache acerta dentro da rodada, já que a data só muda à meia-noite), mas porque a medição das
# perguntas-ouro deixa de ser reproduzível — o prompt de hoje não é o de amanhã. É a mesma aula do
# `ORDEM` do backtest da Fase 5: o que entra na medição não pode mudar sozinho.
#
# Se um dia o agente precisar saber a data, ela vai na MENSAGEM do usuário, depois do breakpoint.
_FONTES_DE_VARIACAO = ("datetime", "date.today", "time.time", "uuid", "random", "os.environ")


def test_o_prompt_nao_consulta_relogio_nem_sorteio():
    """Guarda estática do prefixo, que o teste de determinismo não consegue dar."""
    fonte = Path(prompt.__file__).read_text(encoding="utf-8")
    # Comentários e docstrings explicam o problema citando os nomes; a guarda olha só o código.
    codigo = "\n".join(
        linha for linha in fonte.splitlines() if not linha.lstrip().startswith("#")
    )
    arvore = ast.parse(codigo)
    usados = {
        no.id for no in ast.walk(arvore) if isinstance(no, ast.Name)
    } | {
        no.attr for no in ast.walk(arvore) if isinstance(no, ast.Attribute)
    } | {
        alias.name.split(".")[0]
        for no in ast.walk(arvore)
        if isinstance(no, (ast.Import, ast.ImportFrom))
        for alias in (no.names or [])
    }
    proibidos = {
        fonte_proibida
        for fonte_proibida in _FONTES_DE_VARIACAO
        if fonte_proibida.split(".")[0] in usados
    }
    assert not proibidos, (
        f"o prompt passou a usar {sorted(proibidos)}. Nada que mude sozinho pode entrar no "
        "prefixo: quebra o cache e, pior, torna a medição das perguntas-ouro irreproduzível"
    )
