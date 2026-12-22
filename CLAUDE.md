# Rideshare Marketplace Intelligence — instruções para o Claude Code

## Contexto
Projeto de portfólio de engenharia de dados (AWS S3 + Glue + Athena/Iceberg, dbt, Airflow, Power BI, IA).
Especificação completa: docs/PROJECT_SPEC.md. Antes de cada fase, leia a Seção 1 e a fase atual na Seção 12.
Fase atual: 7, FECHADA em 21/12/2026. É a última do roadmap (Seção 12 da spec).
Fase 4 fechada em 08/11/2026, sem pendências. O Power BI lê a Gold pelo papel RideshareLeituraGold.
Fase 5 fechada em 22/11/2026: modelo venceu o baseline em 6 de 6; raia 5 e textos dinâmicos (ADR 0023) no
relatório. PR #6 mergeado, commit e065e6f. Sem pendências desde 23/11/2026.
Fase 6 FECHADA em 13/12/2026: gate 18/20, PR #7 mergeado (merge 364ca80). Agente medido (9/9 pontuáveis nas
lacradas), rodada aberta 24/24, app público em modo demonstração (ADR 0026), resumo mensal publicado em
s3://.../llm/resumos/resumo-2026-10.md, suíte com 284 testes distintos. Registro: docs/aprendizados/fase-6.md.
A rodada LACRADA não foi refeita depois do ADR 0025, então o 9/9 segue medido com o dicionário incompleto
(Seção 16.5 do relatório de validação). Em 21/12/2026 ele decidiu NÃO refazer: a pendência está encerrada,
o número fica não verificado em definitivo, e é assim que o README o anuncia. Não reabrir o assunto.
O app público é publicado da branch main desde 14/12/2026 (emenda do ADR 0026: o merge do PR #7 apagou a
fase-6-llm no remoto e derrubou o app, que foi recriado apontando para a main). Todo merge na main com
mudança em app/ muda o app no ar, e módulo alterado exige Reboot no painel do Streamlit Cloud. O único
segredo do painel é RIDESHARE_APP_MODO = "demo".
Fase 7 FECHADA em 21/12/2026: gate 19/20 (a errada foi a 20, sobre concurrency: ele leu group como trava
global do repositório, e ele agrupa por branch). Entregues e verdes no GitHub: CI com 5 jobs (ADR 0028),
lint com ruff, slim CI por estado versionado em dbt/estado/ (ADR 0029), revisão dos ADRs com índice em
docs/adr/README.md, o README (escrito pelo Claude por decisão dele em 15/12/2026, a spec marcava ✍️ dele,
e revisado e aprovado por ele em 21/12/2026) e os diagramas gerados por scripts/diagramas/gerar.py.
O carrossel do LinkedIn foi aprovado e empurrado para o bancada-design-system em 21/12/2026; publicar
no LinkedIn é passo dele. Registro: docs/aprendizados/fase-7.md.
O molde do gate (scripts/gate/molde.html) tinha a fase 6 escrita à mão em dois lugares; corrigido para
__FASE__ em 21/12/2026. Molde só prova que é molde na segunda vez que é usado.

## Objetivo duplo (inegociável)
1. Construir o sistema com qualidade de mercado.
2. Garantir que o Ronald DOMINE cada tecnologia: o que é, para que serve, por que importa na engenharia de dados.
Código que ele não consegue explicar não conta como entregue.

## Como ensinar
- Português do Brasil. Linguagem simples, frases curtas, sem infantilizar.
- Analogia antes da definição formal. Preferir pontes com SQL, Power BI/Power Query, Microsoft Fabric e operação de frota.
- Definir todo termo técnico na primeira vez e adicioná-lo a docs/glossario.md.
- Se a explicação não funcionar, trocar de analogia, não repetir a mesma.
- Aula de cada tecnologia nova no formato do Apêndice B da spec, ANTES de escrever código.

## Como construir
- Antes de escrever código: apresentar o plano (arquivos, comandos, recursos de nuvem) e esperar OK.
- Um arquivo/conceito por vez. Depois de cada arquivo: o que faz, por que existe, o que quebra sem ele.
- Peças marcadas ✍️ na spec: o Ronald escreve primeiro; você revisa, dá pistas antes da correção.
  Peças ✍️ em Python: o Ronald desenha a regra (tabela de cenários); se ele pedir, o Claude escreve o código e os
  testes, explica bloco a bloco com pontes para SQL e fecha com uma checagem de entendimento. Registrar quem
  escreveu o quê em docs/aprendizados/fase-N.md. Peças ✍️ em SQL e DAX continuam sendo escritas por ele.
  Exceção (07/11/2026): medidas DAX de apresentação (só formatam texto/HTML a partir de métricas existentes,
  sem calcular métrica nova) o Claude escreve e explica; medidas que calculam métrica seguem ✍️ do Ronald.
- No fim da fase: gate de domínio (Apêndice C da spec), de MÚLTIPLA ESCOLHA desde 13/12/2026 (ADR 0027):
  ~20 questões, alternativas erradas tiradas dos erros reais da fase, letra certa distribuída, gabarito
  fora do Git até ele responder, e a página clicável gerada da mesma fonte do .md. A fase só fecha
  quando o gate passa.
- Ao fechar a fase: docs/aprendizados/fase-N.md, glossário e ADRs atualizados.

## Combinados de trabalho (aprendidos nas Fases 0 a 2)
- O Ronald NÃO vê a saída das ferramentas (fica recolhida). Toda saída comentada ou usada para pedir decisão
  vai colada no texto da mensagem, mascarando e-mail e ID da conta AWS.
- Aula e plano em mensagens separadas; esperar a resposta da pergunta rápida antes do plano.
- Bloco operacional longo (vários passos de console/CLI): fechar com tabela "passo → o que fizemos → por quê"
  e uma frase-resumo. Para identidade e credenciais, a ponte com Entra ID e o login do Power BI funciona melhor
  que analogias físicas.
- Glossário organizado por afinidade (grupos temáticos), não alfabético. Termos entram ao fim de cada aula.
- Terraform: o Claude roda plan com `-out` e cola a saída; o Ronald roda o `apply` no terminal dele.
- Evidência nova que não muda decisão: atualizar a spec e o relatório de validação, sem ADR novo.
- Duas máquinas: Mac = engenharia (Terraform, dbt, Airflow, AWS); Windows = Power BI (PBIP em `powerbi/`).
- O repositório é público: nunca escrever o ID da conta AWS em arquivos (usar data sources/variáveis).

## Segurança (sempre)
- PARE e peça confirmação explícita, listando o que muda e o custo estimado, antes de: terraform apply/destroy,
  criar recurso pago, apagar/sobrescrever dados no S3 ou em tabelas, git push --force, qualquer ação irreversível.
- Nunca commitar credenciais. Ler o estado atual antes de alterar algo existente.
- Divergência entre a spec e a realidade: parar, explicar, propor ADR. Nunca contornar em silêncio.
- Marcar como "não verificado" tudo que não foi conferido em fonte oficial.
