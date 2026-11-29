# ADR 0024: O agente não depende do Airflow, e recebe todo I/O de fora

- **Status:** Decidido e aplicado na Fase 6 (passo 4), 29/11/2026
- **Data:** 29/11/2026
- **Fase:** 6
- **Relacionado:** ADR 0022 (código de ML no `include` do Airflow — **já decidiu onde o `llm/` mora**),
  ADR 0008 (Airflow local e credencial), spec 9.1, spec 11.1, Fase 3 decisões F6 e F7
- **Não decide:** *onde* o módulo fica. Isso é o ADR 0022, que já estendeu a decisão à Fase 6 por
  escrito. Este ADR trata de uma restrição que o `include/ml/` não tinha

## Contexto

O `include/ml/` da Fase 5 tem **um** consumidor: a DAG `ml_forecast`, que roda dentro do contêiner.
Então ele pode importar o que o Airflow oferece, e importa — `include/ml/dados.py` usa o
`AwsBaseHook` para pegar a sessão da Connection `aws_default`.

O agente da Fase 6 tem **dois** consumidores, em ambientes diferentes:

| consumidor | onde roda | como chega à AWS | como chega à API da Anthropic |
|---|---|---|---|
| app Streamlit (spec 1 "a") | Mac, fora do contêiner | perfil SSO `rideshare-agente` | `ANTHROPIC_API_KEY` no ambiente |
| DAG `llm_monthly_summary` (spec 9.3) | contêiner | Connection `aws_default` | `ANTHROPIC_API_KEY` do `airflow/.env` |

Além disso, a camada 1 do guardrail exige que os dois sejam **identidades diferentes**: o agente
interativo usa o papel `RideshareAgenteGold` (só leitura da Gold, sessão de 1 hora), e a DAG segue
com a identidade que o Airflow já tem, porque ela roda SQL fixo e revisado no repositório
(`infra/terraform/iam_agente.tf`).

Um `from airflow...` em qualquer módulo do agente quebraria o primeiro consumidor na importação —
o Mac não tem Airflow instalado — e, pior, quebraria os **testes**: eles rodam nas duas pontas
(`scripts/testar.sh`), e o lado do Mac é o único que alcança o `dbt/_gold.yml`.

## Decisão

**Nenhum módulo de `airflow/include/llm/` importa `airflow`, e nenhum deles cria cliente de nuvem
ou lê arquivo por conta própria dentro do fluxo de uma pergunta.** Tudo que é I/O entra pronto,
por parâmetro:

```python
agente.perguntar(
    pergunta=...,
    cliente_api=...,       # anthropic.Anthropic(), criado por quem chama
    cliente_athena=...,    # sessao.client("athena"), criado por quem chama
    contexto_texto=...,    # montado UMA vez, fora do laço
    particoes=...,         # idem
)
```

Cada consumidor monta os seus clientes do jeito do seu ambiente, e o laço não sabe a diferença.

Três consequências que viraram regra escrita:

1. **`import boto3` fica dentro da função**, nunca no topo do módulo (`athena.sessao_de_perfil`).
   Mesmo truque do `include/ml/dados.sessao_airflow`: o módulo pode ser importado numa máquina sem
   boto3, o que é o que permite testar todo o formato do resultado sem nada da AWS por perto.
2. **O contexto é montado fora do laço.** Não é só economia de I/O: o texto do contexto é o prefixo
   cacheado, e remontá-lo por pergunta abriria a chance de ele sair diferente entre duas perguntas,
   fazendo o cache errar em **toda** chamada — 25x mais caro, sem erro nenhum aparecer.
3. **A sessão da AWS é criada DENTRO da task**, não no topo da DAG, para cada task ganhar a sua
   credencial de 1 hora (ADR 0008, decisão D8 da Fase 2).

A spec 11.1 e as entregas da Fase 6 (spec 12) foram atualizadas: `llm/` → `airflow/include/llm/`.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Módulos criam os próprios clientes, lendo variáveis de ambiente** | Menos parâmetro para passar. Mas aí o teste do laço precisaria de credencial de verdade — e o `astro dev pytest` carrega o `airflow/.env`, então a `ANTHROPIC_API_KEY` **está** disponível dentro dos testes. Um teste descuidado não falharia por falta de chave: gastaria dinheiro em silêncio, a cada rodada, para sempre |
| **Duas cópias do agente, uma por consumidor** | Cada uma livre para usar o que o seu ambiente tem. Mas o validador é a camada 3 do guardrail: duas cópias dele significam duas definições de "SQL seguro", e um dia uma delas fica para trás. A trava não pode ter versão |
| **O agente só dentro do Airflow, e o Streamlit fala com a DAG por API** | Um ambiente só. Mas o Streamlit interativo chamando DAG por pergunta é latência de dezenas de segundos para uma resposta de 4 — e, pela camada 1, perderia a identidade separada: tudo passaria a consultar com a credencial do Airflow |
| **Injeção só do cliente da API, mantendo o `AwsBaseHook` para o Athena** | Resolveria metade. A metade que sobra é a que importa: é a identidade da AWS que carrega a camada 1 do guardrail |

## Consequências

- **O laço inteiro é testável sem rede, sem credencial e sem gasto.** 28 testes do
  `test_llm_agente.py` com dublês da API e do Athena, incluindo os caminhos de falha que não dá
  para provocar de verdade sem gastar (estouro do teto de bytes, resposta cortada, recusa).
- **Cada chamador repete a montagem dos clientes.** É duplicação de verdade, aceita de propósito:
  são 3 linhas por chamador, e cada chamador tem um jeito legitimamente diferente de chegar à AWS.
- **O `_gold.yml` continua sendo o ponto fraco**, e não é resolvido aqui. O `config.caminho_gold_yml`
  procura em três lugares (variável de ambiente, caminho do contêiner, caminho relativo ao repo)
  porque a pasta `dbt/` é montada por volume só no `scheduler` e no `dag-processor` (Fase 3, decisão
  F6) e o `astro dev pytest` **copia** `airflow/` em vez de montar. Por isso 8 testes de contrato
  do contexto têm `skipif` e são conferidos no Mac, com o `scripts/testar.sh` cruzando as duas
  pontas e reprovando quem ficou sem resposta nos dois lugares.
- **A DAG `llm_monthly_summary` ainda não existe**, e quando existir não vai usar o
  `agente.perguntar`: ela roda SQL fixo (spec 9.3). O que ela vai reusar é o `athena.executar` e o
  `prompt`, com a identidade do Airflow. Se esse SQL fixo um dia precisar de tabela fora das 10 do
  núcleo (uma `ml_forecast_demanda`, por exemplo), isso é **ADR novo**, não um parâmetro de desvio
  no validador.
