"""Configuración del proyecto, en un solo lugar."""
import os
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

# Dónde vive MLflow (experimentos y registro de modelos). Ya no es opcional: el modelo en producción
# vive ahí. En tu laptop, un archivo local; en SageMaker, el ARN de la MLflow App del proyecto
# (lo pone orquestacion/pipelines.py).
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")

# Datos: desde qué año descargar
PRIMER_ANIO = 2016

# Modelo: la demanda de los últimos N días predice la de mañana
N_LAGS = 14
ANIOS_ENTRENAMIENTO = 3
DIAS_VALIDACION = 28  # las últimas 4 semanas NO se usan para entrenar: con ellas se evalúa
PARAMS_XGB = {"n_estimators": 400, "max_depth": 4, "learning_rate": 0.05}

# Un modelo se aprueba solo si su error en validación no supera este umbral
UMBRAL_MAPE = 5.0  # %

# Los archivos que un paso le deja al siguiente (el "contrato" entre los pasos)
ARCHIVO_DATOS = "demanda_diaria.parquet"
ARCHIVO_MODELO = "modelo.json"
ARCHIVO_METADATA = "metadata.json"
ARCHIVO_EVALUACION = "evaluacion.json"


def hoy(ahora: datetime | None = None) -> date:
    """La fecha de hoy en Perú. Ojo: los servidores en la nube corren en UTC, donde después
    de las 7 pm de Lima ya es "mañana"."""
    ahora = ahora or datetime.now(UTC)
    return ahora.astimezone(ZoneInfo("America/Lima")).date()


def fecha(texto: str) -> pd.Timestamp:
    """Una fecha escrita como '2020-04-15', o la palabra 'hoy'."""
    return pd.Timestamp(hoy() if texto == "hoy" else texto)
