from datetime import UTC, date, datetime

import pandas as pd

from pipeline import config
from pipeline.evaluate import evaluar
from pipeline.features import FEATURES, crear_features
from pipeline.predict import predecir
from pipeline.train import entrenar

HASTA = pd.Timestamp("2019-06-01")


def test_entrenar_evaluar_y_predecir(datos):
    modelo = entrenar(datos, HASTA)
    assert evaluar(datos, modelo, HASTA)["mape"] < 5  # los datos sintéticos son fáciles de predecir

    real = datos.loc[HASTA, "demanda"]
    assert abs(predecir(datos, modelo, HASTA) - real) / real < 0.05


def test_la_evaluacion_usa_dias_que_el_modelo_no_vio(datos):
    """Si cambiamos la demanda de las semanas de validación, el modelo entrenado es el mismo."""
    modificado = datos.copy()
    modificado.loc["2019-05-10":"2019-05-31", "demanda"] *= 2
    X = crear_features(datos).dropna().loc["2018", FEATURES]
    assert (entrenar(datos, HASTA).predict(X) == entrenar(modificado, HASTA).predict(X)).all()


def test_la_evaluacion_son_las_ultimas_semanas(datos):
    metricas = evaluar(datos, entrenar(datos, HASTA), HASTA)
    assert metricas["dias"] == config.DIAS_VALIDACION


def test_hoy_usa_la_hora_de_lima():
    # 20 de noviembre a las 2 am en UTC = 19 de noviembre a las 9 pm en Lima
    assert config.hoy(datetime(2026, 11, 20, 2, 0, tzinfo=UTC)) == date(2026, 11, 19)
