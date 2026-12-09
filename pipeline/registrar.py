"""Paso 4 - Registrar: el modelo aprobado entra al registro de modelos de MLflow como una nueva
versión de "demanda-sein", y el alias "produccion" pasa a apuntar a ella.

Desde ese momento la predicción diaria usa este modelo.

Uso:
    uv run python -m pipeline.registrar
"""
import argparse
import json
from pathlib import Path

from pipeline import config
from pipeline.registro import ALIAS, MODELO, registrar_modelo


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluacion", type=Path, default=Path("data/evaluacion"))
    args = parser.parse_args(argv)

    evaluacion = json.loads((args.evaluacion / config.ARCHIVO_EVALUACION).read_text())
    version = registrar_modelo(evaluacion["modelo_uri"])
    print(f"[registrar] {MODELO} versión {version} (MAPE {evaluacion['mape']:.2f}%) -> alias '{ALIAS}'")


if __name__ == "__main__":
    main()
