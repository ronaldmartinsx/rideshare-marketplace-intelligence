"""Decisões do agente NL2SQL, num lugar só (Fase 6).

Mesma ideia do include/ml/config.py: o que é ESCOLHA fica aqui, para ser revisada sem ler o código.
O que é regra (montar texto, validar SQL, chamar a API) fica nos outros módulos.
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Onde o agente lê
# ---------------------------------------------------------------------------

# Mesma convenção da macro generate_schema_name do dbt e do include/ml/config.py
BANCO = {"dev": "dev_gold", "prod": "gold"}

# Workgroup EXCLUSIVO do agente, criado em 25/11/2026 (infra/terraform/athena.tf).
# Teto de 1 GiB por consulta: a camada 2 do guardrail, a única que barra um SELECT válido e caro.
# NÃO trocar por "rideshare" (teto de 3 GiB, dimensionado para o incremental do dbt) nem por
# "rideshare-bi": o papel RideshareAgenteGold só tem permissão de Athena neste workgroup.
WORKGROUP = "rideshare-agente"

# ---------------------------------------------------------------------------
# Quais tabelas o agente conhece
# ---------------------------------------------------------------------------
# O banco gold tem 16 tabelas. O agente vê só estas 10 (decisão de 25/11/2026).
#
# Por que as 6 ml_* ficam de fora:
#   - ml_forecast_demanda é PREVISÃO. Com ela no contexto, "quantas corridas em 2026?" convida o
#     modelo a somar realizado com previsto — e o resultado é um SQL válido-mas-errado, a falha
#     que nenhuma camada do guardrail pega;
#   - ml_features_demanda, ml_baseline_demanda e ml_wape_baseline têm grão "corte × hora-alvo ×
#     zona". O "corte" não é uma data de corrida, é a data em que a previsão foi feita (Fase 5,
#     decisão D1). Confundir os dois é erro quase garantido;
#   - cada tabela a mais engorda o prefixo, e o prefixo é pago em TODA pergunta.
#
# A ORDEM É FIXA E IMPORTA. O contexto é montado percorrendo esta tupla, e o cache de prompt casa
# por prefixo byte a byte: reordenar aqui (ou usar um set, que não tem ordem estável) faria o cache
# errar em toda chamada e ainda pagar a sobretaxa de escrita. Dimensões primeiro, fatos depois.
TABELAS_NUCLEO = (
    "dim_zona",
    "dim_operadora",
    "dim_faixa_espera",
    "dim_tempo_hora",
    "dim_mes",
    "dim_periodo_espera",
    "fct_demanda_zona_hora",
    "fct_espera_histograma",
    "fct_od_diario",
    "fct_od_mensal",
)

# ---------------------------------------------------------------------------
# Qual recorte de tempo o dado cobre
# ---------------------------------------------------------------------------
# Serve ao app, que anuncia isto na tela para quem chega de fora e não sabe o que é o projeto.
#
# POR QUE É CONSTANTE E NÃO CONSULTA: a pergunta "até que mês existe dado?" não tem resposta barata.
# A `dim_mes` é CALENDÁRIO (36 meses, 2024 a 2026, com ou sem corrida dentro), então o máximo dela
# diria 2026-12 e estaria errado. E um `max(source_month)` numa tabela de FATO é consulta sem filtro
# de partição, que a regra R4 do validador barra, com razão.
#
# O QUE O TESTE PEGA E O QUE ELE NÃO PEGA, e isto foi aprendido doendo em 10/12/2026.
# O `test_app_tema.py` compara estes valores com o que o `docs/perguntas-ouro-abertas.md` declara
# no Anexo A, então ele pega UM dos dois lugares sendo atualizado sem o outro. Ele NÃO pega os dois
# estando igualmente errados, que foi exatamente o que aconteceu: o pipeline construiu 2026-10
# sozinho (é o que a spec 3.5 promete), os dois lugares continuaram dizendo 2026-09, e o teste
# passou verde enquanto o app público afirmava um recorte que o dado desmentia.
#
# Teste que compara duas cópias da mesma frase garante COERÊNCIA, nunca VERDADE. A verdade mora na
# Gold, e só uma rodada contra o dado a revela: foi a pergunta-ouro H01 que derrubou isto, não o
# teste.
#
# CONFERIDO EM 10/12/2026 contra as três fatos (todas 2024-01 a 2026-10, 34 meses,
# 694.857.500 corridas, iguais entre si). Quando chegar mês novo, isto aqui envelhece de novo:
# é número escrito à mão sobre dado que cresce, e a defesa é reconferir, não confiar.
RECORTE_DOS_DADOS = ("2024-01", "2026-10")
MESES_DE_DADO = 34
RECORTE_CONFERIDO_EM = "10/12/2026"


# ---------------------------------------------------------------------------
# Onde está a semântica (grão, descrições, fórmulas, cuidados)
# ---------------------------------------------------------------------------
# O _gold.yml é a FONTE ÚNICA das métricas (spec 2.5): as mesmas fórmulas alimentam as medidas DAX
# da Fase 4 e o contexto do agente. Ele NÃO tem o schema: lista só as colunas que recebem teste ou
# descrição (30 das 86 colunas reais, conferido em 25/11/2026). O schema vem da Glue.
#
# Três ambientes, três caminhos para o mesmo arquivo:
#   1. RIDESHARE_GOLD_YML no ambiente  -> manda em tudo (teste, caso especial)
#   2. /usr/local/airflow/dbt/...       -> dentro do contêiner (volume do docker-compose.override)
#   3. relativo a este arquivo          -> no Mac (Streamlit e pytest)
RELATIVO_AO_REPO = Path(__file__).resolve().parents[3] / "dbt" / "models" / "marts" / "_gold.yml"
NO_CONTEINER = Path("/usr/local/airflow/dbt/models/marts/_gold.yml")


# Formato do valor de cada coluna de partição.
#
# Por que isto é escrito à mão, quando a partição em si é lida do dbt: o `partitioned_by` diz o NOME
# da coluna, nunca o formato do valor. Sem o formato, o modelo escreve `source_month = '202609'` ou
# `source_month = '2026-09-01'` e a consulta volta vazia — SEM erro, que é a pior forma de errar.
# Chave ausente aqui não quebra nada: o contexto só deixa de citar o formato.
FORMATO_DA_PARTICAO = {
    # Confirmado em 26/11/2026 no _gold.yml (dim_mes.ano_mes: "AAAA-MM, o mesmo formato do
    # source_month") e no código dos models (var('source_month', '2025-01')).
    "source_month": "texto no formato AAAA-MM, por exemplo '2026-09'",
}


def caminho_models() -> Path:
    """A pasta dos models de marts, onde ficam os .sql com o `partitioned_by`.

    Derivada do caminho do _gold.yml em vez de resolvida de novo: os dois moram na MESMA pasta, e
    duas resoluções independentes acabariam apontando para lugares diferentes um dia.
    """
    return caminho_gold_yml().parent


def caminho_gold_yml() -> Path:
    """O _gold.yml, onde ele estiver. Falha alto se não achar: contexto sem semântica é pior que erro."""
    do_ambiente = os.environ.get("RIDESHARE_GOLD_YML")
    if do_ambiente:
        return Path(do_ambiente)

    for candidato in (NO_CONTEINER, RELATIVO_AO_REPO):
        if candidato.is_file():
            return candidato

    raise FileNotFoundError(
        "_gold.yml não encontrado. Procurei em "
        f"{NO_CONTEINER} e {RELATIVO_AO_REPO}. "
        "Defina RIDESHARE_GOLD_YML se o arquivo estiver em outro lugar."
    )


# ---------------------------------------------------------------------------
# Validador de SQL (camada 3 do guardrail) — decidido em 28/11/2026
# ---------------------------------------------------------------------------
# As 52 linhas que justificam cada número estão em docs/cenarios-validador-sql.md.

# Dialeto do sqlglot. "athena" é o que entende Iceberg, aspas duplas de identificador e as funções
# do Trino. Trocar isto muda o que o parser aceita, então é escolha, não detalhe.
DIALETO = "athena"

# Teto do LIMIT numa consulta de DETALHE (sem agregação). Linha E4 da tabela.
#
# POR QUE 100, e por que isto NÃO é teto de custo: medido em 23/11/2026, `LIMIT 100` com ORDER BY
# leu 160,8 MB na fct_od_diario — o Athena varre igual, quem segura gasto é o teto de 1 GiB do
# workgroup (camada 2). O LIMIT protege outra coisa: o resultado volta para DENTRO do modelo como
# entrada nova, a preço cheio. Medido em 28/11/2026 com as 10 colunas da fct_od_diario:
# 100 linhas em CSV = 4.039 tokens = $0,0162, ou **2,7x** o custo de uma pergunta inteira
# ($0,00593, medido em 29/11/2026 com cache morno; antes eu usava a estimativa de $0,00304).
TETO_LIMIT = 100


# ---------------------------------------------------------------------------
# A chamada à API (passo 4)
# ---------------------------------------------------------------------------

# Padrão atual da casa. NÃO baixar para economizar sem decisão do Ronald: trocar de modelo muda a
# qualidade do SQL, e o cache é por modelo — trocar joga fora todo o cache acumulado.
MODELO = "claude-opus-5-5"

# `medium` é o padrão do claude-opus-5-5. Fixado de propósito, para ficar explícito o que está em
# uso. Trocar o nível invalida o cache dos `messages`, logo é decisão, não detalhe.
ESFORCO = "medium"

# Teto de tokens da RESPOSTA. Não é meta, é cinto de segurança: bater nele corta a saída no meio e
# obriga a repetir a chamada. Atenção: output_tokens inclui o raciocínio do modelo, que não aparece
# no texto. 8192 foi o usado na medição de 26/11/2026, com folga larga para o SQL.
MAX_TOKENS = 8192

# Preços por milhão de tokens, conferidos na referência oficial em 25 e 29/11/2026.
# escrita_cache = 1,25x a entrada (validade de 5 min); seria 2x para 1 hora.
# leitura_cache = 1/20 da entrada neste modelo, não 1/10 como na maioria.
PRECO = {"entrada": 4.00, "escrita_cache": 5.00, "leitura_cache": 0.20, "saida": 20.00}


# ---------------------------------------------------------------------------
# A execução no Athena (passo 4)
# ---------------------------------------------------------------------------

# Perfil do ~/.aws/config que o agente usa no Mac. NÃO é o rideshare-admin: rodar o agente como
# admin passaria por cima da camada 1 do guardrail, e aí o teste do guardrail estaria testando
# nada. Se este perfil não existir, o boto3 falha alto — que é o comportamento desejado.
PERFIL_AWS = "rideshare-agente"

# Teto de linhas trazidas do Athena para dentro do prompt da chamada 2.
#
# POR QUE EXISTE, se a regra R5 do validador já cobra LIMIT: a R5 só cobra LIMIT em consulta de
# DETALHE. Consulta COM agregação passa sem LIMIT nenhum, e `group by zona_id, hora` devolve
# milhares de linhas — todas entrando no prompt como entrada nova, a preço cheio de $4,00/milhão.
#
# POR QUE 300: é a maior dimensão do modelo (a dim_zona tem 263 zonas), então "métrica por zona"
# cabe inteira. Acima disso o resultado deixou de ser resposta e virou extrato: ninguém lê 300
# números em duas frases, e um resultado desse tamanho é sinal de que a pergunta saiu errada.
# Escala do custo, a partir da medição de 28/11/2026 (100 linhas × 10 colunas = 4.039 tokens):
# 300 linhas × 10 colunas ≈ 12 mil tokens ≈ $0,048. Resultado agregado costuma ter 2 a 4 colunas,
# então o caso realista fica perto de $0,01.
TETO_LINHAS = 300


# Teto de gasto de UMA sessão do app Streamlit (ADR 0010), em dólares.
#
# CORRIGIDO EM 05/12/2026, e a correção é de RACIOCÍNIO, não só de número. O Ronald perguntou o
# óbvio que eu não tinha visto: se a chamada paga está dentro do `if clicou:`, uma janela aberta a
# tarde inteira sem clique não gasta nada. Está certo. A justificativa anterior deste teto ("a
# janela esquecida aberta") descrevia um app que não é este.
#
# O QUE ELE DE FATO COBRE, nesta ordem:
#   1. O DANO de um erro futuro. No Streamlit o script roda INTEIRO a cada interação com a tela.
#      Hoje a chamada paga está dentro do `if clicou:`; no dia em que uma refatoração a tirar de
#      lá, toda tecla digitada vira pergunta paga, e a tela continua parecendo normal. É o mesmo
#      mecanismo do incidente de 30/11/2026 (um recorte engoliu o bloco da confirmação e o script
#      gastou $0,04830 sem perguntar). Com teto, esse erro custa o teto; sem teto, custa o crédito.
#   2. O total que ninguém sente. Cada clique custa menos de um centavo, e nenhum clique sozinho
#      faz alguém parar para pensar. Este é o único lugar em que o total é LIMITE, e não número na
#      barra lateral: mostrar não para nada.
#   3. O clique que não é do dono. Se um dia o app for aberto para outra pessoa (Fase 7), "só gasta
#      se eu clicar" vira "só gasta se qualquer um clicar", e este é o único freio que não depende
#      de quem está no teclado.
#
# POR QUE $0,15: são ~25 perguntas com cache morno a $0,00593 (CUSTO_POR_PERGUNTA_MORNA, medição B
# de 29/11/2026), ou ~18 contando a primeira da sessão, que escreve o cache e custa $0,04162. Mais
# que uma demonstração precisa, e 1,5% do crédito de $10.
#
# O valor anterior era $0,50, justificado com "~19 perguntas" a partir de $0,02564 — que é a MÉDIA
# da medição A, de antes das regras de formatação, e não o custo de uma pergunta morna. O número da
# fase ficou 4,3x menor na medição B, e o teto não acompanhou: ele estava valendo ~84 perguntas, não
# 19. Número velho em comentário envelhece calado, e aqui ele era a única justificativa do valor.
#
# Não é teto de projeto. Quem faz esse papel é o crédito de $10 sem auto-reload (decisão de
# 26/11/2026) e o aws_budgets_budget.mensal do lado da AWS.
TETO_SESSAO_DOLARES = 0.15


# Custo por pergunta, MEDIDO em 29/11/2026 (medição B, docs/validacao/fase-6.md seção 3).
# Servem para o app mostrar o preço ANTES do clique — estimativa na tela é pior que nenhuma, e
# nesta fase eu errei quatro estimativas de custo seguidas, todas otimistas.
#
# ATENÇÃO À VALIDADE: foram medidos com a instrução de 3.497 caracteres, ANTES da TAREFA 3
# (5.021 caracteres, 03/12/2026). O prefixo cresceu ~733 tokens, o que soma ~$0,00015 por pergunta
# morna e ~$0,0037 na primeira. Não remedi: são números de tela, não de relatório. O número que vai
# ao README sai da rodada das perguntas-ouro.
CUSTO_POR_PERGUNTA_MORNA = 0.00593

# A PRIMEIRA pergunta de cada sessão custa 7x: ela ESCREVE o cache (1,25x a entrada) em vez de ler
# (1/20). Não é desperdício, é o preço de entrada que as perguntas seguintes amortizam.
CUSTO_DA_PRIMEIRA_PERGUNTA = 0.04162


# ---------------------------------------------------------------------------
# O resumo mensal (spec 9.3 "b")
# ---------------------------------------------------------------------------

# Onde o Markdown do resumo é publicado. Mesmo bucket do lake e mesma ideia do BUCKET_MODELOS da
# Fase 5: S3, nunca Git. Git é para código; resumo é dado produzido por pipeline, muda todo mês e
# não tem revisão humana antes de existir.
#
# A spec 9.3 "b" aceita "docs/resumos/ ou no S3", e aqui tem de ser o S3 por um motivo prático: a
# DAG roda dentro do contêiner do Astro, que monta só a pasta dbt/ do repositório. Um resumo escrito
# em docs/ pelo contêiner não existiria no Mac.
BUCKET_RESUMOS = "rmartins-rideshare-lake"
PREFIXO_RESUMOS = "llm/resumos"

# Teto de chamadas à API numa rodada do resumo: a narrativa e a única segunda chance (a correção,
# quando a conferência de números reprova). Mesma decisão D2 do agente: uma tentativa só. Sem teto,
# um mês com dado estranho viraria cinco chamadas pagas sem ninguém pedir.
TETO_DE_CHAMADAS_DO_RESUMO = 2
