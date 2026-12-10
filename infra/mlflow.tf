# MLflow en la nube: experimentos y registro de modelos, compartidos por todo el equipo.
#
# Es una "MLflow App" de SageMaker: serverless (no hay un servidor nuestro prendido) y, según
# AWS, sin costo adicional. Solo pagamos los archivos que guarda en S3 (los modelos).

resource "aws_sagemaker_mlflow_app" "mlflow" {
  name                    = local.nombre
  artifact_store_uri      = "s3://${aws_s3_bucket.datos.bucket}/mlflow"
  role_arn                = aws_iam_role.mlflow.arn
  model_registration_mode = "AutoModelRegistrationDisabled" # un solo registro de modelos: el de MLflow
}

# El rol con el que MLflow guarda los archivos en el bucket (solo en la carpeta mlflow/)
resource "aws_iam_role" "mlflow" {
  name = "${local.nombre}-mlflow"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "sagemaker.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "mlflow" {
  name = "artefactos"
  role = aws_iam_role.mlflow.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${aws_s3_bucket.datos.arn}/mlflow/*" },
      { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation"], Resource = aws_s3_bucket.datos.arn },
    ]
  })
}
