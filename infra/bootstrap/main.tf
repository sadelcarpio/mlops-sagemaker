# Lo que tiene que existir ANTES que todo lo demás. Se aplica UNA vez, a mano, con tu perfil de
# administrador (`make bootstrap`), y su estado queda en tu laptop (infra/bootstrap/terraform.tfstate):
#
#   1. Un bucket para el estado de Terraform de infra/: así tú y GitHub Actions ven el mismo estado.
#   2. Un rol para GitHub Actions, de SOLO LECTURA, que usan los PRs para correr `terraform plan`.
#   3. Un rol para GitHub Actions que despliega, solo desde la rama main.
#
# GitHub Actions entra a AWS con OIDC: GitHub firma un token que dice "soy el repo X, corriendo
# en un PR", y AWS le da credenciales temporales solo si el rol confía en ese repo. Sin claves
# guardadas en GitHub.

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "github" {
  type        = string
  description = "Cómo se identifica el repo de GitHub en el token: repo:usuario@<id>/repositorio@<id>"
  # Con los IDs y no solo el nombre: si alguien borra el repo y crea otro con el mismo nombre,
  # no hereda el acceso. `make bootstrap` se lo pregunta a GitHub.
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
# 1. El estado de Terraform, en S3
# ---------------------------------------------------------------------------------------------
resource "aws_s3_bucket" "estado" {
  bucket = "${local.nombre}-terraform-${local.cuenta}"
}

resource "aws_s3_bucket_versioning" "estado" {
  bucket = aws_s3_bucket.estado.id
  versioning_configuration {
    status = "Enabled" # si un apply deja mal el estado, se puede recuperar la versión anterior
  }
}

# ---------------------------------------------------------------------------------------------
# 2. GitHub Actions -> AWS (OIDC)
# ---------------------------------------------------------------------------------------------
# La conexión con GitHub es una sola por cuenta y la comparten todos los proyectos, así que no
# es de este proyecto: aquí solo la leemos. Si tu cuenta no la tiene, créala una vez con:
#   aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

# Rol de los PRs: solo puede LEER la cuenta, lo justo para `terraform plan`
resource "aws_iam_role" "plan" {
  name = "${local.nombre}-github-plan"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "${var.github}:pull_request" # solo PRs de este repo
        }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "plan" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# Rol del despliegue: solo desde la rama main (o el environment "produccion", al promover).
# Terraform crea roles de IAM, así que este rol necesita permisos de administrador: lo que lo
# protege es en QUIÉN confía. Por eso a main solo se llega por un PR revisado.
resource "aws_iam_role" "despliegue" {
  name = "${local.nombre}-github-despliegue"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = [
            "${var.github}:ref:refs/heads/main",
            "${var.github}:environment:produccion",
          ]
        }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "despliegue" {
  role       = aws_iam_role.despliegue.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

output "bucket_estado" {
  value = aws_s3_bucket.estado.bucket
}
