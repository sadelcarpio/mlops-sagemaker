from datetime import UTC, date, datetime

import pandas as pd

from pipeline import config, job_diario
from pipeline.train import cargar_modelo


def test_hoy_usa_la_hora_de_lima():
    # 20 de noviembre a las 2 am en UTC = 19 de noviembre a las 9 pm en Lima
    assert config.hoy(datetime(2026, 11, 20, 2, 0, tzinfo=UTC)) == date(2026, 11, 19)


def test_el_primer_dia_entrena_y_despues_solo_predice(datos):
    for hoy in pd.date_range("2019-06-01", "2019-06-10"):
        job_diario.correr(hoy, ingestar_datos=False)

    assert cargar_modelo()[1]["entrenado_hasta"] == "2019-06-01"  # entrenó una sola vez
    predicciones = pd.read_parquet(config.ruta(config.ARCHIVO_PREDICCIONES))
    assert len(predicciones) == 10  # una predicción por día
