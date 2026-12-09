"""Predicción: la demanda promedio de un día, con el modelo vigente.

Deja un archivo por día: predicciones/2026-12-09.json. En SageMaker esa carpeta se sube a
s3://<bucket>/predicciones/, así que ahí se acumula el historial.

Uso:
    uv run python -m pipeline.predict                     # hoy
    uv run python -m pipeline.predict --fecha 2020-03-20
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from pipeline import config
from pipeline.features import features_para
from pipeline.train import cargar_modelo


def predecir(diario: pd.DataFrame, modelo, fecha: pd.Timestamp) -> float:
    X = features_para(diario, fecha)
    if X.isna().any(axis=None):
        raise ValueError(f"Faltan datos de los {config.N_LAGS} días anteriores a {fecha:%Y-%m-%d}")
    return float(modelo.predict(X)[0])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", type=Path, default=Path("data"))
    parser.add_argument("--modelo", type=Path, default=Path("data/modelo-vigente"))
    parser.add_argument("--predicciones", type=Path, default=Path("data/predicciones"), help="carpeta de salida")
    parser.add_argument("--fecha", default="hoy")
    args = parser.parse_args(argv)

    diario = pd.read_parquet(args.datos / config.ARCHIVO_DATOS)
    modelo, metadata = cargar_modelo(args.modelo)
    fecha = config.fecha(args.fecha)
    prediccion = predecir(diario, modelo, fecha)

    args.predicciones.mkdir(parents=True, exist_ok=True)
    resultado = {"fecha": f"{fecha:%Y-%m-%d}", "prediccion_mw": round(prediccion, 1),
                 "modelo": metadata["entrenado_hasta"]}
    (args.predicciones / f"{fecha:%Y-%m-%d}.json").write_text(json.dumps(resultado, indent=2))
    print(f"[predict] {fecha:%Y-%m-%d}: {prediccion:,.0f} MW")


if __name__ == "__main__":
    main()
