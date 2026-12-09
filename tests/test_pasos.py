"""Los pasos se pasan archivos entre sí. Este test corre la cadena completa como lo hace
SageMaker: cada paso recibe sus carpetas por argumentos y deja sus salidas en otra carpeta."""
import json

from pipeline import config, evaluate, predict, publicar, train


def test_la_cadena_de_pasos(datos, tmp_path):
    carpeta_datos = tmp_path / "datos"
    carpeta_datos.mkdir()
    datos.to_parquet(carpeta_datos / config.ARCHIVO_DATOS)  # lo que dejaría la ingesta

    train.main(["--datos", str(carpeta_datos), "--modelo", str(tmp_path / "modelo"), "--hasta", "2019-06-01"])
    evaluate.main(["--datos", str(carpeta_datos), "--modelo", str(tmp_path / "modelo"),
                   "--evaluacion", str(tmp_path / "evaluacion")])
    publicar.main(["--modelo", str(tmp_path / "modelo"), "--vigente", str(tmp_path / "vigente")])
    predict.main(["--datos", str(carpeta_datos), "--modelo", str(tmp_path / "vigente"),
                  "--predicciones", str(tmp_path / "predicciones"), "--fecha", "2019-06-01"])

    evaluacion = json.loads((tmp_path / "evaluacion" / config.ARCHIVO_EVALUACION).read_text())
    assert evaluacion["mape"] < 5  # el pipeline lee esta clave para aprobar el modelo
    prediccion = json.loads((tmp_path / "predicciones" / "2019-06-01.json").read_text())
    assert prediccion["modelo"] == "2019-06-01"
