"""Paso 3 - Evaluación: el error del modelo en las semanas de validación, que no vio al entrenar.

Deja evaluacion.json. En SageMaker, el pipeline lee el MAPE de ese archivo para decidir si el
modelo se aprueba (ver orquestacion/pipelines.py).

Uso:
    uv run python -m pipeline.evaluate
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from pipeline import config
from pipeline.features import FEATURES, crear_features
from pipeline.train import cargar_modelo, inicio_validacion


def mape(real, prediccion) -> float:
    """Error porcentual absoluto medio."""
    return float(((real - prediccion).abs() / real).mean() * 100)


def evaluar(diario: pd.DataFrame, modelo, hasta: pd.Timestamp) -> dict:
    df = crear_features(diario[diario.index < hasta]).dropna(subset=FEATURES + ["demanda"])
    valid = df[df.index >= inicio_validacion(hasta)]
    return {
        "mape": mape(valid["demanda"], modelo.predict(valid[FEATURES])),
        "mape_coes": mape(valid["demanda"], valid["pronostico_coes"]),  # el benchmark
        "dias": len(valid),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", type=Path, default=Path("data"))
    parser.add_argument("--modelo", type=Path, default=Path("data/modelo"))
    parser.add_argument("--evaluacion", type=Path, default=Path("data/evaluacion"), help="carpeta de salida")
    args = parser.parse_args(argv)

    diario = pd.read_parquet(args.datos / config.ARCHIVO_DATOS)
    modelo, metadata = cargar_modelo(args.modelo)
    metricas = evaluar(diario, modelo, pd.Timestamp(metadata["entrenado_hasta"]))

    args.evaluacion.mkdir(parents=True, exist_ok=True)
    (args.evaluacion / config.ARCHIVO_EVALUACION).write_text(json.dumps(metricas, indent=2))
    if config.MLFLOW_TRACKING_URI:
        from pipeline.registro import registrar_en_mlflow
        registrar_en_mlflow(metadata, metricas)
    print(f"[evaluate] MAPE validación {metricas['mape']:.2f}% (COES {metricas['mape_coes']:.2f}%) "
          f"en {metricas['dias']} días")


if __name__ == "__main__":
    main()
