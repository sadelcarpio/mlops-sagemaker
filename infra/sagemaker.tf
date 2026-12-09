# Lo que necesitan los pipelines de SageMaker. Los pipelines en sí NO están aquí: los crea
# `make pipelines` con el SDK de Python (orquestacion/). Terraform pone la infraestructura.

locals {
  pipeline_prediccion = "arn:aws:sagemaker:${var.region}:${local.cuenta}:pipeline/demanda-prediccion"
}

# ---------------------------------------------------------------------------------------------
# Rol de SageMaker: con él corren los pipelines y cada uno de sus pasos
# ---------------------------------------------------------------------------------------------
resource "aws_iam_role" "sagemaker" {
  name = "${local.nombre}-sagemaker"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "sagemaker.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "sagemaker" {
  name = "pipelines"
  role = aws_iam_role.sagemaker.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # El pipeline lanza los processing jobs (uno por paso) y les pasa este mismo rol
      {
        Effect   = "Allow"
        Action   = ["sagemaker:CreateProcessingJob", "sagemaker:DescribeProcessingJob", "sagemaker:StopProcessingJob", "sagemaker:AddTags"]
        Resource = "arn:aws:sagemaker:${var.region}:${local.cuenta}:processing-job/*"
      },
      {
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = aws_iam_role.sagemaker.arn
        Condition = { StringEquals = { "iam:PassedToService" = "sagemaker.amazonaws.com" } }
      },
      # Cada paso lee y escribe en el bucket del proyecto
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "${aws_s3_bucket.datos.arn}/*" },
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.datos.arn },
      # ...descarga nuestra imagen
      { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"], Resource = aws_ecr_repository.imagen.arn },
      # ...y escribe sus logs en CloudWatch
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
        Resource = "arn:aws:logs:${var.region}:${local.cuenta}:log-group:/aws/sagemaker/*"
      },
      { Effect = "Allow", Action = "cloudwatch:PutMetricData", Resource = "*" },
      # ...y usa el MLflow del proyecto: experimentos y registro de modelos
      { Effect = "Allow", Action = "sagemaker:CallMlflowAppApi", Resource = aws_sagemaker_mlflow_app.mlflow.arn },
    ]
  })
}

# ---------------------------------------------------------------------------------------------
# Programación diaria: el pipeline de predicción a las 6:00 am hora de Lima
# ---------------------------------------------------------------------------------------------
resource "aws_iam_role" "scheduler" {
  name = "${local.nombre}-scheduler"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "scheduler.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  name = "iniciar-pipeline"
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sagemaker:StartPipelineExecution", Resource = local.pipeline_prediccion }]
  })
}

resource "aws_scheduler_schedule" "diario" {
  name                         = local.nombre
  schedule_expression          = "cron(0 6 * * ? *)"
  schedule_expression_timezone = "America/Lima"
  flexible_time_window {
    mode = "OFF"
  }
  target {
    arn      = local.pipeline_prediccion
    role_arn = aws_iam_role.scheduler.arn
    sagemaker_pipeline_parameters {
      pipeline_parameter {
        name  = "Fecha"
        value = "hoy"
      }
    }
  }
}
