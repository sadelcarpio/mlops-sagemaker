# Uso:
#   make test               lint + tests DENTRO del contenedor (igual que CI)
#   make test-rapido        lint + tests en tu máquina, sin Docker
#   make desplegar          crea o actualiza todo en AWS: infraestructura, imagen y pipelines
#   make entrenar           ejecuta el pipeline de entrenamiento (HASTA=2020-04-15 para "viajar en el tiempo")
#   make predecir           ejecuta el pipeline de predicción (FECHA=2020-04-20, por defecto hoy)
#   make mlflow             un enlace a la interfaz de MLflow
#   make destruir           borra todo lo que creó `make desplegar`
.PHONY: test test-rapido desplegar imagen pipelines entrenar predecir mlflow destruir

TF = terraform -chdir=infra
HASTA ?= hoy
FECHA ?= hoy

test:  ## lint + tests DENTRO del contenedor, exactamente lo que corre GitHub Actions
	docker build --target tests -t demanda-tests .
	docker run --rm demanda-tests

test-rapido:  ## lint + tests en tu máquina, para iterar rápido
	uv run ruff check pipeline orquestacion tests
	uv run pytest

desplegar:
	$(TF) init -input=false
	$(TF) apply           # 1. la infraestructura
	$(MAKE) imagen        # 2. la imagen con el código
	$(MAKE) pipelines     # 3. los pipelines

imagen:  ## construye la imagen de producción y la sube a ECR
	REPO=$$($(TF) output -raw repositorio) && \
	aws ecr get-login-password | docker login --username AWS --password-stdin $${REPO%%/*} && \
	docker build --platform linux/amd64 --provenance=false --target produccion -t $$REPO:latest . && \
	docker push $$REPO:latest

pipelines:  ## crea o actualiza los pipelines en SageMaker, con los valores que salen de Terraform
	ROL=$$($(TF) output -raw rol_sagemaker) \
	IMAGEN=$$($(TF) output -raw repositorio):latest \
	BUCKET=$$($(TF) output -raw bucket) \
	MLFLOW=$$($(TF) output -raw mlflow) \
	uv run python -m orquestacion.desplegar

entrenar:
	aws sagemaker start-pipeline-execution --pipeline-name demanda-entrenamiento \
	  --pipeline-parameters Name=Hasta,Value=$(HASTA)

predecir:
	aws sagemaker start-pipeline-execution --pipeline-name demanda-prediccion \
	  --pipeline-parameters Name=Fecha,Value=$(FECHA)

mlflow:  ## un enlace a la interfaz de MLflow (vale 5 minutos)
	aws sagemaker create-presigned-mlflow-app-url --arn $$($(TF) output -raw mlflow) --query AuthorizedUrl --output text

destruir:  ## borra todo, incluidos los datos en S3. El "-" sigue aunque el pipeline ya no exista
	-aws sagemaker delete-pipeline --pipeline-name demanda-entrenamiento
	-aws sagemaker delete-pipeline --pipeline-name demanda-prediccion
	$(TF) destroy
