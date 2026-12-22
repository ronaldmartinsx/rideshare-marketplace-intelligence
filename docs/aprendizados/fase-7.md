# Fase 7: Acabamento de portfólio — registro de aprendizado

- **Período:** 13/12/2026 (commit `34861f5`) a 21/12/2026
- **Objetivo:** o projeto se explica sozinho para um recrutador em 2 minutos (spec, Seção 12)
- **Entregas previstas:** CI completo, slim CI do dbt, lint, ADRs revisados e o README
- **Situação:** **FECHADA em 21/12/2026**, com gate 19/20. Tudo o que a spec pede na fase entregue:
  CI, slim CI, lint, ADRs revisados e o README

---

## 1. O que foi construído, em 14/12/2026

| peça | arquivo | quem escreveu |
|---|---|---|
| CI com quatro jobs | `.github/workflows/ci.yml` | Claude, a pedido dele ("faz tudo o que conseguir sem mim") |
| Configuração do lint | `ruff.toml` | Claude |
| Correção dos 13 achados do lint | 8 arquivos de `airflow/` e `app/` | Claude |
| Índice dos ADRs | `docs/adr/README.md` | Claude |
| ADR 0028 (CI sem nuvem) | `docs/adr/0028-ci-sem-nuvem-no-github-actions.md` | Claude |
| Slim CI por estado versionado | `dbt/estado/` e o último passo do job `dbt` | escolha dele entre 3 opções, código do Claude |
| ADR 0029 (slim CI) | `docs/adr/0029-slim-ci-com-estado-versionado.md` | Claude |
| Validação da fase, com a conferência previsão × realizado | `docs/validacao/fase-7.md` | Claude, com o login dele |
| Emenda do ADR 0026 (o app publica da `main`) | ADR 0026 e `CLAUDE.md` | Claude |
| README da raiz | `README.md` | **Claude**, por decisão dele em 15/12/2026: a spec marcava ✍️ dele, e ele trocou por falta de tempo. Ele revisa |
| Diagramas em Mermaid, técnico e de negócio | `docs/diagramas/` | Claude, seguindo o padrão do `ecommerce-databricks` dele |

---

## 2. O que aprendi, por tecnologia

**CI/CD.** CI é a máquina que não é a sua reconstruindo e testando a cada mudança; CD é ela publicando
quando o teste passa. A analogia que ficou: vistoria automática no pátio, e o carro aprovado voltando
para a rua sozinho. O projeto já tinha CD sem chamar assim, porque o app público se reconstrói a cada
merge na `main`.

**Runner.** Máquina temporária, que nasce vazia a cada execução e morre no fim. É isso que muda a
pergunta de "tenho credencial?" para "o que precisa ser instalado?".

**A descoberta da fase, e ela é sobre o código antigo, não sobre o CI.** Nenhum teste do projeto fala
com a AWS: todos usam dublê. Por isso **388 testes rodam numa máquina limpa, em menos de 5 segundos,
sem credencial nenhuma**. Isso não foi sorte, foi o [ADR 0024](../adr/0024-agente-sem-dependencia-do-airflow.md)
cobrando que todo I/O entrasse por parâmetro. Decisão de desenho de duas fases atrás é o que tornou o
CI barato hoje.

**Lint.** Confere forma, não resultado. O primeiro `ruff check` devolveu 13 achados num repositório de
7 fases, o que é pouco. Nove eram a mesma coisa: variável `l` em compreensão, que se confunde com `1`
e com `I`.

**`dbt parse`.** Lê o projeto inteiro e resolve `ref()` e `source()` sem conectar no banco. Provado com
`AWS_PROFILE=perfil-que-nao-existe-de-proposito`, que ficou no `ci.yml` como guarda.

**Slim CI, e a premissa que eu errei.** Eu escrevi no ADR 0028 que `state:modified` dependia de publicar
o manifesto no S3 e de credencial por OIDC. Não dependia: `dbt ls` é comando de leitura de arquivo, igual
ao `parse`, e o que faltava era só **ter com o que comparar**. Medido em 15/12/2026 com perfil falso: sem
mudança, `No nodes selected`; com uma linha a mais no `dim_mes.sql`, o model e os 3 testes dependentes.
O estado virou um arquivo versionado em `dbt/estado/`, e o slim CI custa zero. **Lição:** antes de
escrever que uma coisa precisa de infraestrutura, rodar o comando.

---

## 3. Erros e surpresas

**O 303 que parecia muro de login.** Ao conferir o app público com `curl`, veio `HTTP 303` apontando
para a página de autenticação, e eu concluí que o app estava fechado. Estava aberto: o endereço
`/-/auth/app` entrega um cookie de sessão anônima e devolve a pessoa para o app, e o `curl` sem cookie
jar ficava girando nesse vaivém. Ele conferiu no navegador anônimo em dois minutos e desmentiu a
conclusão. **Lição:** ferramenta de linha de comando que não guarda cookie não é navegador, e o
`curl` só alcança a casca de um app Streamlit, porque o conteúdo vem por websocket.

**Contei 4 arquivos dependendo do Airflow; eram 2.** O `grep` casou com a palavra "airflow" dentro dos
testes que provam o contrário, que é o agente e o app **não** importarem Airflow (guarda do ADR 0024).
**Lição:** contar ocorrência de palavra não é contar dependência; quem diz isso é a linha de `import`.

**`No module named 'include'`.** A suíte não rodava fora do contêiner até eu achar o `PYTHONPATH=.` no
`scripts/testar.sh`. O contêiner tem `/usr/local/airflow` no caminho por construção; a máquina limpa
não tem, e é por isso que o `ci.yml` repete essa mesma linha.

**`botocore` faltando no Python 3.14.** Os testes de ingestão importam `botocore.exceptions` para
imitar erro da AWS. No Mac isso passava por carona de pacote instalado globalmente; num ambiente
isolado, não. Virou dependência declarada no CI. **É a mesma lição do PyYAML na Fase 6: quem importa,
declara.**

---

## 4. Decisões tomadas

| ADR | Decisão |
|---|---|
| [0028](../adr/0028-ci-sem-nuvem-no-github-actions.md) | O CI roda sem credencial de nuvem; 4 testes de DAG ficam fora, e isso está escrito no próprio workflow |
| [0026](../adr/0026-app-publico-em-modo-demonstracao.md), emenda de 14/12/2026 | O app público passa a ser publicado da `main`, porque o merge do PR #7 apagou a `fase-6-llm` e derrubou o app |

Revisão dos ADRs antigos, no mesmo dia: o 0018 anunciava pendência resolvida em 09/11/2026, o 0019
parava em "decidido" sem registrar que foi aplicado, o 0010 negava a publicação em três lugares do
corpo sem aviso no topo, e a tabela da Seção 14 da spec parava no 0019.

---

## 4.1 A conferência que fechou uma pendência da Fase 6

Em 15/12/2026, com o perfil `rideshare-agente`, cinco consultas agregadas (US$ 0,000067 no total)
fecharam a comparação que a Fase 6 deixou marcada como não verificada: a previsão de outubro/2026
ficou **2,43% abaixo** do realizado, agora medida pelas mesmas chaves nos dois lados. Detalhe,
SQL e as duas armadilhas achadas no caminho estão em [docs/validacao/fase-7.md](../validacao/fase-7.md).

As duas armadilhas valem repetir aqui, porque mordem quem consultar essas tabelas depois:

1. **`ml_forecast_demanda` guarda duas execuções de produção** para outubro, idênticas no total.
   Somar sem filtrar `execucao` devolve o dobro, 44.312.898. Aconteceu comigo na primeira consulta.
2. **7.049 dos 194.928 pares hora × zona não têm linha no fato**, porque não houve corrida. A soma
   honesta usa `coalesce(corridas, 0)`; com `JOIN` em vez de `LEFT JOIN`, o modelo parece melhor.

**A base hoje:** 34 meses (2024-01 a 2026-10) e **694.857.500** corridas. O README ainda anuncia os
"672 milhões" da foto da Fase 4.

---

## 5. Pendências: como elas fecharam

| # | pendência | desfecho |
|---|---|---|
| 1 | **Empurrar a branch** e ver o CI rodar | **FEITO em 15/12/2026**: verde nos 5 jobs na estreia (`f12d2b3`), e verde sem nenhuma anotação depois de trocar as actions para Node 24 (`e2eda42`). 388 testes passaram no runner, em 3.13 e 3.14 |
| 2 | **Slim CI do dbt** | **FEITO em 15/12/2026** ([ADR 0029](../adr/0029-slim-ci-com-estado-versionado.md)): ele escolheu o estado versionado no Git, sem S3, sem OIDC e sem custo. A premissa do ADR 0028 estava errada, e a medição derrubou ela |
| 3 | **README da raiz** | **ESCRITO em 15/12/2026** pelo Claude, a pedido dele, e **REVISADO E APROVADO por ele em 21/12/2026**. A spec marcava ✍️ dele; a troca está registrada aqui e no `CLAUDE.md` |
| 6 | **Acabamento dos diagramas** e os PNG | **FEITO em 15/12/2026**: os `.excalidraw` passaram a ser gerados por `scripts/diagramas/gerar.py`, com saída determinística, e os PNG entraram no README |
| 7 | **Carrossel do LinkedIn** | **APROVADO por ele em 21/12/2026** e empurrado no mesmo dia para o `bancada-design-system` (`cc5cc79..0149d02`, repositório privado). Publicação no LinkedIn é passo dele |
| 5 | **Gate de domínio da Fase 7** | **PASSOU em 21/12/2026, 19 de 20.** Resultado e a correção da única errada em [gate-fase-7-resultado.md](../guias/gate-fase-7-resultado.md) |
| 4 | Rodada LACRADA refeita depois do ADR 0025 | **ENCERRADA em 21/12/2026 por decisão dele: não será refeita.** O 9/9 do agente fica medido com o dicionário incompleto, marcado como não verificado em definitivo na Seção 16.5 da [validação da Fase 6](../validacao/fase-6.md), e o README já anuncia o número com essa ressalva. Com a fase fechada, refazer gastaria para mudar um número que não decide mais nada |

---

## 6. O gate, e o que a única errada mostrou

**19 de 20**, respondido na página clicável em 21/12/2026. As quatro questões do slim CI saíram inteiras,
inclusive a que cobrava a premissa que o ADR 0028 errou, e as três da medição de outubro também, com as
duas armadilhas da tabela.

A errada foi a 20, sobre o bloco `concurrency` do workflow. Ele leu a palavra como **trava global do
repositório** ("dois pull requests nunca rodam ao mesmo tempo"), quando o `group: ci-${{ github.ref }}`
agrupa **por branch**: quem disputa com quem, aqui, é ele com ele mesmo. A correção separou as duas
linhas, que é o que faltava: `group` decide quem disputa, `cancel-in-progress` decide o que acontece com
o perdedor. O comportamento que ele descreveu sai de um `group` com texto fixo, e seria pull request
esperando pull request.

**Dois defeitos do molde do gate apareceram ao gerar este**, e os dois só podiam aparecer na segunda fase
a usar o molde: a chave do `localStorage` estava escrita à mão como `gate-fase-6-respostas` (as respostas
da Fase 6 apareceriam marcadas na página da Fase 7, porque as duas têm 20 questões), e a etiqueta
`claude:search` descrevia os assuntos da Fase 6 em qualquer fase gerada. Corrigidos no
`scripts/gate/molde.html`, que agora usa o `__FASE__` nos dois lugares. **Lição:** molde só prova que é
molde na segunda vez que é usado.
