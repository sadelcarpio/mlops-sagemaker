"""Datos de prueba: 3 años de demanda sintética con patrón semanal. Sin internet ni AWS."""
import numpy as np
import pandas as pd
import pytest

from pipeline import config


@pytest.fixture
def datos(tmp_path, monkeypatch):
    # Cada test tiene su propio MLflow: un archivo en su carpeta temporal
    monkeypatch.setattr(config, "MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/mlflow.db")

    fechas = pd.date_range("2017-01-01", "2019-12-31", freq="D", name="fecha")
    rng = np.random.default_rng(42)
    demanda = 6000 - 400 * (fechas.day_of_week == 6) + rng.normal(0, 30, len(fechas))
    return pd.DataFrame({"demanda": demanda, "pronostico_coes": demanda * 1.01}, index=fechas)
