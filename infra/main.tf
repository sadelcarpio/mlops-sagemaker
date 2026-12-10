# Infraestructura del proyecto, como código.
#
# Lo mismo que hacía infra/deploy.sh en el webinar 1, pero DECLARADO: describimos cómo debe
# quedar la cuenta de AWS y Terraform calcula qué crear, cambiar o borrar para llegar ahí.
#
#   terraform plan     -> muestra los cambios, sin tocar nada
#   terraform apply    -> los aplica
#   terraform destroy  -> borra todo lo que está aquí

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # El estado vive en S3 (lo crea infra/bootstrap): tú y GitHub Actions ven el mismo.
  # El bucket depende de la cuenta, así que lo pasa `make init`.
  backend "s3" {
    key          = "infra.tfstate"
    region       = "us-east-1"
    use_lockfile = true # mientras alguien aplica cambios, nadie más puede
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

provider "aws" {
  region = var.region
}

data "aws_caller_identity" "actual" {}

locals {
  nombre = "demanda-sein"
  cuenta = data.aws_caller_identity.actual.account_id
}

# ---------------------------------------------------------------------------------------------
# Bucket S3: aquí viven los datos, el modelo y las predicciones (la carpeta data/)
# ---------------------------------------------------------------------------------------------
resource "aws_s3_bucket" "datos" {
  bucket        = "${local.nombre}-${local.cuenta}"
  force_destroy = true # terraform destroy lo borra aunque tenga archivos (es un demo)
}

# ---------------------------------------------------------------------------------------------
# Repositorio de imágenes Docker (ECR)
# ---------------------------------------------------------------------------------------------
resource "aws_ecr_repository" "imagen" {
  name         = local.nombre
  force_delete = true # igual: se borra aunque tenga imágenes
}
# La imagen la construye y la sube `make imagen` (Terraform no construye imágenes), con el
# commit como etiqueta. Cada despliegue deja una imagen nueva: guardamos solo las 10 últimas.
resource "aws_ecr_lifecycle_policy" "imagen" {
  repository = aws_ecr_repository.imagen.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Solo las 10 imagenes mas recientes"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}
