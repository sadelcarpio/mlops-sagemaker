"""Los pipelines se pueden construir sin conectarse a AWS: aquí verificamos su definición (el JSON
que se envía a SageMaker) antes de desplegarla."""
import json

import boto3
import pytest
from sagemaker.workflow.pipeline_context import PipelineSession

from orquestacion.pipelines import Entorno, pipeline_entrenamiento, pipeline_prediccion


@pytest.fixture
def entorno():
    # Credenciales falsas a propósito: construir la definición no necesita hablar con AWS
    boto = boto3.Session(aws_access_key_id="falsa", aws_secret_access_key="falsa", region_name="us-east-1")
    sesion = PipelineSession(boto_session=boto)
    return Entorno(rol="arn:aws:iam::123456789012:role/prueba", imagen="imagen:prueba", bucket="bucket-prueba",
                   mlflow="arn:mlflow:prueba", commit="abc1234", sesion=sesion)


def pasos(pipeline) -> dict:
    """Todos los pasos de la definición, incluidos los que están dentro de la condición."""
    resultado = {}
    for paso in json.loads(pipeline.definition())["Steps"]:
        resultado[paso["Name"]] = paso
        for rama in ("IfSteps", "ElseSteps"):
            resultado.update({p["Name"]: p for p in paso.get("Arguments", {}).get(rama, [])})
    return resultado


def test_entrenamiento_solo_registra_si_el_modelo_es_bueno(entorno):
    definicion = pasos(pipeline_entrenamiento(entorno))
    assert set(definicion) == {"Ingesta", "Entrenamiento", "Evaluacion", "MapeAceptable", "Registrar", "Rechazado"}

    condicion = definicion["MapeAceptable"]["Arguments"]
    assert [p["Name"] for p in condicion["IfSteps"]] == ["Registrar"]
    assert [p["Name"] for p in condicion["ElseSteps"]] == ["Rechazado"]


def test_todos_los_pasos_usan_la_misma_imagen_y_el_mismo_mlflow(entorno):
    for pipeline in (pipeline_entrenamiento(entorno), pipeline_prediccion(entorno)):
        for paso in pasos(pipeline).values():
            if paso["Type"] == "Processing":
                assert paso["Arguments"]["AppSpecification"]["ImageUri"] == "imagen:prueba"
                assert paso["Arguments"]["Environment"]["MLFLOW_TRACKING_URI"] == "arn:mlflow:prueba"


def test_la_evaluacion_anota_de_que_commit_sale_el_modelo(entorno):
    argumentos = pasos(pipeline_entrenamiento(entorno))["Evaluacion"]["Arguments"]["AppSpecification"]["ContainerArguments"]
    assert argumentos[argumentos.index("--commit") + 1] == "abc1234"
    assert "--ejecucion" in argumentos  # el ID lo pone SageMaker al ejecutar
