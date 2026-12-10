"""Registro de experimentos con MLflow.

Cada evaluación queda guardada con sus parámetros y métricas, para comparar corridas en la
interfaz de MLflow. Por ahora es solo en tu laptop (en SageMaker está apagado)."""
import os

os.environ.setdefault("MLFLOW_LOGGING_LEVEL", "ERROR")  # MLflow es muy conversador
import mlflow

from pipeline import config


def registrar_en_mlflow(metadata: dict, metricas: dict) -> str:
    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
    mlflow.set_experiment("demanda-sein")
    with mlflow.start_run(run_name=f"hasta-{metadata['entrenado_hasta']}") as run:
        mlflow.log_params({**config.PARAMS_XGB, "n_lags": config.N_LAGS,
                           "anios_entrenamiento": config.ANIOS_ENTRENAMIENTO,
                           "dias_validacion": config.DIAS_VALIDACION,
                           "entrenado_hasta": metadata["entrenado_hasta"]})
        mlflow.log_metrics(metricas)
    return run.info.run_id
