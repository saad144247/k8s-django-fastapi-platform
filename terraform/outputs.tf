output "vpc_id" {
  description = "VPC ID"
  value       = module.vpc.vpc_id
}

output "private_subnet_ids" {
  description = "Private subnet IDs"
  value       = module.vpc.private_subnet_ids
}

output "eks_cluster_name" {
  description = "EKS Cluster Name"
  value       = module.eks.cluster_name
}

output "eks_cluster_endpoint" {
  description = "EKS Cluster Endpoint"
  value       = module.eks.cluster_endpoint
}

output "rds_endpoint" {
  description = "RDS PostgreSQL Endpoint"
  value       = module.rds.db_endpoint
  sensitive   = true
}

output "s3_artifacts_bucket" {
  description = "S3 Artifacts Bucket Name"
  value       = module.s3.artifacts_bucket_name
}

output "sqs_queue_url" {
  description = "SQS Queue URL for Celery background jobs"
  value       = module.iam.sqs_queue_url
}

output "workload_iam_role_arn" {
  description = "IAM Role ARN for Kubernetes ServiceAccount (IRSA)"
  value       = module.iam.workload_role_arn
}