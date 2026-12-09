"""Promover: el modelo "candidato" pasa a producción (el alias "produccion" apunta a su versión).

No es un paso del pipeline: lo corre GitHub Actions DESPUÉS de que una persona lo aprueba
(environment "produccion"), o tú a mano con `make promover`. Desde ese momento la predicción
diaria usa este modelo.

Uso:
    uv run python -m pipeline.promover
"""
from pipeline.registro import CANDIDATO, MODELO, PRODUCCION, promover_candidato


def main() -> None:
    version = promover_candidato()
    print(f"[promover] {MODELO} versión {version}: '{CANDIDATO}' -> '{PRODUCCION}'")


if __name__ == "__main__":
    main()
