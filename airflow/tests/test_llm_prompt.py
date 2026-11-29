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

import hashlib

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
