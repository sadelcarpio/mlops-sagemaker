"""Crea o actualiza los dos pipelines en SageMaker. No los ejecuta.

Los valores de la infraestructura salen de Terraform: `make pipelines` los pasa solo.

Uso:
    ROL=... IMAGEN=... BUCKET=... MLFLOW=... COMMIT=... uv run python -m orquestacion.desplegar
"""
import os

from sagemaker.workflow.pipeline_context import PipelineSession

from orquestacion.pipelines import Entorno, pipeline_entrenamiento, pipeline_prediccion


def main() -> None:
    entorno = Entorno(rol=os.environ["ROL"], imagen=os.environ["IMAGEN"], bucket=os.environ["BUCKET"],
                      mlflow=os.environ["MLFLOW"], commit=os.environ["COMMIT"], sesion=PipelineSession())
    for pipeline in (pipeline_entrenamiento(entorno), pipeline_prediccion(entorno)):
        pipeline.upsert(role_arn=entorno.rol)  # upsert = crear si no existe, actualizar si existe
        print(f"[desplegar] pipeline {pipeline.name} listo")


if __name__ == "__main__":
    main()
