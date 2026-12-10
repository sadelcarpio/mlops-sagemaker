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
                   sesion=sesion)


def pasos(pipeline) -> dict:
    """Todos los pasos de la definición, incluidos los que están dentro de la condición."""
    resultado = {}
    for paso in json.loads(pipeline.definition())["Steps"]:
        resultado[paso["Name"]] = paso
        for rama in ("IfSteps", "ElseSteps"):
            resultado.update({p["Name"]: p for p in paso.get("Arguments", {}).get(rama, [])})
    return resultado


def test_entrenamiento_solo_publica_si_el_modelo_es_bueno(entorno):
    definicion = pasos(pipeline_entrenamiento(entorno))
    assert set(definicion) == {"Ingesta", "Entrenamiento", "Evaluacion", "MapeAceptable", "Publicar", "Rechazado"}

    condicion = definicion["MapeAceptable"]["Arguments"]
    assert [p["Name"] for p in condicion["IfSteps"]] == ["Publicar"]
    assert [p["Name"] for p in condicion["ElseSteps"]] == ["Rechazado"]


def test_todos_los_pasos_usan_la_misma_imagen(entorno):
    for pipeline in (pipeline_entrenamiento(entorno), pipeline_prediccion(entorno)):
        for paso in pasos(pipeline).values():
            if paso["Type"] == "Processing":
                assert paso["Arguments"]["AppSpecification"]["ImageUri"] == "imagen:prueba"


def test_la_prediccion_usa_el_modelo_vigente(entorno):
    prediccion = pasos(pipeline_prediccion(entorno))["Prediccion"]["Arguments"]
    entradas = {e["InputName"]: e["S3Input"]["S3Uri"] for e in prediccion["ProcessingInputs"]}
    assert entradas["modelo"] == "s3://bucket-prueba/modelo-vigente"
