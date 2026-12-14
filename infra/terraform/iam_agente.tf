# Identidade de leitura do agente NL2SQL (Fase 6; spec 1 "a) Agente NL2SQL sobre a Gold")
#   usuário do Identity Center --atribuição--> permission set RideshareAgenteGold --> política abaixo
#
# Esta é a CAMADA 1 do guardrail: o que o sistema PODE fazer, independente do que o modelo decida.
# Pedido no prompt ("por favor, só SELECT") não é guardrail; é torcida. Aqui a permissão de escrever
# e a de ver os outros bancos simplesmente não existem.
#
# Por que uma identidade separada da do Power BI (RideshareLeituraGold, iam_powerbi.tf), mesmo as duas
# sendo "somente leitura da Gold" (decidido em 25/11/2026):
#   - o Power BI é dirigido por uma pessoa; o agente executa SQL escrito por um modelo. Identidades
#     separadas deixam o rastro do CloudTrail dizer QUEM consultou sem ambiguidade;
#   - cada uma está presa ao seu próprio workgroup, então o teto de bytes de uma não protege a outra;
#   - revogar o agente (tirar a atribuição) não pode derrubar o relatório, e vice-versa.
#
# O contêiner do Airflow NÃO usa esta identidade: a DAG llm_monthly_summary roda um SQL fixo, escrito
# e revisado no repositório, então ela segue com a identidade que o Airflow já tem (iam_airflow.tf).
# O guardrail de identidade existe por causa do componente não determinístico, que vive só no agente.
#
# Os data sources do Identity Center e os locals (sso_instancia, conta_id, regiao) vêm de
# iam_powerbi.tf e contexto.tf: o Terraform junta todos os .tf da pasta num só grafo.

# ---------- Permission set: o molde do papel do agente ----------
resource "aws_ssoadmin_permission_set" "agente_gold" {
  name         = "RideshareAgenteGold"
  description  = "Somente leitura da Gold pelo workgroup rideshare-agente (agente NL2SQL, Fase 6)."
  instance_arn = local.sso_instancia

  # 1 hora, contra as 8 horas do Power BI: a sessão do agente é de uso pontual (abro o Streamlit,
  # pergunto, fecho). Menos tempo de credencial válida na máquina é menos superfície exposta.
  session_duration = "PT1H"
}

resource "aws_ssoadmin_permission_set_inline_policy" "agente_gold" {
  instance_arn       = local.sso_instancia
  permission_set_arn = aws_ssoadmin_permission_set.agente_gold.arn

  inline_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # ---------- Bucket do lake: só a Gold, só leitura ----------
      {
        Sid      = "LakeLocalizarBucket"
        Effect   = "Allow"
        Action   = ["s3:GetBucketLocation"]
        Resource = [aws_s3_bucket.datalake.arn]
      },
      {
        # Listar o bucket, mas só debaixo de gold/: a Bronze e a Silver nem aparecem para o agente
        Sid       = "LakeListarSoAGold"
        Effect    = "Allow"
        Action    = ["s3:ListBucket"]
        Resource  = [aws_s3_bucket.datalake.arn]
        Condition = { StringLike = { "s3:prefix" = ["gold/*"] } }
      },
      {
        Sid      = "GoldLer"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = ["${aws_s3_bucket.datalake.arn}/gold/*"]
      },

      # ---------- Bucket de resultados: a única escrita permitida, e só em agente/ ----------
      # O Athena grava o CSV do resultado com a credencial de quem consulta. Sem isto, toda
      # consulta falha; com isto limitado ao prefixo, o agente não alcança os resultados do BI.
      {
        Sid      = "ResultadosListarBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"]
        Resource = [aws_s3_bucket.athena_results.arn]
      },
      {
        Sid      = "ResultadosAgenteLerEGravar"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"]
        Resource = ["${aws_s3_bucket.athena_results.arn}/agente/*"]
      },

      # ---------- Athena: só pelo workgroup do agente ----------
      # Sem GetQueryResultsStream (coisa do driver ODBC) e sem as ações de listar catálogo que o
      # navegador do Power BI precisa: o agente recebe o schema pronto no prompt (contexto
      # estruturado), não sai explorando o catálogo.
      {
        Sid    = "AthenaConsultasNoWorkgroupAgente"
        Effect = "Allow"
        Action = [
          "athena:StartQueryExecution",
          "athena:GetQueryExecution",
          "athena:GetQueryResults",
          "athena:StopQueryExecution",
          "athena:GetWorkGroup",
        ]
        Resource = [aws_athena_workgroup.agente.arn]
      },

      # ---------- Glue: só o banco gold, só leitura ----------
      # Ler uma tabela exige permissão nos 3 níveis: catálogo, banco e tabela.
      # O banco está fixo em "gold": SQL que cite silver ou bronze é negado pela AWS, mesmo que
      # passe pelo validador do sqlglot. É a defesa em camadas na prática.
      {
        Sid    = "GlueLerAGold"
        Effect = "Allow"
        Action = [
          "glue:GetDatabase",
          "glue:GetTable",
          "glue:GetTables",
          "glue:GetPartition",
          "glue:GetPartitions",
          "glue:BatchGetPartition",
        ]
        Resource = [
          local.glue_catalogo,
          "arn:aws:glue:${local.regiao}:${local.conta_id}:database/gold",
          "arn:aws:glue:${local.regiao}:${local.conta_id}:table/gold/*",
        ]
      },
    ]
  })
}

# ---------- Atribuição: quem (usuário) + o quê (permission set) + onde (esta conta) ----------
# Ao ser criada, o Identity Center gera na conta a role AWSReservedSSO_RideshareAgenteGold_...
resource "aws_ssoadmin_account_assignment" "agente" {
  instance_arn       = aws_ssoadmin_permission_set.agente_gold.instance_arn
  permission_set_arn = aws_ssoadmin_permission_set.agente_gold.arn

  principal_type = "USER"
  principal_id   = data.aws_identitystore_user.powerbi.user_id

  target_type = "AWS_ACCOUNT"
  target_id   = local.conta_id
}
