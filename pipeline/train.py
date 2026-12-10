"""Paso 2 - Entrenamiento: XGBoost con la demanda de los últimos 14 días.

Las últimas DIAS_VALIDACION semanas antes de `hasta` NO se usan para entrenar: quedan reservadas
para el paso de evaluación. Así el modelo que se evalúa es exactamente el que se publica.

Uso:
    uv run python -m pipeline.train                     # con todos los datos hasta hoy
    uv run python -m pipeline.train --hasta 2020-04-15  # como si hoy fuera esa fecha
"""
import argparse
import json
from pathlib import Path

import pandas as pd
import xgboost as xgb

from pipeline import config
from pipeline.features import FEATURES, crear_features


def inicio_validacion(hasta: pd.Timestamp) -> pd.Timestamp:
    return hasta - pd.Timedelta(days=config.DIAS_VALIDACION)


def entrenar(diario: pd.DataFrame, hasta: pd.Timestamp) -> xgb.XGBRegressor:
    desde = hasta - pd.DateOffset(years=config.ANIOS_ENTRENAMIENTO)
    df = crear_features(diario[diario.index < inicio_validacion(hasta)]).dropna(subset=FEATURES + ["demanda"])
    df = df[df.index >= desde]
    return xgb.XGBRegressor(**config.PARAMS_XGB).fit(df[FEATURES], df["demanda"])


def guardar_modelo(modelo: xgb.XGBRegressor, metadata: dict, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    modelo.save_model(carpeta / config.ARCHIVO_MODELO)
    (carpeta / config.ARCHIVO_METADATA).write_text(json.dumps(metadata, indent=2))


def cargar_modelo(carpeta: Path) -> tuple[xgb.XGBRegressor, dict]:
    modelo = xgb.XGBRegressor()
    modelo.load_model(carpeta / config.ARCHIVO_MODELO)
    metadata = json.loads((carpeta / config.ARCHIVO_METADATA).read_text())
    return modelo, metadata


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", type=Path, default=Path("data"))
    parser.add_argument("--modelo", type=Path, default=Path("data/modelo"), help="carpeta de salida")
    parser.add_argument("--hasta", default="hoy", help="fecha de corte, por ejemplo 2020-04-15")
    args = parser.parse_args(argv)

    diario = pd.read_parquet(args.datos / config.ARCHIVO_DATOS)
    hasta = config.fecha(args.hasta)
    modelo = entrenar(diario, hasta)
    guardar_modelo(modelo, {"entrenado_hasta": f"{hasta:%Y-%m-%d}"}, args.modelo)
    print(f"[train] modelo entrenado con datos hasta {inicio_validacion(hasta):%Y-%m-%d} "
          f"(validación: {config.DIAS_VALIDACION} días hasta {hasta:%Y-%m-%d})")


if __name__ == "__main__":
    main()
