# Uso:
#   make test               lint + tests DENTRO del contenedor (igual que CI)
#   make test-rapido        lint + tests en tu máquina, sin Docker (incluye `make formato`)
#   make formato            revisa el formato de Terraform (para arreglarlo: terraform fmt -recursive infra)
#   make bootstrap GITHUB=usuario/repo   una sola vez: el estado en S3 y el acceso de GitHub Actions
#   make plan               qué cambiaría en AWS, sin tocar nada (lo mismo que se ve en cada PR)
#   make desplegar          crea o actualiza todo en AWS: infraestructura, imagen y pipelines
#   make entrenar           ejecuta el pipeline de entrenamiento (HASTA=2020-04-15 para "viajar en el tiempo")
#   make predecir           ejecuta el pipeline de predicción (FECHA=2020-04-20, por defecto hoy)
#   make promover           pone en producción el último modelo aprobado por el pipeline ("candidato")
#   make mlflow             un enlace a la interfaz de MLflow
#   make destruir           borra todo lo que creó `make desplegar`
.PHONY: test test-rapido formato bootstrap init plan desplegar imagen pipelines entrenar predecir promover mlflow destruir

TF = terraform -chdir=infra
CUENTA = $(shell aws sts get-caller-identity --query Account --output text)
ETIQUETA = $(shell git rev-parse --short HEAD)
HASTA ?= hoy
FECHA ?= hoy

test:  ## lint + tests DENTRO del contenedor, exactamente lo que corre GitHub Actions
	docker build --target tests -t demanda-tests .
	docker run --rm demanda-tests

test-rapido: formato  ## lint + tests en tu máquina, para iterar rápido
	uv run ruff check pipeline orquestacion tests
	uv run pytest

formato:  ## solo revisa, no cambia nada: igual que en cada PR
	terraform fmt -check -recursive infra

bootstrap:  ## una sola vez, con tu perfil de administrador (infra/bootstrap/main.tf)
	terraform -chdir=infra/bootstrap init -input=false
	terraform -chdir=infra/bootstrap apply -var github=$(GITHUB_ID)

# Cómo se identifica el repo en el token de GitHub: repo:usuario@<id>/repositorio@<id>
GITHUB_ID = $(shell gh api repos/$(GITHUB)/actions/oidc/customization/sub --jq .sub_claim_prefix)

init:  ## conecta Terraform con su estado en S3 (el bucket que creó `make bootstrap`)
	$(TF) init -input=false -backend-config=bucket=demanda-sein-terraform-$(CUENTA)

plan: init  ## solo lee: no necesita el candado del estado (-lock=false)
	$(TF) plan -input=false -lock=false -out=plan.tfplan

desplegar: init
	$(TF) apply           # 1. la infraestructura
	$(MAKE) imagen        # 2. la imagen con el código
	$(MAKE) pipelines     # 3. los pipelines

imagen:  ## construye la imagen de producción y la sube a ECR, etiquetada con el commit
	REPO=$$($(TF) output -raw repositorio) && \
	aws ecr get-login-password | docker login --username AWS --password-stdin $${REPO%%/*} && \
	docker build --platform linux/amd64 --provenance=false --target produccion -t $$REPO:$(ETIQUETA) . && \
	docker push $$REPO:$(ETIQUETA)

pipelines:  ## crea o actualiza los pipelines en SageMaker, con los valores que salen de Terraform
	ROL=$$($(TF) output -raw rol_sagemaker) \
	IMAGEN=$$($(TF) output -raw repositorio):$(ETIQUETA) \
	BUCKET=$$($(TF) output -raw bucket) \
	MLFLOW=$$($(TF) output -raw mlflow) \
	COMMIT=$(ETIQUETA) \
	uv run python -m orquestacion.desplegar

entrenar:  ## espera a que termine (~10 min) y falla si el modelo se rechaza
	uv run python -m orquestacion.ejecutar demanda-entrenamiento Hasta=$(HASTA)

predecir:
	uv run python -m orquestacion.ejecutar demanda-prediccion Fecha=$(FECHA)

promover: init  ## el modelo "candidato" pasa a producción
	MLFLOW_TRACKING_URI=$$($(TF) output -raw mlflow) uv run python -m pipeline.promover

mlflow:  ## un enlace a la interfaz de MLflow (vale 5 minutos)
	aws sagemaker create-presigned-mlflow-app-url --arn $$($(TF) output -raw mlflow) --query AuthorizedUrl --output text

destruir:  ## borra todo, incluidos los datos en S3. El "-" sigue aunque el pipeline ya no exista
	-aws sagemaker delete-pipeline --pipeline-name demanda-entrenamiento
	-aws sagemaker delete-pipeline --pipeline-name demanda-prediccion
	$(TF) destroy
