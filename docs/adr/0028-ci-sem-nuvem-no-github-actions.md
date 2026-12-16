# ADR 0028: O CI roda sem nuvem, e o que fica de fora está escrito

- **Status:** Decidido e aplicado em 14/12/2026 (Fase 7). Arquivos: `.github/workflows/ci.yml` e `ruff.toml`
- **Emenda de 15/12/2026:** a premissa deste ADR sobre o slim CI **estava errada**. Ele dizia que
  `state:modified` dependia de publicar o manifesto no S3 e de leitura por OIDC. Não depende: `dbt parse`
  e `dbt ls` não conectam em banco, então o estado de referência pode ser um arquivo versionado no Git.
  O slim CI entrou no mesmo dia pelo [ADR 0029](0029-slim-ci-com-estado-versionado.md), com custo zero
- **Data:** 14/12/2026
- **Fase:** 7
- **Relacionado:** [ADR 0024](0024-agente-sem-dependencia-do-airflow.md) (todo I/O entra por parâmetro,
  que é o que torna a suíte testável sem nuvem), [ADR 0026](0026-app-publico-em-modo-demonstracao.md)
  (credencial em servidor público), spec Seção 12 (Fase 7)
- **Não decide:** nada sobre o slim CI do dbt com `state:modified` e `--defer`, que depende de uma
  peça que ainda não existe (ver Consequências)

## Contexto

Até hoje o repositório não tinha CI. O cabeçalho do `scripts/testar.sh` dizia isso com todas as
letras: *"Não há CI neste repositório (sem `.github/workflows`), então esta é a cancela completa."*
A cancela funcionava, e ela dependia de uma pessoa lembrar de abaixá-la.

Três buracos vinham disso:

1. **A suíte só rodava quando alguém rodava.** Nada impedia um PR com teste vermelho de entrar na
   `main`. Na Fase 6 isso já cobrou o preço: o app público quebrou com `AttributeError` depois de um
   push, e quem descobriu foi o navegador.
2. **Nenhuma das duas máquinas via a suíte inteira.** O `astro dev pytest` copia só `airflow/`, então
   os testes de contrato, que precisam de `app/` e de `scripts/`, **pulam** no contêiner. E a metade
   do Mac roda só os 11 arquivos da Fase 6, porque os testes de ingestão pedem bibliotecas que o Mac
   não tem.
3. **Teste que pula sussurra.** O próprio `testar.sh` nasceu para resolver isso conciliando as duas
   pontas, o que é uma conferência que depende de duas máquinas ligadas e de um script na mão.

A pergunta que abriu a decisão foi: o que, da suíte, consegue rodar numa máquina limpa, sem sessão
SSO, sem credencial da AWS e sem Docker?

**A resposta, medida em 14/12/2026: quase tudo.** Nenhum teste do projeto fala com a AWS. O
`test_llm_athena.py` diz isso na primeira linha, e o padrão se repete na suíte inteira: o dublê
(`ClienteFalso`) imita as chamadas do boto3. Numa máquina limpa, com seis pacotes instalados,
**388 testes passam em menos de 5 segundos**, nos dois Pythons que o projeto usa (3.13 do Mac e do
dbt, 3.14 do contêiner). Isso é mérito do [ADR 0024](0024-agente-sem-dependencia-do-airflow.md), que
exigiu que todo I/O entrasse por parâmetro: código que não abre conexão sozinho é código que testa
em qualquer lugar.

Sobram **4 testes**, os de `airflow/tests/dags/`, que carregam o `DagBag`. Eles exigem Airflow,
Cosmos e o projeto dbt montado, porque o Cosmos usa `LoadMode.DBT_LS`, ou seja, roda `dbt ls` no
momento de montar a DAG.

## Decisão

**O CI roda no GitHub Actions, em quatro jobs, e nenhum deles recebe credencial de nuvem.**

| job | o que faz | por que ele existe |
|---|---|---|
| `suite` | a suíte menos `tests/dags/`, em Python 3.13 **e** 3.14 | é a cancela que faltava, e cobre mais do que qualquer uma das duas máquinas sozinha |
| `dags-sintaxe` | `compileall` nos arquivos de DAG | pega erro de sintaxe de graça, e deixa claro que não prova importação |
| `lint` | `ruff check .` | forma: import que sobrou, nome ambíguo |
| `dbt` | `dbt deps` + `dbt parse`, com `AWS_PROFILE` falso de propósito | prova que o projeto dbt ainda é um projeto válido, sem conectar no Athena |

Quatro regras que valem mais que os jobs:

1. **Credencial de nuvem não entra no CI enquanto não for necessária.** Hoje não é. O `AWS_PROFILE`
   falso no job do dbt não é descuido: é guarda. Se um dia alguém puser uma chamada de verdade ali,
   o job quebra e a pessoa descobre antes de a chave existir.
2. **O que o CI não cobre fica escrito no topo do `ci.yml`**, não num canto da documentação: as DAGs
   de verdade e o dado de produção. Verde que parece dizer mais do que diz é pior que vermelho.
3. **Regras de lint são as padrão do ruff**, e a versão dele é fixada. Conjunto grande de regras vira
   `noqa` espalhado, e aí o lint não significa nada.
4. **`ruff format` está fora.** Este repositório é material de estudo: comentário longo, tabela em
   comentário e alinhamento em coluna são conteúdo. Formatador reescreve isso sem ler.

As 13 reclamações do primeiro lint foram resolvidas assim: 3 imports que sobraram, apagados; 9
variáveis `l` em compreensão, renomeadas para `linha` (um `l` sozinho se confunde com `1` e com `I`);
e 1 import fora do topo em `app/agente_streamlit.py`, que **continua lá** porque os
`sys.path.insert` precisam vir antes, com `# noqa: E402` ao lado, igual aos outros imports do
arquivo. A suíte foi rodada depois de cada mudança: 388 verdes.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Rodar tudo no contêiner do Astro dentro do CI** | Resolveria os 4 testes de DAG e custaria minutos de build de imagem por PR, para cobrir 1% da suíte. E duplicaria no CI a montagem que o `testar.sh` já faz local |
| **Dar credencial à CI agora, por OIDC** | Não é preciso para nada do que roda hoje. Credencial que existe é credencial que pode vazar, e o momento de criá-la é quando o slim CI entrar |
| **Slim CI completo agora (`state:modified` + `--defer`)** | Depende do manifesto da **produção**, que hoje nasce e morre dentro do contêiner do Airflow (`dbt/target/` está no `.gitignore`). Falta publicá-lo no S3 ao fim do run de prod, que é a mesma história da permissão de escrita que mordeu no resumo mensal da Fase 6 |
| **Rodar `dbt build` no CI a cada PR** | Varredura paga no Athena por pull request, com o modo de falha mais chato possível: o PR fica vermelho por causa de dado, não de código |
| **`ruff format` no CI** | Reescreveria o repositório inteiro no primeiro PR, e o que ele reescreveria é justamente o material de estudo |
| **`sqlfluff` para o SQL** | Dialeto Athena dá trabalho desproporcional, e quem já confere a forma do SQL é o `dbt parse` |
| **`pre-commit` no lugar do CI** | Roda na máquina de quem instalou. Quem não instalou continua empurrando PR quebrado, e ninguém fica sabendo |

## Consequências

- **A conferência deixa de depender de memória.** Todo PR para a `main` responde sozinho se os 388
  testes passam, nos dois Pythons.
- **O CI cobre mais que as duas máquinas juntas.** O runner faz checkout do repositório inteiro,
  então os testes de contrato que pulam no contêiner rodam nele. O `testar.sh` continua sendo a
  cancela local completa, porque só ele roda a regra dentro do Python 3.14 do contêiner.
- **Quatro testes ficam fora, e isso está escrito em três lugares** (aqui, no `ci.yml` e no
  `testar.sh`): os de `tests/dags/`.
- **Versão de pacote aparece em dois lugares**: no `airflow/requirements.txt` e no `ci.yml`. É dívida
  assumida: um terceiro arquivo de requisitos para o CI resolveria a duplicação e criaria outra
  pergunta ("qual arquivo é a verdade?"). Se a divergência aparecer, o conserto é unificar.
- **Custo zero.** Repositório público usa runner padrão sem cobrança (não verificado na doc oficial
  na data desta decisão).
- ~~**O próximo passo tem nome e preço:** publicar o `manifest.json` da produção no S3, dar leitura ao
  CI por OIDC e então ligar o slim CI.~~ **Corrigido em 15/12/2026:** nada disso era preciso. O slim CI
  entrou com um manifesto versionado em `dbt/estado/`, sem S3, sem OIDC e sem tocar na DAG
  ([ADR 0029](0029-slim-ci-com-estado-versionado.md)). O que continua recusado, e aí sim com preço, é
  **construir** model no CI.
