# El job diario:  EventBridge Scheduler (6:00 am Lima) --> Lambda (imagen Docker) <--> S3

# ---------------------------------------------------------------------------------------------
# Rol de la Lambda: puede escribir logs y leer/escribir SOLO en su bucket
# ---------------------------------------------------------------------------------------------
resource "aws_iam_role" "lambda" {
  name = "${local.nombre}-lambda"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_logs" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_bucket" {
  name = "acceso-bucket"
  role = aws_iam_role.lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "${aws_s3_bucket.datos.arn}/*" },
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.datos.arn },
    ]
  })
}

# ---------------------------------------------------------------------------------------------
# La función Lambda
# ---------------------------------------------------------------------------------------------
resource "aws_lambda_function" "job_diario" {
  function_name = local.nombre
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.imagen.repository_url}@${data.aws_ecr_image.imagen.image_digest}"
  timeout       = 300
  memory_size   = 2048

  environment {
    variables = {
      S3_BUCKET           = aws_s3_bucket.datos.bucket
      MLFLOW_TRACKING_URI = "" # sin MLflow en la nube (por ahora)
    }
  }
}

# ---------------------------------------------------------------------------------------------
# Programación diaria: 6:00 am hora de Lima
# ---------------------------------------------------------------------------------------------
resource "aws_iam_role" "scheduler" {
  name = "${local.nombre}-scheduler"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "scheduler.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "scheduler_invocar" {
  name = "invocar-lambda"
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = aws_lambda_function.job_diario.arn }]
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
    arn      = aws_lambda_function.job_diario.arn
    role_arn = aws_iam_role.scheduler.arn
  }
}
