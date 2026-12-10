"""Paso 3 - Evaluación: el error del modelo en las semanas de validación, que no vio al entrenar.

Registra el experimento en MLflow (aunque el modelo después se rechace) y deja evaluacion.json.
En SageMaker, el pipeline lee el MAPE de ese archivo para decidir si el modelo se aprueba
(ver orquestacion/pipelines.py).

Uso:
    uv run python -m pipeline.evaluate
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from pipeline import config
from pipeline.features import FEATURES, crear_features
from pipeline.registro import registrar_experimento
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
    parser.add_argument("--commit", default="local", help="el commit del código (lo pasa el pipeline)")
    parser.add_argument("--ejecucion", default="local", help="la ejecución del pipeline (lo pasa el pipeline)")
    args = parser.parse_args(argv)

    diario = pd.read_parquet(args.datos / config.ARCHIVO_DATOS)
    modelo, metadata = cargar_modelo(args.modelo)
    metricas = evaluar(diario, modelo, pd.Timestamp(metadata["entrenado_hasta"]))

    modelo_uri = registrar_experimento(modelo, metadata, metricas,
                                       etiquetas={"commit": args.commit, "ejecucion": args.ejecucion})

    args.evaluacion.mkdir(parents=True, exist_ok=True)
    evaluacion = {**metricas, "modelo_uri": modelo_uri}  # el paso Registrar necesita saber qué modelo es
    (args.evaluacion / config.ARCHIVO_EVALUACION).write_text(json.dumps(evaluacion, indent=2))
    print(f"[evaluate] MAPE validación {metricas['mape']:.2f}% (COES {metricas['mape_coes']:.2f}%) "
          f"en {metricas['dias']} días")


if __name__ == "__main__":
    main()
