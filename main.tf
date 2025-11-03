data "aws_region" "current" {}

data "aws_caller_identity" "current" {}

resource "random_string" "suffix" {
  length  = 4
  special = false
  upper   = false
}

# CloudWatch Log Group for Lambda
resource "aws_cloudwatch_log_group" "lambda_logs" {
  name              = "/aws/lambda/${var.project_name}-function"
  retention_in_days = 7

  lifecycle {
    prevent_destroy = false
  }

  tags = {
    Name      = "/aws/lambda/${var.project_name}-function"
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

# Destination S3 Bucket
resource "aws_s3_bucket" "destination" {
  bucket        = "${var.project_name}-destination-${random_string.suffix.result}"
  force_destroy = true

  tags = {
    Name      = "${var.project_name}-destination"
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

resource "aws_s3_bucket_versioning" "destination" {
  count  = var.enable_versioning ? 1 : 0
  bucket = aws_s3_bucket.destination.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "destination" {
  bucket = aws_s3_bucket.destination.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# IAM Role for Lambda
resource "aws_iam_role" "lambda_execution" {
  name = "${var.project_name}-lambda-execution-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Name      = "${var.project_name}-lambda-execution-role"
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

resource "aws_iam_role_policy" "lambda_execution" {
  name = "${var.project_name}-lambda-execution-policy"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowLogging"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "${aws_cloudwatch_log_group.lambda_logs.arn}:*"
      },
      {
        Sid    = "AllowGetObjectFromSourceBucket"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:GetObjectVersion"
        ]
        Resource = "arn:aws:s3:::${var.source_bucket_name}/*"
      },
      {
        Sid    = "AllowPutObjectToDestinationBucket"
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:PutObjectAcl"
        ]
        Resource = "${aws_s3_bucket.destination.arn}/*"
      },
      {
        Sid    = "AllowListBuckets"
        Effect = "Allow"
        Action = [
          "s3:ListBucket"
        ]
        Resource = [
          "arn:aws:s3:::${var.source_bucket_name}",
          aws_s3_bucket.destination.arn
        ]
      },
      {
        Sid    = "AllowDisableEventBridgeRule"
        Effect = "Allow"
        Action = [
          "events:DisableRule"
        ]
        Resource = aws_cloudwatch_event_rule.s3_copy_trigger.arn
      }
    ]
  })
}

# Lambda deployment package
data "archive_file" "lambda_zip" {
  type        = "zip"
  source_file = "${path.module}/lambda/handler.py"
  output_path = "${path.module}/lambda/handler.zip"
}

# Lambda Function
resource "aws_lambda_function" "copy_function" {
  filename         = data.archive_file.lambda_zip.output_path
  function_name    = "${var.project_name}-function"
  role             = aws_iam_role.lambda_execution.arn
  handler          = "handler.lambda_handler"
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256
  runtime          = "python3.13"
  timeout          = 300

  environment {
    variables = {
      SOURCE_BUCKET         = var.source_bucket_name
      DESTINATION_BUCKET    = aws_s3_bucket.destination.id
      SOURCE_PREFIX         = var.source_prefix
      DESTINATION_PREFIX    = var.destination_prefix
      VERBOSE               = var.lambda_verbose_logging ? "true" : "false"
      EVENTBRIDGE_RULE_NAME = aws_cloudwatch_event_rule.s3_copy_trigger.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda_logs,
    aws_iam_role_policy.lambda_execution
  ]

  tags = {
    Name      = "${var.project_name}-function"
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

# EventBridge Rule - Scheduled to run once
resource "aws_cloudwatch_event_rule" "s3_copy_trigger" {
  name                = "${var.project_name}-trigger"
  description         = "Trigger Lambda once on schedule"
  schedule_expression = "rate(1 minute)"
  state               = "ENABLED"

  tags = {
    Name      = "${var.project_name}-trigger"
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

# EventBridge target - Lambda
resource "aws_cloudwatch_event_target" "lambda_target" {
  rule      = aws_cloudwatch_event_rule.s3_copy_trigger.name
  target_id = "CopyFunctionTarget"
  arn       = aws_lambda_function.copy_function.arn
}

# Lambda permission for EventBridge
resource "aws_lambda_permission" "eventbridge_invoke" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.copy_function.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.s3_copy_trigger.arn
}
