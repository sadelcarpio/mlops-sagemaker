"""Ejecuta un pipeline de SageMaker y espera a que termine.

Si el pipeline no termina bien (por ejemplo, el modelo se rechaza), sale con error: así GitHub
Actions sabe que no debe seguir con el siguiente paso.

Uso:
    uv run python -m orquestacion.ejecutar demanda-entrenamiento Hasta=2020-04-15
"""
import sys
import time

import boto3


def ejecutar(nombre: str, parametros: dict[str, str]) -> str:
    """Inicia el pipeline, espera a que termine y devuelve su estado final (Succeeded, Failed...)."""
    sagemaker = boto3.client("sagemaker")
    arn = sagemaker.start_pipeline_execution(
        PipelineName=nombre,
        PipelineParameters=[{"Name": clave, "Value": valor} for clave, valor in parametros.items()],
    )["PipelineExecutionArn"]
    print(f"[ejecutar] {arn}")

    estado = "Executing"
    while estado in ("Executing", "Stopping"):
        time.sleep(30)
        estado = sagemaker.describe_pipeline_execution(PipelineExecutionArn=arn)["PipelineExecutionStatus"]

    pasos = sagemaker.list_pipeline_execution_steps(PipelineExecutionArn=arn, SortOrder="Ascending")
    for paso in pasos["PipelineExecutionSteps"]:
        print(f"  {paso['StepName']}: {paso['StepStatus']}")
    return estado


def main(argv: list[str] | None = None) -> None:
    nombre, *parametros = sys.argv[1:] if argv is None else argv
    estado = ejecutar(nombre, dict(parametro.split("=", 1) for parametro in parametros))
    print(f"[ejecutar] {nombre}: {estado}")
    if estado != "Succeeded":
        sys.exit(1)


if __name__ == "__main__":
    main()
