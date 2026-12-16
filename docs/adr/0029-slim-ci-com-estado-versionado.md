# ADR 0029: O slim CI compara contra um estado versionado no Git, e não constrói nada

- **Status:** Decidido por ele e aplicado em 15/12/2026 (Fase 7). Arquivos: `dbt/estado/manifest.json`,
  `dbt/estado/README.md` e o último passo do job `dbt` em `.github/workflows/ci.yml`
- **Data:** 15/12/2026
- **Fase:** 7
- **Relacionado:** [ADR 0028](0028-ci-sem-nuvem-no-github-actions.md) (o CI sem nuvem, cuja premissa
  sobre o slim CI este ADR corrige), [ADR 0016](0016-registro-de-construcao-do-dbt.md) (registro de
  construção), spec Seção 12 (Fase 7 pede slim CI com `state:modified` e `--defer`)
- **Não decide:** construir model no CI. Isso continua recusado, e o motivo está nas Alternativas

## Contexto

A spec pede slim CI na Fase 7, e o [ADR 0028](0028-ci-sem-nuvem-no-github-actions.md), escrito em
14/12/2026, deixou isso como "próximo passo, com preço": ele afirmava que o slim CI dependia de
publicar o `manifest.json` da produção no S3, de um papel de leitura por OIDC e de mexer na DAG.

**Essa premissa estava errada, e a medição de 15/12/2026 derrubou ela.** Dois comandos, rodados no Mac
com `AWS_PROFILE=perfil-falso`:

| comando | resultado |
|---|---|
| `dbt parse --target prod` | gera o manifesto inteiro, 18 models, schemas `silver` e `gold` |
| `dbt ls --select state:modified --state <pasta>` | sem mudança: `No nodes selected`. Com uma linha acrescentada ao `dim_mes.sql`: o model e os 3 testes que dependem dele |

Nenhum dos dois conecta em banco. `parse` e `ls` são comandos de **leitura de arquivo**: eles resolvem
`ref()` e `source()` lendo o projeto, não o catálogo. O `--target prod` escolhe nome de schema, não
sessão.

Ou seja: o que faltava para o slim CI não era nuvem, era **ter com o que comparar**.

## Decisão

**O estado de referência é um `manifest.json` versionado no Git, em `dbt/estado/`, e o CI usa esse
estado para dizer o que o PR muda, sem construir nada.**

O passo que entrou no job `dbt`:

```bash
dbt ls --quiet --select state:modified --state estado --target prod --output name
```

A saída vai para o `$GITHUB_STEP_SUMMARY`, que é a página que o GitHub mostra ao lado do PR. Quem
revisa lê "este PR mexe nestes 7 nós" sem abrir log nenhum. `--quiet` existe porque, sem ele, as
linhas de log do dbt entrariam na lista como se fossem models.

Três regras:

1. **O estado é atualizado no mesmo PR que muda o projeto dbt.** É a única hora em que isso não é
   trabalho extra, porque é a hora em que a pessoa já está olhando para aquilo.
2. **A instrução de atualizar mora junto do arquivo**, no `dbt/estado/README.md`, não só neste ADR.
3. **O manifesto é conferido antes de entrar:** nenhum ID de conta, nenhum nome de perfil, nenhum
   bucket. Conferido em 15/12/2026. O repositório é público.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Slim CI completo: `dbt build --select state:modified+ --defer`** | É o único que prova que o SQL roda, e cobra por isso: varredura paga no Athena a cada PR, mais papel por OIDC e escrita num schema de dev. Num projeto onde só uma pessoa abre PR, é custo recorrente para um problema que ainda não existe. Fica como caminho aberto, não como decisão tomada |
| **Publicar o manifesto da produção no S3 (o plano do ADR 0028)** | Resolveria o mesmo problema com três peças novas: mudança na DAG, permissão de escrita no IAM e leitura por OIDC no CI. A medição mostrou que nada disso é necessário para comparar definições |
| **Commitar o `dbt/target/` inteiro** | Traz `run_results`, `catalog` e SQL compilado, muda a cada execução e sujaria todo diff. O estado precisa de um arquivo só |
| **Guardar o estado como artefato de execução do CI** | Artefato expira (90 dias no padrão) e não existe no primeiro PR depois da expiração. Estado que some é estado que mente no pior dia |
| **Não ter estado e usar só `dbt parse`** | É o que já existia desde ontem. Pega projeto inconsistente e não diz alcance nenhum: um PR que troca a regra de um model parece igual a um que corrige um comentário |

## Consequências

- **O PR passa a dizer o alcance da mudança**, com os testes dependentes junto, e isso aparece na
  página do PR, não escondido no log.
- **Custo zero e credencial nenhuma.** O job do dbt continua rodando com `AWS_PROFILE` falso de
  propósito, que é a guarda contra alguém pôr chamada de verdade ali sem perceber.
- **1,2 MB no repositório por fotografia.** Atualização de estado aparece como diff grande, e isso é
  esperado. Quem lê o PR olha o resto.
- **O estado envelhece calado.** Se ninguém atualizar, o CI segue verde e responde sobre um passado.
  Não quebra nada e informa errado, que é o tipo de falha mais difícil de notar. Mitigação: a regra 1,
  escrita no README da pasta.
- **A Fase 7 cumpre o que a spec pede com `state:modified`.** O `--defer`, que a spec cita no mesmo
  item, só faz sentido quando houver construção no CI, e isso está recusado aqui com motivo.
- **O ADR 0028 fica com uma premissa corrigida**, e isso está anotado lá, no Status.
