# Valores que necesitamos fuera de Terraform (los lee el Makefile)

output "repositorio" {
  value = aws_ecr_repository.imagen.repository_url
}

output "bucket" {
  value = aws_s3_bucket.datos.bucket
}

output "rol_sagemaker" {
  value = aws_iam_role.sagemaker.arn
}

output "mlflow" {
  value = aws_sagemaker_mlflow_app.mlflow.arn
}
