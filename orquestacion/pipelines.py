"""Los dos pipelines de SageMaker.

    Entrenamiento:  Ingesta -> Entrenamiento -> Evaluacion -> ¿MAPE <= umbral? -- sí --> Registrar
                                                                             \\-- no --> Rechazado
    Prediccion:     Ingesta -> Prediccion      (todos los días, lo lanza EventBridge Scheduler)

Cada paso es un "processing job": SageMaker prende una máquina, copia las ENTRADAS desde S3 a
/opt/ml/processing/<nombre>, corre NUESTRA imagen con `python -m pipeline.<paso>` y al terminar sube
las SALIDAS a S3. El código de cada paso es el mismo que corres en tu laptop.
"""
from dataclasses import dataclass

from sagemaker.processing import ProcessingInput, ProcessingOutput, Processor
from sagemaker.workflow.condition_step import ConditionStep
from sagemaker.workflow.conditions import ConditionLessThanOrEqualTo
from sagemaker.workflow.execution_variables import ExecutionVariables
from sagemaker.workflow.fail_step import FailStep
from sagemaker.workflow.functions import Join, JsonGet
from sagemaker.workflow.parameters import ParameterFloat, ParameterString
from sagemaker.workflow.pipeline import Pipeline
from sagemaker.workflow.pipeline_context import PipelineSession
from sagemaker.workflow.properties import PropertyFile
from sagemaker.workflow.steps import ProcessingStep

from pipeline import config

CARPETA = "/opt/ml/processing"  # dentro del contenedor
INSTANCIA = "ml.t3.medium"  # 2 vCPU, 4 GB: de sobra para este modelo


@dataclass
class Entorno:
    """Lo que los pipelines necesitan saber de la infraestructura (sale de Terraform)."""
    rol: str  # el rol IAM con el que corren los pasos
    imagen: str  # la imagen Docker en ECR
    bucket: str  # el bucket S3 del proyecto
    mlflow: str  # el ARN de la MLflow App: experimentos y registro de modelos
    commit: str  # el commit del código (y de la imagen): queda anotado en cada experimento
    sesion: PipelineSession


def paso(entorno: Entorno, nombre: str, modulo: str, entradas: dict | None = None,
         salidas: dict | None = None, argumentos: list | None = None,
         archivos: list | None = None) -> ProcessingStep:
    """Un paso que corre `python -m <modulo>` en nuestra imagen.

    entradas: {nombre: ubicación en S3}. Se copian a /opt/ml/processing/<nombre> y el script las
              recibe como --<nombre> /opt/ml/processing/<nombre>.
    salidas:  {nombre: destino en S3}. El script escribe en --<nombre> /opt/ml/processing/<nombre>
              y SageMaker sube esa carpeta. Destino None = una carpeta propia de cada ejecución.
    """
    entradas, salidas = entradas or {}, salidas or {}
    carpetas = [arg for n in [*entradas, *salidas] for arg in (f"--{n}", f"{CARPETA}/{n}")]
    procesador = Processor(
        role=entorno.rol,
        image_uri=entorno.imagen,
        entrypoint=["python", "-m", modulo],
        instance_count=1,
        instance_type=INSTANCIA,
        env={"MLFLOW_TRACKING_URI": entorno.mlflow},  # todos los pasos hablan con el MLflow del proyecto
        base_job_name=f"demanda-{nombre.lower()}",
        sagemaker_session=entorno.sesion,
    )
    trabajo = procesador.run(
        inputs=[ProcessingInput(input_name=n, source=s3, destination=f"{CARPETA}/{n}") for n, s3 in entradas.items()],
        outputs=[ProcessingOutput(output_name=n, source=f"{CARPETA}/{n}",
                                  destination=s3 or carpeta_de_ejecucion(entorno, nombre, n))
                 for n, s3 in salidas.items()],
        arguments=carpetas + (argumentos or []),
    )
    return ProcessingStep(name=nombre, step_args=trabajo, property_files=archivos)


def carpeta_de_ejecucion(entorno: Entorno, paso: str, salida: str) -> Join:
    """s3://<bucket>/ejecuciones/<id de la ejecución>/<paso>/<salida>"""
    return Join(on="/", values=[f"s3://{entorno.bucket}/ejecuciones", ExecutionVariables.PIPELINE_EXECUTION_ID,
                                paso, salida])


def salida(paso: ProcessingStep, nombre: str):
    """Dónde quedó en S3 la salida de un paso anterior. Usarla como entrada crea la dependencia."""
    return paso.properties.ProcessingOutputConfig.Outputs[nombre].S3Output.S3Uri


def pipeline_entrenamiento(entorno: Entorno) -> Pipeline:
    hasta = ParameterString("Hasta", default_value="hoy")
    umbral = ParameterFloat("UmbralMape", default_value=config.UMBRAL_MAPE)

    ingesta = paso(entorno, "Ingesta", "pipeline.ingest", salidas={"datos": None})
    entrenamiento = paso(entorno, "Entrenamiento", "pipeline.train",
                         entradas={"datos": salida(ingesta, "datos")},
                         salidas={"modelo": None},
                         argumentos=["--hasta", hasta])
    # evaluacion.json queda a la vista del pipeline: la condición lee su MAPE
    archivo_evaluacion = PropertyFile(name="ArchivoEvaluacion", output_name="evaluacion",
                                      path=config.ARCHIVO_EVALUACION)
    evaluacion = paso(entorno, "Evaluacion", "pipeline.evaluate",
                      entradas={"datos": salida(ingesta, "datos"), "modelo": salida(entrenamiento, "modelo")},
                      salidas={"evaluacion": None},
                      # de dónde sale el modelo: queda anotado en el experimento de MLflow
                      argumentos=["--commit", entorno.commit, "--ejecucion", ExecutionVariables.PIPELINE_EXECUTION_ID],
                      archivos=[archivo_evaluacion])
    registrar = paso(entorno, "Registrar", "pipeline.registrar",
                     entradas={"evaluacion": salida(evaluacion, "evaluacion")})

    mape = JsonGet(step_name=evaluacion.name, property_file=archivo_evaluacion, json_path="mape")
    aprobacion = ConditionStep(
        name="MapeAceptable",
        conditions=[ConditionLessThanOrEqualTo(left=mape, right=umbral)],
        if_steps=[registrar],
        else_steps=[FailStep(name="Rechazado",
                             error_message=Join(on=" ", values=["El MAPE supera el umbral de", umbral, "%"]))],
    )
    return Pipeline(name="demanda-entrenamiento", parameters=[hasta, umbral],
                    steps=[ingesta, entrenamiento, evaluacion, aprobacion], sagemaker_session=entorno.sesion)


def pipeline_prediccion(entorno: Entorno) -> Pipeline:
    fecha = ParameterString("Fecha", default_value="hoy")

    ingesta = paso(entorno, "Ingesta", "pipeline.ingest", salidas={"datos": None})
    prediccion = paso(entorno, "Prediccion", "pipeline.predict",
                      entradas={"datos": salida(ingesta, "datos")},  # el modelo lo trae de MLflow
                      salidas={"predicciones": f"s3://{entorno.bucket}/predicciones"},
                      argumentos=["--fecha", fecha])
    return Pipeline(name="demanda-prediccion", parameters=[fecha],
                    steps=[ingesta, prediccion], sagemaker_session=entorno.sesion)
