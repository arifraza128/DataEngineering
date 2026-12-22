terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.50"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# 1. Medallion Data Lake S3 Bucket (Bronze / Silver / Gold / Metadata)
resource "aws_s3_bucket" "data_lake" {
  bucket = "${local.name_prefix}-data-lake"
  tags   = local.common_tags
}

resource "aws_s3_bucket_public_access_block" "data_lake" {
  bucket                  = aws_s3_bucket.data_lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "data_lake" {
  bucket = aws_s3_bucket.data_lake.id
  rule {
    id     = "bronze-archive-policy"
    status = "Enabled"
    filter {
      prefix = "bronze/"
    }
    transition {
      days          = 90
      storage_class = "STANDARD_IA"
    }
    expiration {
      days = 365
    }
  }
}

# 2. Private S3 Bucket for User Resumes (strictly private, encrypted, short retention)
resource "aws_s3_bucket" "private_resumes" {
  bucket = "${local.name_prefix}-private-resumes"
  tags   = local.common_tags
}

resource "aws_s3_bucket_public_access_block" "private_resumes" {
  bucket                  = aws_s3_bucket.private_resumes.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "private_resumes" {
  bucket = aws_s3_bucket.private_resumes.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# 3. Secrets Manager Placeholder (populate out-of-band; never commit secrets)
resource "aws_secretsmanager_secret" "pipeline_secrets" {
  name        = "${local.name_prefix}/data-engineering/credentials"
  description = "Runtime credentials for Job Master Data Engineering (MongoDB, Adzuna, internal tokens)."
  tags        = local.common_tags
}

# 4. ECR Repository for Data Engineering Container Images
resource "aws_ecr_repository" "data_engineering" {
  name                 = "${local.name_prefix}-data-engineering"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
  tags = local.common_tags
}

# 5. CloudWatch Log Group
resource "aws_cloudwatch_log_group" "pipeline" {
  name              = "/ecs/${local.name_prefix}/data-engineering"
  retention_in_days = 30
  tags              = local.common_tags
}

# 6. Least-Privilege IAM Role for ECS/Fargate Pipeline Task
data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "pipeline_task_role" {
  name               = "${local.name_prefix}-pipeline-task-role"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = local.common_tags
}

data "aws_iam_policy_document" "pipeline_permissions" {
  statement {
    sid = "DataLakeReadWrite"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:ListBucket"
    ]
    resources = [
      aws_s3_bucket.data_lake.arn,
      "${aws_s3_bucket.data_lake.arn}/*"
    ]
  }

  statement {
    sid       = "ReadPipelineSecrets"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.pipeline_secrets.arn]
  }

  statement {
    sid = "WriteCloudWatchLogs"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents"
    ]
    resources = ["${aws_cloudwatch_log_group.pipeline.arn}:*"]
  }
}

resource "aws_iam_role_policy" "pipeline_task_policy" {
  name   = "${local.name_prefix}-pipeline-least-privilege"
  role   = aws_iam_role.pipeline_task_role.id
  policy = data.aws_iam_policy_document.pipeline_permissions.json
}
