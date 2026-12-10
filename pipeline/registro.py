"""MLflow: el registro de experimentos y el registro de modelos.

- Experimentos: cada evaluación guarda sus parámetros, sus métricas y el modelo, aunque después
  se rechace. Así se pueden comparar todos los intentos.
- Modelos: un modelo aprobado se registra como una nueva VERSIÓN de "demanda-sein", con el alias
  "candidato". Cuando una persona lo aprueba, el alias "produccion" pasa a esa versión: es la que
  usa la predicción diaria.

Dónde vive MLflow lo decide MLFLOW_TRACKING_URI: sqlite:///mlflow.db en tu laptop, la MLflow App
de SageMaker (su ARN) en la nube. El código es el mismo."""
import os

os.environ.setdefault("MLFLOW_LOGGING_LEVEL", "ERROR")  # MLflow es muy conversador
import mlflow
import mlflow.xgboost
from mlflow import MlflowClient

from pipeline import config

EXPERIMENTO = "demanda-sein"
MODELO = "demanda-sein"
CANDIDATO = "candidato"
PRODUCCION = "produccion"


def conectar() -> None:
    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)


def registrar_experimento(modelo, metadata: dict, metricas: dict, etiquetas: dict) -> str:
    """Guarda una corrida (parámetros, métricas, etiquetas y modelo). Devuelve la ubicación del modelo.

    Las etiquetas dicen de dónde salió: el commit del código y la ejecución del pipeline."""
    conectar()
    mlflow.set_experiment(EXPERIMENTO)
    with mlflow.start_run(run_name=f"hasta-{metadata['entrenado_hasta']}"):
        mlflow.log_params({**config.PARAMS_XGB, "n_lags": config.N_LAGS,
                           "anios_entrenamiento": config.ANIOS_ENTRENAMIENTO,
                           "dias_validacion": config.DIAS_VALIDACION,
                           "entrenado_hasta": metadata["entrenado_hasta"]})
        mlflow.log_metrics(metricas)
        mlflow.set_tags(etiquetas)
        return mlflow.xgboost.log_model(modelo, name="modelo").model_uri


def registrar_modelo(modelo_uri: str) -> str:
    """Registra el modelo como nueva versión, con el alias "candidato". Devuelve el número de versión."""
    conectar()
    version = mlflow.register_model(modelo_uri, MODELO).version
    MlflowClient().set_registered_model_alias(MODELO, CANDIDATO, version)
    return version


def promover_candidato() -> int:
    """El alias "produccion" pasa a la versión "candidato". Devuelve el número de versión."""
    conectar()
    cliente = MlflowClient()
    version = cliente.get_model_version_by_alias(MODELO, CANDIDATO).version
    cliente.set_registered_model_alias(MODELO, PRODUCCION, version)
    return int(version)


def cargar_modelo_en_produccion():
    """El modelo al que apunta el alias "produccion", y su número de versión."""
    conectar()
    version = int(MlflowClient().get_model_version_by_alias(MODELO, PRODUCCION).version)
    return mlflow.xgboost.load_model(f"models:/{MODELO}/{version}"), version
