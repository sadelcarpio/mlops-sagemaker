"""El job que corre todos los días, solo:

    1. Ingesta: trae los datos de ayer del COES
    2. Si todavía no hay modelo: entrenarlo
    3. Predicción: la demanda de hoy

Uso:
    uv run python -m pipeline.job_diario
"""
import pandas as pd

from pipeline import config
from pipeline.ingest import ingestar
from pipeline.predict import predecir
from pipeline.train import entrenar


def correr(hoy: pd.Timestamp, ingestar_datos: bool = True) -> float:
    if ingestar_datos:
        ingestar()

    if not config.ruta("modelo/modelo.json").exists():
        entrenar(hoy)

    return predecir(hoy)


if __name__ == "__main__":
    correr(pd.Timestamp(config.hoy()))
