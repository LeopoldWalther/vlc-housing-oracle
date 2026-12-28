# The text labeller (ADR 0005): a second task definition on the Silver cluster and image. The
# queue consumer (queue.tf) starts it after a Silver task ends with exit code 0, unless one runs,
# so at most one labeller runs at a time. Each run collects the message batches that have ended
# and submits the pending sale descriptions as one new batch; it never waits for a batch.
#
# The Claude API key is a SecureString in the Parameter Store that the operator creates by hand.
# Terraform only names it: ECS reads it into the task's environment as ANTHROPIC_API_KEY, so its
# value is in no state, argument or log.

locals {
  labeller_name        = "${local.name}-labeller"
  label_answers        = "enrichment/v1/text_label"
  label_batches        = "enrichment/v1/text_label_batch"
  label_key_parameter  = "arn:${local.partition}:ssm:${var.region}:${local.account_id}:parameter/${trimprefix(var.label_api_key_parameter, "/")}"
  labeller_definitions = "arn:${local.partition}:ecs:${var.region}:${local.account_id}:task-definition/${local.labeller_name}:*"
}

# --- Execution role: logs and the one parameter, nothing else. --------------------------------------

resource "aws_iam_role" "labeller_execution" {
  name               = "${local.labeller_name}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

# The parameter is encrypted with the account's default key for the Parameter Store, which
# needs no kms:Decrypt grant of its own.
data "aws_iam_policy_document" "labeller_execution" {
  statement {
    sid       = "WriteTaskLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.silver.arn}:*"]
  }

  statement {
    sid       = "ReadTheApiKey"
    actions   = ["ssm:GetParameters"]
    resources = [local.label_key_parameter]
  }
}

resource "aws_iam_role_policy" "labeller_execution" {
  name   = "logs-and-api-key"
  role   = aws_iam_role.labeller_execution.id
  policy = data.aws_iam_policy_document.labeller_execution.json
}

# --- Task role: read Silver, write the answers and the batch records. -------------------------------

resource "aws_iam_role" "labeller_task" {
  name               = "${local.labeller_name}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

data "aws_iam_policy_document" "labeller_task" {
  statement {
    sid       = "ReadSilver"
    actions   = ["s3:GetObject"]
    resources = ["${local.bucket_arn}/silver/*"]
  }

  statement {
    sid       = "ReadAnswersAndBatchRecords"
    actions   = ["s3:GetObject"]
    resources = ["${local.bucket_arn}/${local.label_answers}/*", "${local.bucket_arn}/${local.label_batches}/*"]
  }

  # An answer or a record is written once: a write without If-None-Match: * is denied, so no run
  # can replace what another wrote, whatever its code does.
  statement {
    sid       = "WriteAnswersAndBatchRecordsOnce"
    actions   = ["s3:PutObject"]
    resources = ["${local.bucket_arn}/${local.label_answers}/*", "${local.bucket_arn}/${local.label_batches}/*"]
    condition {
      test     = "StringEquals"
      variable = "s3:if-none-match"
      values   = ["*"]
    }
  }

  statement {
    sid       = "ListOnlySilverAnswersAndBatchRecords"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["silver/*", "${local.label_answers}/*", "${local.label_batches}/*"]
    }
  }

  statement {
    sid     = "ReadTheSilverCatalog"
    actions = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables"]
    resources = [
      "${local.glue_arn}:catalog",
      "${local.glue_arn}:database/${aws_glue_catalog_database.silver.name}",
      "${local.glue_arn}:table/${aws_glue_catalog_database.silver.name}/*",
    ]
  }
}

resource "aws_iam_role_policy" "labeller_task" {
  name   = "text-labels-from-silver"
  role   = aws_iam_role.labeller_task.id
  policy = data.aws_iam_policy_document.labeller_task.json
}

# --- Task definition --------------------------------------------------------------------------------

resource "aws_ecs_task_definition" "labeller" {
  family                   = local.labeller_name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 1024
  execution_role_arn       = aws_iam_role.labeller_execution.arn
  task_role_arn            = aws_iam_role.labeller_task.arn
  # A replaced revision stays registered, as Silver's does (ecs.tf).
  skip_destroy = true

  runtime_platform {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name       = "labeller"
      image      = var.silver_image
      essential  = true
      entryPoint = ["python", "-m", "src.enrichment.text_labels"]
      command = [
        "--catalog", "silver",
        "--labels", "s3://${var.lake_bucket}/${local.label_answers}",
        "--batches", "s3://${var.lake_bucket}/${local.label_batches}",
        "--model-id", var.label_model_id,
        "--max-texts", tostring(var.label_max_texts),
      ]
      environment = [
        { name = "PYICEBERG_CATALOG__SILVER__TYPE", value = "glue" },
        { name = "PYICEBERG_CATALOG__SILVER__GLUE__REGION", value = var.region },
        { name = "AWS_REGION", value = var.region },
        { name = "AWS_DEFAULT_REGION", value = var.region },
      ]
      secrets = [
        { name = "ANTHROPIC_API_KEY", valueFrom = local.label_key_parameter },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.silver.name
          "awslogs-region"        = var.region
          "awslogs-stream-prefix" = "labeller"
        }
      }
    }
  ])
}
