# Imagen de producción: la que corre cada paso de los pipelines de SageMaker.
# Solo lleva el código del modelo y sus dependencias (versiones fijadas por uv.lock).
FROM python:3.12-slim AS produccion
COPY --from=ghcr.io/astral-sh/uv:0.8.18 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --no-hashes -o requirements.txt \
 && uv pip install --system --no-cache -r requirements.txt
COPY pipeline/ pipeline/
# Sin ENTRYPOINT: cada paso del pipeline dice qué correr (python -m pipeline.<paso>)

# Imagen de tests: la MISMA imagen de producción + pytest/ruff + el SDK de SageMaker + los tests
FROM produccion AS tests
RUN uv export --frozen --only-group test --no-emit-project --no-hashes -o requirements-test.txt \
 && uv pip install --system --no-cache -r requirements-test.txt
COPY orquestacion/ orquestacion/
COPY tests/ tests/
CMD ["sh", "-c", "ruff check pipeline orquestacion tests && python -m pytest -v"]
