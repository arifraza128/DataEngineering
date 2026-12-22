variable "aws_region" {
  description = "AWS region for Job Master data engineering infrastructure."
  type        = string
  default     = "ap-south-1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  default     = "dev"
}

variable "project_name" {
  description = "Project prefix for resource naming."
  type        = string
  default     = "job-master"
}
