"""Definición y despliegue de los pipelines de SageMaker."""
import os

# Usamos el SDK v2 a propósito (ver README): sin esto, avisa en cada import que existe la v3
os.environ.setdefault("SAGEMAKER_SUPPRESS_V2_WARNING", "1")
