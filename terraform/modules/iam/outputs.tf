output "sqs_queue_url" {
  value = aws_sqs_queue.tasks.url
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.dlq.url
}

output "workload_role_arn" {
  value = aws_iam_role.workload_role.arn
}