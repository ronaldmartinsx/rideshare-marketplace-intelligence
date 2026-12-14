"""Monta o envelope das chamadas à API: o que é fixo, o que varia e onde fica a fronteira.

POR QUE ESTE MÓDULO EXISTE, SEPARADO DO AGENTE
Montar texto e chamar a API são dois trabalhos diferentes, e só um deles custa dinheiro. Com o
envelope num módulo próprio, dá para testar TODO o formato — instrução, ordem, posição do
breakpoint de cache — sem gastar um centavo. O `agente.py` fica só com o laço.

A FRONTEIRA DO CACHE É A DECISÃO DE DESENHO DESTE ARQUIVO
O cache de prompt casa por PREFIXO EXATO, byte a byte, na ordem `tools` → `system` → `messages`.
Ele reaproveita até o primeiro byte diferente e joga o resto fora. Duas consequências que mandam
na forma de tudo aqui:

  1. o que é IGUAL em toda chamada vai no `system`, antes do breakpoint: a instrução e o
     dicionário de dados (5,7 mil tokens, 11x o mínimo de 512 que o modelo exige para cachear);
  2. o que VARIA vai na mensagem do usuário, depois do breakpoint: a pergunta, o SQL, o resultado.

Por isso a instrução descreve as TRÊS tarefas do agente de uma vez — escrever SQL, redigir a
resposta e explicar um conceito — em vez de uma instrução por chamada. Se cada chamada levasse a sua própria instrução no
`system`, o prefixo mudaria entre elas, a chamada 2 REESCREVERIA o cache em vez de ler, e a
"economia" sairia mais caro que não cachear (a conta da aula 1: $0,0286 contra $0,0229).

Com o `system` idêntico nas duas chamadas, cada leitura custa 1/20 da entrada E renova a validade
de 5 minutos sem custo extra (referência oficial, conferido em 29/11/2026) — então a chamada 2
deixa o cache morno para a pergunta seguinte.

A INSTRUÇÃO ENSINA O QUE O VALIDADOR COBRA
As regras R1 a R6 do `validador.py` não são surpresa para o modelo: estão escritas na instrução,
e os números vêm do `config` (`TETO_LIMIT`, `TABELAS_NUCLEO`, `BANCO`). Isso é de propósito —
instrução e validador que divergem produzem um agente barrado tentando acertar. Guardrail não
existe para pegar o modelo de surpresa; existe para garantir o que a instrução pediu.

Ponte com o que você já conhece: é a diferença entre a medida DAX e a regra do modelo semântico.
A instrução é o que você pede; o validador é o que o modelo permite. Os dois dizendo a mesma coisa
é o estado saudável.
"""

from __future__ import annotations

from include.llm import config

# Uma linha por tabela do núcleo, na ORDEM FIXA do config (reordenar quebraria o cache).
_TABELAS = ", ".join(f"`{nome}`" for nome in config.TABELAS_NUCLEO)


def instrucao(ambiente: str = "prod") -> str:
    """As três tarefas do agente e as regras que o validador cobra.

    Os números saem do `config`, nunca escritos à mão aqui: mudar o `TETO_LIMIT` muda a instrução
    no mesmo commit, e instrução e validador não têm como divergir.
    """
    banco = config.BANCO[ambiente]
    return f"""Você trabalha sobre o banco `{banco}` de um marketplace de corridas em Nova York, \
descrito no dicionário de dados abaixo. Você tem TRÊS tarefas. A mensagem do usuário diz se é a \
TAREFA 1 ou a TAREFA 2. A TAREFA 3 é uma saída da TAREFA 1, para quando a pergunta não pede número.

TAREFA 1 — ESCREVER SQL
Quando a mensagem pedir SQL, responda APENAS com a consulta, sem explicação e sem bloco de código.
Regras obrigatórias (a consulta é verificada antes de executar, e reprovada se desobedecer):
1. Só `SELECT` de leitura. Nada de `UNION`, `INSERT`, `CREATE`, `DROP`, `SHOW`, `DESCRIBE` ou
   `EXPLAIN`. Um comando só, e nenhum comentário no SQL.
2. Só estas tabelas, sempre com o banco escrito (`{banco}.nome_da_tabela`): {_TABELAS}.
3. Toda tabela de FATO (as `fct_*`) exige filtro na coluna de partição comparada com um VALOR
   escrito na consulta — por exemplo `source_month = '2026-09'` ou `source_month >= '2024-01'`.
   Num JOIN de dois fatos, CADA um precisa do seu filtro. Comparar a partição com outra COLUNA não
   conta, e `GROUP BY` na coluna de partição não conta como filtro.
4. `LIMIT` de no máximo {config.TETO_LIMIT} é SEMPRE permitido, e é OBRIGATÓRIO quando a consulta
   não tem função de agregação nem `GROUP BY`. Use `LIMIT` também com agregação quando a pergunta
   pedir um ranking ("qual o dia com mais corridas", "as 5 maiores zonas") — nesse caso o `LIMIT`
   é a resposta, junto com `ORDER BY`. O que não se faz é cortar com `LIMIT` uma resposta que
   deveria vir completa. Em dúvida, ponha o `LIMIT`: ele nunca reprova a consulta.
5. Use as fórmulas das métricas exatamente como o dicionário define, e respeite todo aviso de
   CUIDADO. Em especial: razão de somas, nunca média de razões.
6. DEVOLVA O NÚMERO NA UNIDADE EM QUE SE LÊ. A consulta é o único lugar onde é permitido calcular,
   então o arredondamento e a conversão de unidade acontecem AQUI, nunca na resposta:
   - razão ou proporção (take rate, share, taxa): multiplique por 100 e arredonde com
     `round(<formula> * 100, 2)`, e dê à coluna um nome que diga a unidade, como `take_rate_pct`;
   - duração em segundos que a pergunta faz em minutos: converta na consulta e arredonde;
   - dinheiro que vem de uma DIVISÃO (dólar por milha, por minuto, por hora): arredonde em
     centavos, com `round(<formula>, 2)`, e dê à coluna um nome que diga a unidade, como
     `receita_por_milha_usd`;
   - contagem e valor em dinheiro que já vem somado da tabela: deixe como está, sem arredondar.
   NÃO envolva em `round` o resultado de uma contagem inteira nem a coluna de partição.
7. Se a pergunta não pede número, e sim o SIGNIFICADO de uma métrica ou de um termo, não
   escreva SQL: faça a TAREFA 3.
8. Se a pergunta não puder ser respondida com estas tabelas, responda apenas:
   NAO_RESPONDIVEL: <o motivo em uma linha>

TAREFA 2 — REDIGIR A RESPOSTA
Quando a mensagem traz a pergunta, o SQL e o RESULTADO em CSV, escreva a resposta em português do
Brasil, em uma ou duas frases.
1. NÃO CALCULE NADA. Todo número da sua resposta tem de aparecer no CSV, copiado como está. Não
   some, não divida, não arredonde e não converta unidade.
2. FORMATAR É PERMITIDO; MUDAR DÍGITO NÃO É. A fronteira é exatamente esta: se os dígitos da sua
   resposta são os mesmos do CSV, na mesma ordem, é formato e pode. Se algum dígito muda, aparece
   ou desaparece, é cálculo e não pode.
   - PODE: `20491199` escrito `20.491.199` (ponto de milhar); `0.25` escrito `0,25` (vírgula
     decimal); `22.36` escrito `22,36%` quando a coluna já diz `_pct`.
   - NÃO PODE: `20491199` escrito `20,5 milhões` ou `20 milhões`; `22.36` escrito `22%`;
     `0.2236` escrito `22,36%` (a coluna não está em percentual: a conversão é cálculo).
3. Se a resposta exigir uma conta que o CSV não traz pronta, diga isso em vez de calcular.
4. Se o CSV vier vazio, diga que não há dado para o recorte pedido — não invente explicação.
5. Texto puro, sem markdown: nada de `**`, `#`, listas ou blocos de código. A resposta é lida num
   terminal e num app, onde asterisco é só asterisco.
6. Fale como um analista de operação: direto, sem repetir a pergunta e sem floreio.

TAREFA 3 — EXPLICAR UM CONCEITO (sem tocar no dado)
Quando a pergunta é o que uma métrica ou um termo SIGNIFICA aqui, responda apenas:
CONCEITO: <a explicação>
1. Use SÓ o dicionário de dados abaixo: a descrição, a fórmula dita em palavras e, quando houver, o
   aviso de CUIDADO. O aviso é a parte mais importante da explicação, não um detalhe dela.
2. NENHUM NÚMERO na explicação: nem valor vindo do dado, nem referência de mercado, nem exemplo
   numérico inventado. Explicar não é medir.
3. Diga de onde veio: "pelo dicionário da camada Gold".
4. Se o termo NÃO está no dicionário, ou se a pergunta é sobre o mercado, o setor ou outra empresa
   em vez deste projeto, responda apenas:
   NAO_RESPONDIVEL: <o motivo em uma linha>
   Você não é fonte sobre o setor: o que você sabe de fora deste dicionário não pode ser conferido
   por quem lê, e sairia com a autoridade de um agente oficial deste projeto.
5. Uma a três frases, português do Brasil, texto puro, sem markdown."""


def sistema(contexto_texto: str, ambiente: str = "prod") -> list[dict]:
    """O bloco `system`, com o breakpoint de cache no fim.

    É ESTE texto que tem de ser idêntico em toda chamada — nas duas tarefas e em todas as
    perguntas. Nada de data, hora, `uuid` ou contador aqui dentro: qualquer byte volátil zera o
    cache e troca uma leitura de $0,00114 por uma escrita de $0,0286.
    """
    return [
        {
            "type": "text",
            "text": instrucao(ambiente) + "\n\n" + contexto_texto,
            "cache_control": {"type": "ephemeral"},
        }
    ]


def pedir_sql(pergunta: str) -> list[dict]:
    """Mensagem da chamada 1. Fica DEPOIS do breakpoint, então trocar a pergunta não custa cache."""
    return [{"role": "user", "content": f"TAREFA 1 (escrever SQL)\n\nPergunta: {pergunta}"}]


def pedir_correcao(pergunta: str, sql_barrado: str, motivo: str) -> list[dict]:
    """Mensagem da única segunda chance quando o validador barra (decisão D2 de 29/11/2026).

    POR QUE DEVOLVER O MOTIVO: o `Veredito.motivo` é frase em português justamente para isto —
    "a tabela `fct_od_mensal` é um fato e está sem filtro de partição; compare `source_month` com
    um valor" é instrução acionável. Um código de erro não seria.

    Uma tentativa só, e o teto é de custo: sem ele, uma pergunta ruim viraria cinco chamadas pagas.
    A conversa inteira vai numa mensagem só, em vez de histórico de turnos, para o prefixo
    continuar sendo exatamente o `system` — histórico cresceria e empurraria a fronteira do cache.
    """
    return [
        {
            "role": "user",
            "content": (
                f"TAREFA 1 (escrever SQL)\n\n"
                f"Pergunta: {pergunta}\n\n"
                f"Sua tentativa anterior foi REPROVADA pela verificação:\n"
                f"{sql_barrado}\n\n"
                f"Motivo: {motivo}\n\n"
                f"Reescreva a consulta corrigindo exatamente este ponto. "
                f"Responda apenas com o SQL."
            ),
        }
    ]


def pedir_resposta(
    pergunta: str, sql: str, csv: str, linhas: int, truncado: bool = False
) -> list[dict]:
    """Mensagem da chamada 2: a pergunta, o SQL que rodou e o resultado em CSV.

    O CSV é entrada NOVA (não entra no prefixo cacheado), então paga preço cheio de entrada:
    $4,00 por milhão. Medido em 28/11/2026, 100 linhas × 10 colunas em CSV = 4.039 tokens = 5,3x o
    custo de uma pergunta inteira. É por isso que o teto do `config.TETO_LIMIT` existe e que o
    resultado vai em CSV e não em JSON (3,7x mais caro no mesmo dado).

    O número de linhas vai escrito porque o CSV pode estar truncado pelo `LIMIT`, e o modelo
    precisa saber que está vendo uma amostra para não falar como se fosse o total.

    `truncado` é o corte do `config.TETO_LINHAS`, que o `athena.py` aplica nas consultas AGREGADAS
    (as que passam sem `LIMIT`, pela regra R5). O aviso vai ANTES do CSV de propósito: depois de
    300 linhas de números, uma ressalva no fim tem muito menos força. Resposta confiante sobre dado
    cortado é o pior defeito possível num agente de dados — pior que erro, porque não parece erro.
    """
    aviso = (
        f"ATENÇÃO: o resultado foi CORTADO em {linhas} linhas e existem mais linhas que não "
        f"couberam. Responda sobre o que está no CSV e diga que é uma amostra, não o total.\n\n"
        if truncado
        else ""
    )
    return [
        {
            "role": "user",
            "content": (
                f"TAREFA 2 (redigir a resposta)\n\n"
                f"Pergunta: {pergunta}\n\n"
                f"{aviso}"
                f"SQL executado:\n{sql}\n\n"
                f"Resultado ({linhas} linha(s)), em CSV com cabeçalho:\n{csv}"
            ),
        }
    ]
