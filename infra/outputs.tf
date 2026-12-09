# Valores que necesitamos fuera de Terraform (los lee el Makefile)

output "repositorio" {
  value = aws_ecr_repository.imagen.repository_url
}

output "bucket" {
  value = aws_s3_bucket.datos.bucket
}

output "funcion" {
  value = aws_lambda_function.job_diario.function_name
}
