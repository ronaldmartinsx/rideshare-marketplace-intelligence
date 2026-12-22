# Rideshare Marketplace Intelligence

Lakehouse na AWS com **695 milhões de corridas** de Uber e Lyft em Nova York, de janeiro de 2024 a
outubro de 2026. Em cima dele: um painel no Power BI, um agente que responde pergunta em português e
uma previsão de demanda que já foi conferida contra o mês seguinte.

Projeto de portfólio, feito do zero com Terraform, Airflow, dbt, Iceberg, LightGBM e CI. O
repositório tem a especificação, os 29 ADRs e o relatório de validação de cada fase.

## O que dá para abrir agora

| O quê | Link | O que você vê |
|---|---|---|
| **Painel no Power BI** | [abrir, sem login](https://app.powerbi.com/view?r=eyJrIjoiMmMwODgyYjUtNjYxOS00MjlkLTg3ZTctNGNlZTQ0MDU1ZjE1IiwidCI6IjJhNWJlYTI4LWFkNmItNDYxNi05ZjBkLWFmN2U5M2U5MDQyZCJ9) | uma página, cinco perguntas de negócio, textos que se escrevem a partir dos dados |
| **Agente de dados** | [abrir](https://agente-rideshare.streamlit.app) | pergunta em português, o SQL que ele escreveu, o custo e os bytes de cada resposta |
| **Vídeo da demonstração** | [assistir no LinkedIn](https://www.linkedin.com/posts/ronaldmartinsx_engenhariadedados-aws-powerbi-activity-7539359560881389568-sHjz) | o painel e o agente rodando, ponta a ponta, gravado em dezembro de 2026 |
| **Prints do painel** | [8 imagens](docs/img/relatorio/) | cada raia em detalhe, inclusive o que aparece ao passar o mouse |

A terceira entrega não tem link: todo mês uma DAG escreve um **resumo do mês em texto** e publica no
S3. O modelo só redige; os 24 números vêm de SQL e são conferidos antes de publicar
([como funciona](docs/validacao/fase-6.md), seção 18). O arquivo mora no S3, não no repositório.

O agente está em **modo demonstração**: quatro respostas reais, gravadas de uma execução de verdade.
Um endereço público com credencial de nuvem atrás é risco grande demais para um portfólio
([ADR 0026](docs/adr/0026-app-publico-em-modo-demonstracao.md)). A quarta resposta é uma **recusa**: a
pergunta é sobre corridas canceladas, e o dado da TLC não registra isso.

Clipe de 40 s do painel, gravado na Fase 4, que toca aqui mesmo sem sair do GitHub. A demonstração completa, com o agente respondendo, está no vídeo do LinkedIn, no link da tabela acima:

https://github.com/user-attachments/assets/57491ecf-722b-4c4d-a495-e67a7a7986be

## O problema

Nova York tem cerca de 20 milhões de corridas de aplicativo por mês. A prefeitura publica cada uma
delas em arquivo aberto, com origem, destino, duração, tarifa, repasse ao motorista e tempo de
espera. O que o arquivo não traz é a resposta para cinco perguntas:

- **onde falta carro**, por zona e por hora do dia, e não na média da cidade;
- **quanto sobra por corrida** depois do repasse, e para onde isso está indo ao longo dos meses;
- **o efeito do pedágio urbano de Manhattan**, cobrado desde janeiro de 2025, na demanda e no preço;
- **quem está ganhando terreno**, Uber ou Lyft, em cada recorte;
- **quantas corridas virão no mês que vem**, para dimensionar operação e campanha.

As cinco viraram as cinco raias do painel. A última virou um modelo de previsão.

## A arquitetura

![Arquitetura técnica](docs/diagramas/arquitetura_tecnica.png)

> A mesma arquitetura [contada para quem não é da área](docs/diagramas/arquitetura_negocio.png), e os
> arquivos editáveis, em [`docs/diagramas/`](docs/diagramas/). Os dois desenhos são **gerados por
> código** ([`scripts/diagramas/`](scripts/diagramas/)), com os ícones oficiais de cada ferramenta.

| Camada | Tecnologia | A decisão por trás |
|---|---|---|
| Armazenamento | S3, três camadas, formato Apache Iceberg | [Iceberg na Silver e na Gold](docs/adr/0002-iceberg-silver-gold.md) |
| Catálogo e consulta | AWS Glue e Athena | [por que AWS](docs/adr/0001-escolha-aws.md) |
| Ingestão | Airflow 3.3 local (Astro CLI), 2 DAGs | [Airflow local e a identidade dele na AWS](docs/adr/0008-airflow-local-e-credencial.md) |
| Bronze | Parquet imutável, versionado por hora de ingestão | [Bronze imutável, manifesto só de acréscimo](docs/adr/0003-bronze-imutavel-versionada.md) |
| Transformação | dbt 1.12 com dbt-athena | [append mais delete do mês, porque Iceberg não tem insert overwrite](docs/adr/0014-estrategia-incremental-silver.md) |
| Previsão | LightGBM, features por hora e zona | [defasagens medidas do corte, não da hora-alvo](docs/adr/0021-lags-a-partir-do-corte.md) |
| Painel | Power BI, projeto em texto (PBIP), papel somente leitura | [uma página com raias, no lugar de cinco páginas](docs/adr/0019-relatorio-pagina-unica-com-raias.md) |
| Agente | Claude via API, Streamlit, guardrail em 3 camadas | [o agente não depende do Airflow](docs/adr/0024-agente-sem-dependencia-do-airflow.md) |
| CI | GitHub Actions: 388 testes, lint, dbt | [CI sem nuvem](docs/adr/0028-ci-sem-nuvem-no-github-actions.md) |
| Infraestrutura | Terraform, estado no S3 | [estado remoto com trava nativa](docs/adr/0012-estado-terraform-s3.md) |

## Resultados medidos

Cada número abaixo tem data e relatório de validação, em [`docs/validacao/`](docs/validacao/).

| | Resultado | Como foi medido |
|---|---|---|
| **Previsão de demanda** | o modelo venceu o baseline sazonal nas **6 rodadas** oficiais: WAPE de **12,92%** contra **14,09%** | backtest com semente fixa, [validação da Fase 5](docs/validacao/fase-5.md) |
| **A previsão contra a realidade** | previu **22.156.449** corridas para outubro de 2026, com corte no fim de setembro; o mês fechou com **22.707.212** no mesmo recorte: **2,43% abaixo** | consulta juntando previsão e fato pelas mesmas chaves, [validação da Fase 7](docs/validacao/fase-7.md) |
| **Agente de dados** | **24 de 24** nas perguntas abertas e **9 de 9** nas lacradas, escritas antes e guardadas fora do repositório | [validação da Fase 6](docs/validacao/fase-6.md) |
| **Resumo mensal** | os **24 números** do texto conferidos contra a Gold antes de publicar; o modelo redige, o SQL calcula | [validação da Fase 6](docs/validacao/fase-6.md), seção 18 |
| **Qualidade dos dados** | **109 testes do dbt** na Silver e na Gold, com limites por mês, e registro de cada mês construído | [registro de construção](docs/adr/0016-registro-de-construcao-do-dbt.md) |
| **Qualidade do código** | **388 testes** rodando a cada pull request, em Python 3.13 e 3.14, sem nuvem e sem credencial | [validação da Fase 7](docs/validacao/fase-7.md) |
| **Custo** | build completo dos 32 meses: **US$ 0,59** no Athena; um mês novo: **US$ 0,02**; armazenamento: **US$ 2,30/mês** | medido em 28/10/2026, [Seção 11.4 da spec](docs/PROJECT_SPEC.md) |
| **Custo do agente** | cerca de **US$ 0,006** por pergunta, com cache de prefixo; o resumo mensal inteiro custou **US$ 0,034** | [validação da Fase 6](docs/validacao/fase-6.md) |

## As decisões

São **29 ADRs**, com índice navegável em [`docs/adr/`](docs/adr/README.md). Cada um traz contexto,
decisão, alternativas consideradas e consequências, e o que mudou depois entra como emenda, com data,
sem reescrever o original.

Quatro delas, se você tiver cinco minutos:

1. [**Iceberg na Silver e na Gold**](docs/adr/0002-iceberg-silver-gold.md). O formato de tabela
   decide o que dá para fazer depois: apagar e reconstruir um mês sem leitor nenhum ver a tabela pela
   metade.
2. [**append mais delete do mês**](docs/adr/0014-estrategia-incremental-silver.md). O dbt-athena não
   suporta `insert_overwrite` em Iceberg. Em vez de contornar em silêncio, a limitação virou decisão
   escrita, com idempotência validada.
3. [**Coluna que a tabela tem e o dicionário não documenta**](docs/adr/0025-dicionario-de-dados-incompleto.md).
   O que o agente sabe sobre uma tabela é o que está escrito no contrato dela. O que não está, ele
   preenche sozinho.
4. [**O app público não chama nada**](docs/adr/0026-app-publico-em-modo-demonstracao.md). Demonstração
   de IA sem credencial de vida longa num servidor de terceiro, com as respostas gravadas de execução
   real e a data na tela.

## Limitações

O que este projeto não faz, ou faz pela metade:

- **O painel no Power BI Service mostra uma foto dos dados.** Atualizar do Service exige um gateway
  on-premises com DSN de sistema, que não existe neste projeto. O relatório é publicado com os dados
  carregados e atualizado manualmente.
- **O agente público não consulta nada.** São quatro respostas gravadas, com a data na tela. A versão
  que pergunta de verdade roda na máquina, com credencial e teto de gasto por sessão.
- **A medição do agente nas perguntas lacradas foi feita com o dicionário incompleto.** O
  [ADR 0025](docs/adr/0025-dicionario-de-dados-incompleto.md) corrigiu o dicionário depois, e a rodada
  lacrada não foi refeita e não será: o 9 de 9 vale para o dicionário de antes.
- **A previsão cobre o recorte do modelo**, 262 zonas e as horas do mês, não a cidade inteira. Em
  outubro de 2026 ficaram **1.585 corridas** fora, em zonas desconhecidas.
- **O Airflow roda local**, pelo Astro CLI. Não há orquestrador gerenciado, e isso foi decisão de
  custo ([ADR 0008](docs/adr/0008-airflow-local-e-credencial.md)).
- **Os dados vão até outubro de 2026.** A TLC publica com alguns meses de atraso.
- **O CI não carrega as DAGs.** Quatro testes continuam rodando só dentro do contêiner, e isso está
  escrito no próprio workflow.

## Como rodar

Pré-requisitos: conta AWS com AWS SSO configurado, [Terraform](https://developer.hashicorp.com/terraform),
[Astro CLI](https://www.astronomer.io/docs/astro/cli/overview), [uv](https://docs.astral.sh/uv/) e
Docker. O Power BI exige Windows.

```bash
# 1. Infraestrutura (S3, Glue, Athena, IAM). Revise o plano antes de aplicar.
cd infra/terraform
terraform init
terraform plan -out=plano.tfplan
terraform apply plano.tfplan

# 2. Airflow local, com as DAGs de ingestão
cd ../../airflow
astro dev start

# 3. Transformação: Silver e Gold
cd ../dbt
aws sso login --profile rideshare-admin
uv run --frozen dbt build --target dev

# 4. Testes (contêiner e Mac, com a conciliação dos dois)
cd ..
./scripts/testar.sh

# 5. O agente, na versão que pergunta de verdade
aws sso login --profile rideshare-agente
./scripts/subir_app.sh
```

O passo 1 cria recursos cobrados. O orçamento da conta tem alerta em US$ 10/mês, e os workgroups do
Athena têm teto de bytes por consulta.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `infra/terraform/` | infraestrutura na AWS como código |
| `airflow/` | DAGs de ingestão, previsão e resumo mensal, contratos de schema e os testes |
| `dbt/` | models da Silver e da Gold, testes e o estado de referência do CI |
| `app/` | o agente em Streamlit, nas versões local e de demonstração |
| `scripts/` | subir o app, rodar a suíte, perguntar ao agente, gerar o gate |
| `powerbi/` | relatório em PBIP (modelo em TMDL, visuais em PBIR), mapa das zonas e o gerador da página |
| `docs/` | especificação, 29 ADRs, glossário, diagramas, validações e o registro de aprendizado por fase |

## Fontes de dados e licenças

| Fonte | Uso | Licença / termos |
|---|---|---|
| [NYC Taxi & Limousine Commission (TLC): Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), arquivos High Volume For-Hire Vehicle | corridas, de janeiro de 2024 em diante | dados abertos da cidade de Nova York |
| [Open-Meteo](https://open-meteo.com/), API histórica | clima horário de um ponto de Manhattan | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). **Weather data by [Open-Meteo.com](https://open-meteo.com/)**. Uso gratuito não comercial, conforme os [termos](https://open-meteo.com/en/terms) |

**O código deste repositório é [MIT](LICENSE).** A licença cobre o código, não os dados: cada fonte acima
mantém os seus próprios termos, e nenhum dado da TLC ou do Open-Meteo é redistribuído aqui.

## Por dentro

| O quê | Onde |
|---|---|
| Especificação completa, com o roteiro das sete fases | [`docs/PROJECT_SPEC.md`](docs/PROJECT_SPEC.md) |
| Registro de cada fase: o que foi construído e o que deu errado | [`docs/aprendizados/`](docs/aprendizados/) |
| Glossário, por afinidade, com uma analogia em cada termo | [`docs/glossario.md`](docs/glossario.md) |
| Diagramas e o código que os gera | [`docs/diagramas/`](docs/diagramas/) |
