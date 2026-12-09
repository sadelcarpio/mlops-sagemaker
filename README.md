# MLOps en AWS: SageMaker Pipelines, Terraform y CI/CD

Proyecto del webinar 2. Partimos del sistema del [webinar 1](https://github.com/sadelcarpio/mlops-webinar)
(pronóstico de la demanda eléctrica del Perú con datos del [COES](https://www.coes.org.pe/Portal/portalinformacion/demanda))
y lo llevamos a la forma en que lo opera un equipo en AWS: infraestructura como código, pipelines de
SageMaker, un registro de modelos y CI/CD.

## Recap: dónde nos quedamos

![Simulación 2020](simulacion_2020.png)

**El problema:** predecir la demanda eléctrica promedio de mañana en el SEIN. **El modelo:** XGBoost
con la demanda de los 14 días anteriores. Error típico: ~2-3%, similar al pronóstico oficial del COES.

**La historia:** el 16 de marzo de 2020 empieza la cuarentena, la demanda cae ~38% en una semana y
el modelo se equivoca hasta 20%. El monitoreo lo detecta y el sistema se reentrena solo.

En el webinar 1 lo construimos en 5 etapas:

| Etapa | Qué agregó |
|---|---|
| Notebook | El modelo: exploración, features, entrenamiento, evaluación |
| Código modular | Scripts separados (`pipeline/`) + registro de experimentos con MLflow |
| Tests y CI | Tests que corren en un contenedor en cada push (GitHub Actions) |
| Nuevos datos | Un job diario en AWS Lambda: trae los datos nuevos y predice solo |
| Monitoreo | Mide el error de cada día y reentrena cuando el modelo falla |

**Este webinar parte de lo esencial:** un modelo que se entrena y predice todos los días. El
monitoreo y el reentrenamiento automático quedan fuera del código: el foco aquí es **cómo se
despliega y se opera un modelo en AWS**. Al final vemos cómo se volverían a conectar.

**Lo que le falta para un equipo:**

1. **La infraestructura se crea con un script de bash** (`infra/deploy.sh`): 84 líneas de "si no
   existe, créalo". Nadie sabe con certeza qué hay desplegado ni qué cambiará al correrlo otra vez.
2. **MLflow vive en la laptop** (`mlflow.db`): los experimentos no se comparten con el equipo.
3. **El modelo que alguien entrena es el que llega a producción, sin revisión.** No hay registro
   de versiones ni aprobación: si un entrenamiento sale mal, eso es lo que predice al día siguiente.
4. **Desplegar es manual:** alguien corre `deploy.sh` desde su laptop, con sus credenciales.

Este webinar resuelve esos cuatro puntos, uno por etapa.

## Cómo correrlo

Requisitos: Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync

# El notebook original
uv run jupyter lab notebooks/01_modelo_demanda.ipynb

# El pipeline, paso a paso
uv run python -m pipeline.ingest       # 1. descargar datos del COES (la 1ra vez, todo desde 2016)
uv run python -m pipeline.train        # 2. entrenar (y registrar en MLflow)
uv run python -m pipeline.predict      # 3. predecir la demanda de hoy

# O todo junto, como corre cada día en la nube
uv run python -m pipeline.job_diario

# Ver los experimentos (parámetros y métricas de cada entrenamiento) en http://localhost:5000
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## El código

| Archivo | Qué hace |
|---|---|
| `pipeline/config.py` | Toda la configuración en un solo lugar |
| `pipeline/ingest.py` | Descarga la demanda cada 30 min del COES y la convierte en un valor por día |
| `pipeline/features.py` | Construye las features. **La misma función** se usa al entrenar y al predecir |
| `pipeline/train.py` | Entrena XGBoost con validación temporal y guarda el modelo |
| `pipeline/registro.py` | Registra parámetros y métricas de cada entrenamiento en MLflow, para comparar experimentos |
| `pipeline/predict.py` | Predice la demanda de un día y guarda la predicción |
| `pipeline/job_diario.py` | El job de cada día: ingesta, entrenamiento (solo la primera vez) y predicción |
| `pipeline/aws.py` | Punto de entrada de la Lambda: trae `data/` de S3, corre el job y la devuelve |

## Tests y CI

```bash
make test          # lo mismo que corre GitHub Actions en cada push: lint + tests DENTRO del contenedor
make test-rapido   # lint + tests en tu máquina, sin Docker (para iterar rápido)
```

El `Makefile` es la única fuente de verdad: CI solo llama a `make test`, así que si pasa en tu
máquina, pasa en CI.

El `Dockerfile` tiene dos etapas: `produccion` (solo lo necesario para correr el pipeline) y
`tests` (la misma imagen + pytest + los tests). Así probamos exactamente lo que se despliega.

Los tests (`tests/`) usan datos sintéticos, no necesitan internet y verifican lo que más duele
si se rompe: que el dato de las 00:00 vaya al día correcto, que las features nunca usen el día que
se quiere predecir, y que entrenar y predecir funcionen de punta a punta.

## En la nube (AWS)

![Arquitectura](docs/arquitectura.png)

Todos los días a las 6:00 am (hora de Lima), EventBridge Scheduler invoca la Lambda. La Lambda trae
la carpeta `data/` desde S3, descarga los datos de ayer del COES, predice y devuelve `data/` a S3. El diagrama se genera con código (`docs/arquitectura.py`): íconos oficiales de AWS, posiciones a mano.

```bash
aws login                 # o aws configure
./infra/deploy.sh         # crea el bucket, la imagen, la Lambda, los roles y la programación diaria
aws lambda invoke --function-name demanda-sein --cli-read-timeout 310 respuesta.json && cat respuesta.json
./infra/destroy.sh        # borra todo al terminar
```

La Lambda corre la **misma imagen** que se probó en CI (etapa `produccion` del `Dockerfile`).
Costo: prácticamente cero (una ejecución de ~1 minuto al día y unos pocos MB en S3).

**¿Por qué la hora de Lima en el código?** Los servidores en la nube corren en UTC: después de
las 7 pm en Perú, para el servidor ya es "mañana". Este bug apareció de verdad al probar la
Lambda; ahora tiene su test (`tests/test_job_diario.py`).

**El modelo:** la demanda promedio de un día se predice con la de los 14 días anteriores
(`lag_1` ... `lag_14`) y el día de la semana. XGBoost no sabe nada de tiempo: convertimos la
serie en una tabla con `shift()`. Benchmark: el pronóstico oficial del COES.

## Preguntas frecuentes

**¿Qué pasó con el monitoreo del webinar 1?** Queda fuera de este webinar, que se enfoca en
desplegar y operar el modelo en AWS. La idea sigue igual: medir el error de cada día (el valor
real llega al día siguiente) y reentrenar cuando supera un umbral. Al final vemos dónde encajaría.

**¿Por qué XGBoost falla tanto con la cuarentena?** Los árboles no extrapolan: nunca vieron una
demanda de 4,000 MW y no pueden predecirla. Hasta que se reentrenan con datos nuevos.

## Datos

Los datos no se incluyen en el repositorio: el código los descarga directamente del COES.
Revisa los [términos y condiciones del COES](https://www.coes.org.pe/Portal/Organizacion/TerminosyCondiciones)
antes de cualquier uso comercial o redistribución.
