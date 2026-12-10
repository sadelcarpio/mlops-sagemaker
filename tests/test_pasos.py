"""Los pasos se pasan archivos entre sí. Este test corre la cadena completa como lo hace
SageMaker: cada paso recibe sus carpetas por argumentos y deja sus salidas en otra carpeta."""
import json

import mlflow
import pytest
from mlflow.exceptions import MlflowException

from pipeline import config, evaluate, predict, promover, registrar, train
from pipeline.registro import cargar_modelo_en_produccion


def test_la_cadena_de_pasos(datos, tmp_path):
    carpeta_datos = tmp_path / "datos"
    carpeta_datos.mkdir()
    datos.to_parquet(carpeta_datos / config.ARCHIVO_DATOS)  # lo que dejaría la ingesta

    train.main(["--datos", str(carpeta_datos), "--modelo", str(tmp_path / "modelo"), "--hasta", "2019-06-01"])
    evaluate.main(["--datos", str(carpeta_datos), "--modelo", str(tmp_path / "modelo"),
                   "--evaluacion", str(tmp_path / "evaluacion")])
    registrar.main(["--evaluacion", str(tmp_path / "evaluacion")])
    with pytest.raises(MlflowException):  # registrado como "candidato", todavía no en producción
        cargar_modelo_en_produccion()
    promover.main()  # la aprobación
    predict.main(["--datos", str(carpeta_datos), "--predicciones", str(tmp_path / "predicciones"),
                  "--fecha", "2019-06-01"])

    evaluacion = json.loads((tmp_path / "evaluacion" / config.ARCHIVO_EVALUACION).read_text())
    assert evaluacion["mape"] < 5  # el pipeline lee esta clave para aprobar el modelo
    prediccion = json.loads((tmp_path / "predicciones" / "2019-06-01.json").read_text())
    assert prediccion["version_modelo"] == 1  # la primera versión registrada
    corrida = mlflow.get_run(mlflow.search_runs(output_format="list")[0].info.run_id)
    assert corrida.data.tags["commit"] == "local"  # en tu laptop; en SageMaker, el commit de la imagen
