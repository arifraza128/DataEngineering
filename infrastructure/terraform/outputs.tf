output "data_lake_bucket_name" {
  value = aws_s3_bucket.data_lake.bucket
}

output "private_resumes_bucket_name" {
  value = aws_s3_bucket.private_resumes.bucket
}

output "ecr_repository_url" {
  value = aws_ecr_repository.data_engineering.repository_url
}

output "pipeline_task_role_arn" {
  value = aws_iam_role.pipeline_task_role.arn
}

output "secrets_manager_arn" {
  value = aws_secretsmanager_secret.pipeline_secrets.arn
}
