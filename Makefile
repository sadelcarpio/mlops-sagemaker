# Uso:
#   make test          lint + tests DENTRO del contenedor (igual que CI)
#   make test-rapido   lint + tests en tu máquina, sin Docker
#   make desplegar     crea o actualiza todo en AWS (Terraform + imagen)
#   make destruir      borra todo lo que creó `make desplegar`
.PHONY: test test-rapido desplegar imagen destruir

TF = terraform -chdir=infra

test:  ## lint + tests DENTRO del contenedor, exactamente lo que corre GitHub Actions
	docker build --target tests -t demanda-tests .
	docker run --rm demanda-tests

test-rapido:  ## lint + tests en tu máquina, para iterar rápido
	uv run ruff check pipeline tests
	uv run pytest

desplegar:  ## la Lambda necesita la imagen, y la imagen necesita el repositorio: por eso 3 pasos
	$(TF) init -input=false
	$(TF) apply -target=aws_ecr_repository.imagen   # 1. solo el repositorio de imágenes
	$(MAKE) imagen                                   # 2. construir y subir la imagen
	$(TF) apply                                      # 3. todo lo demás

imagen:  ## construye la imagen de producción y la sube a ECR
	REPO=$$($(TF) output -raw repositorio) && \
	aws ecr get-login-password | docker login --username AWS --password-stdin $${REPO%%/*} && \
	docker build --platform linux/amd64 --provenance=false --target produccion -t $$REPO:latest . && \
	docker push $$REPO:latest

destruir:  ## borra todo, incluidos los datos en S3
	$(TF) destroy
