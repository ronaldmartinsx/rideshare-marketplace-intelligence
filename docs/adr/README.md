# Decisões de arquitetura (ADRs)

Um **ADR** (Architecture Decision Record) é o registro de uma decisão técnica que não tem volta
barata: o que estava em jogo, o que foi escolhido, o que foi descartado e o que isso custa depois.
Ele não é documentação do código, que o próprio código mostra. Ele responde à pergunta que o código
nunca responde: **por que assim, e não do outro jeito.**

Todo ADR deste projeto segue o mesmo formato: **Contexto → Decisão → Alternativas consideradas →
Consequências.** Decisão que mudou depois ganha uma seção de **Emenda**, com data, e o corpo
original fica como estava: ADR é registro histórico, não página que se reescreve.

A linha de **Status** no topo de cada arquivo é o que diz se aquilo ainda vale hoje.

## Os 29

| # | A decisão | Fase | Situação |
|---|---|---|---|
| [0001](0001-escolha-aws.md) | AWS (S3 + Glue + Athena) como plataforma | 0 | Decidida, em uso desde então |
| [0002](0002-iceberg-silver-gold.md) | Iceberg como formato de tabela da Silver e da Gold | 0 | Validada na Fase 1 |
| [0003](0003-bronze-imutavel-versionada.md) | Bronze imutável e versionada por `ingest_ts`, com manifesto só de acréscimo | 0 | Validada na Fase 2 |
| [0004](0004-chave-surrogate-e-duplicatas.md) | Chave surrogate por hash e política de duplicatas exatas | 3 | Validada nos 32 meses |
| [0005](0005-particao-por-source-month.md) | Partição da Silver e da Gold por `source_month` | 1 | Validada nas Fases 1 e 3 |
| [0006](0006-percentis-via-histograma.md) | Percentis de espera via histograma na Gold (18 faixas, grão por hora) | 3 | Validada; mudou a spec |
| [0007](0007-cbd-por-lista-de-zonas.md) | CBD definido por lista de zonas da MTA, e não pela taxa | 3 | Validada contra a cobrança real |
| [0008](0008-airflow-local-e-credencial.md) | Airflow local (Astro CLI) e a identidade dele na AWS | 0 e 2 | Credencial validada na Fase 2 |
| [0009](0009-fuso-horario.md) | Fuso horário: horário local de Nova York, sem fuso, nas corridas | 2 | Decidida com evidência nos dados |
| [0010](0010-interface-do-agente.md) | A interface do agente é um app Streamlit | 1 e 6 | Aplicada; o "sem publicação" foi revisto pelo 0026 |
| [0011](0011-pbip-no-repositorio.md) | PBIP (TMDL + PBIR) em `powerbi/` no lugar do `.pbix` | 4 | Aplicada |
| [0012](0012-estado-terraform-s3.md) | Estado do Terraform no S3, com versionamento e trava nativa | 0 | Decidida, em uso desde então |
| [0013](0013-layout-dev-no-s3.md) | Layout do ambiente de dev no S3 | 1 | Revisada em 14/10 e 18/10/2026 |
| [0014](0014-estrategia-incremental-silver.md) | Estratégia incremental da Silver (append + delete do mês) | 1 | Validada; idempotência confirmada |
| [0015](0015-leitura-da-bronze-por-projection.md) | Leitura da Bronze por partition projection, com a versão obrigatória | 2 | Validada |
| [0016](0016-registro-de-construcao-do-dbt.md) | Registro de construção do dbt e regra de pendência por mês | 3 | Validada; mês adulterado foi barrado |
| [0017](0017-dimensoes-do-periodo-e-od-mensal.md) | Dimensões do período para o histograma e origem-destino mensal | 4 | Validada |
| [0018](0018-identidade-de-leitura-do-power-bi.md) | Identidade somente leitura do Power BI | 4 | Concluída em 09/11/2026, sem pendência |
| [0019](0019-relatorio-pagina-unica-com-raias.md) | Relatório do Power BI em página única com raias | 4 | Aplicada; publicada no Service em 07/11/2026 |
| [0020](0020-zonas-por-filtro-semantico.md) | Zonas da previsão por filtro semântico, e não por "top N por volume" | 5 | Aplicada, com medição |
| [0021](0021-lags-a-partir-do-corte.md) | Defasagens medidas a partir do corte da previsão, e não da hora-alvo | 5 | Aplicada; dois testes contra vazamento |
| [0022](0022-codigo-de-ml-no-include-do-airflow.md) | Código de ML em `airflow/include/ml/`, e não em `ml/` na raiz | 5 | Aplicada |
| [0023](0023-textos-do-relatorio-por-medida.md) | Textos do relatório gerados por medida, com períodos por regra | 5 | Aplicada |
| [0024](0024-agente-sem-dependencia-do-airflow.md) | O agente não depende do Airflow e recebe todo I/O de fora | 6 | Aplicada; emenda de 08/12/2026 |
| [0025](0025-dicionario-de-dados-incompleto.md) | Coluna que a tabela tem e o dicionário não documenta | 6 | Aceita e aplicada em 10/12/2026 |
| [0026](0026-app-publico-em-modo-demonstracao.md) | O app vai ao ar em modo demonstração, com respostas gravadas | 6 | No ar desde 10/12/2026; publica da `main` desde 14/12/2026 |
| [0027](0027-gate-de-dominio-em-multipla-escolha.md) | O gate de domínio passa a ser de múltipla escolha | 6 | Aplicada já na Fase 6 |
| [0028](0028-ci-sem-nuvem-no-github-actions.md) | O CI roda sem nuvem, e o que fica de fora está escrito | 7 | Aplicada em 14/12/2026; premissa do slim CI corrigida em 15/12 |
| [0029](0029-slim-ci-com-estado-versionado.md) | O slim CI compara contra um estado versionado no Git, e não constrói nada | 7 | Aplicada em 15/12/2026 |

## Por onde começar, se você tem 5 minutos

As quatro que mais explicam o projeto: a [0002](0002-iceberg-silver-gold.md), porque o formato de
tabela decide o que dá para fazer depois; a [0014](0014-estrategia-incremental-silver.md), que é a
resposta a uma limitação real do dbt-athena com Iceberg; a
[0025](0025-dicionario-de-dados-incompleto.md), que mostra o que acontece quando o dado contraria a
documentação oficial; e a [0026](0026-app-publico-em-modo-demonstracao.md), que resolve publicar uma
demonstração de IA sem pôr credencial nenhuma num servidor público.

A tabela da Seção 14 da [spec](../PROJECT_SPEC.md) tem a mesma lista, do ponto de vista do
planejamento.
