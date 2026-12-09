"""Paso 4 - Publicar: el modelo aprobado pasa a ser el modelo vigente, el que usa la predicción.

Solo copia la carpeta del modelo. En SageMaker, lo que este paso deja en --vigente se sube a
s3://<bucket>/modelo-vigente/, de donde lo lee el pipeline de predicción cada día.

Uso:
    uv run python -m pipeline.publicar
"""
import argparse
import shutil
from pathlib import Path


def publicar(modelo: Path, vigente: Path) -> None:
    shutil.copytree(modelo, vigente, dirs_exist_ok=True)
    print(f"[publicar] {modelo} -> {vigente}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo", type=Path, default=Path("data/modelo"))
    parser.add_argument("--vigente", type=Path, default=Path("data/modelo-vigente"), help="carpeta de salida")
    args = parser.parse_args(argv)
    publicar(args.modelo, args.vigente)


if __name__ == "__main__":
    main()
