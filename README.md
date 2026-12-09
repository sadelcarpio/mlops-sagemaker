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

**Lo que le falta para un equipo:**

1. **La infraestructura se crea con un script de bash** (`deploy.sh`): 84 líneas de "si no
   existe, créalo". Nadie sabe con certeza qué hay desplegado ni qué cambiará al correrlo otra vez.
2. **MLflow vive en la laptop** (`mlflow.db`): los experimentos no se comparten con el equipo.
3. **El modelo nuevo reemplaza al anterior sin que nadie lo revise.** No hay registro de versiones
   ni aprobación: si el reentrenamiento sale mal, eso es lo que llega a producción.
4. **Desplegar es manual:** alguien corre `deploy.sh` desde su laptop, con sus credenciales.

Este webinar resuelve esos cuatro puntos, uno por etapa.

## El proyecto, paso a paso

Cada etapa es un tag de git. Para ver una etapa: `git checkout <tag>`.
Para ver qué cambió entre dos etapas: `git diff v0-recap v1-terraform`.

| Tag | Qué agrega |
|---|---|
| `v0-recap` | El punto de partida: el sistema final del webinar 1 |
| `v1-terraform` | La infraestructura como código: lo mismo que `deploy.sh`, pero con Terraform |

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

# La demo: simular nov-2019 a jul-2020 día por día (~30 s) -> simulacion_2020.png
uv run python -m pipeline.simular
uv run mlflow ui --backend-store-uri sqlite:///mlflow_simulacion.db   # los reentrenamientos en MLflow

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
| `pipeline/monitor.py` | Compara predicciones con la realidad: error de los últimos 7 días y alerta |
| `pipeline/job_diario.py` | El job de cada día: ingesta, monitoreo, reentrenamiento si hay alerta, predicción |
| `pipeline/aws.py` | Punto de entrada de la Lambda: trae `data/` de S3, corre el job y la devuelve |
| `pipeline/simular.py` | "Viaja en el tiempo": corre el job día por día durante 2020 y grafica |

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
la carpeta `data/` desde S3, descarga los datos de ayer del COES, monitorea, reentrena si hay alerta,
predice y devuelve `data/` a S3. El diagrama se genera con código (`docs/arquitectura.py`): íconos oficiales de AWS, posiciones a mano.

Toda la infraestructura está en `infra/`, escrita en [Terraform](https://developer.hashicorp.com/terraform/install):

| Archivo | Qué crea |
|---|---|
| `infra/main.tf` | El bucket S3 y el repositorio de imágenes (ECR) |
| `infra/lambda.tf` | La Lambda, su rol (con acceso solo a su bucket) y la programación diaria |
| `infra/outputs.tf` | Los valores que necesitamos afuera: el nombre del bucket, la URL del repositorio |

```bash
aws login                 # o aws configure
make desplegar            # crea todo (la primera vez) o actualiza lo que cambió
aws lambda invoke --function-name demanda-sein --cli-read-timeout 310 respuesta.json && cat respuesta.json
make destruir             # borra todo al terminar
```

`make desplegar` tiene 3 pasos porque hay un orden obligado: la Lambda necesita la imagen, y la
imagen necesita el repositorio donde vivir. Por eso primero crea solo el repositorio
(`terraform apply -target=...`, Terraform avisará que es un uso excepcional), luego sube la imagen
y al final crea todo lo demás.

**Terraform vs. el script de bash:**

- **Declarado, no ordenado.** `deploy.sh` decía *qué hacer* ("si no existe el rol, créalo").
  Los archivos `.tf` dicen *cómo debe quedar*; Terraform compara con lo que hay y hace solo lo necesario.
- **`terraform plan` antes de tocar nada.** Muestra qué se va a crear, cambiar o borrar. Cambia
  `memory_size` en `infra/lambda.tf` y corre `terraform -chdir=infra plan`: verás un solo cambio.
- **Sabe qué creó.** Lo guarda en el *estado* (`infra/terraform.tfstate`, fuera de git).
  Por eso `make destruir` borra todo sin una lista a mano como `destroy.sh`.
- **Detecta imágenes nuevas.** La Lambda apunta a la *huella* (digest) de la imagen. Si cambias
  el código y corres `make desplegar`, el plan muestra que la Lambda se actualiza.

> Si todavía tienes desplegado el webinar 1, bórralo antes con su `infra/destroy.sh`: los recursos
> se llaman igual y Terraform no puede crear algo que ya existe.

La Lambda corre la **misma imagen** que se probó en CI (etapa `produccion` del `Dockerfile`).
Costo: prácticamente cero (una ejecución de ~1 minuto al día y unos pocos MB en S3).

**¿Por qué la hora de Lima en el código?** Los servidores en la nube corren en UTC: después de
las 7 pm en Perú, para el servidor ya es "mañana". Este bug apareció de verdad al probar la
Lambda; ahora tiene su test (`tests/test_job_diario.py`).

**El modelo:** la demanda promedio de un día se predice con la de los 14 días anteriores
(`lag_1` ... `lag_14`) y el día de la semana. XGBoost no sabe nada de tiempo: convertimos la
serie en una tabla con `shift()`. Benchmark: el pronóstico oficial del COES.

## Preguntas frecuentes

**¿Por qué monitorear el error y no el drift de los datos?** En series de tiempo la distribución
de los datos cambia siempre (verano vs. invierno): un detector de drift sobre los inputs alertaría
todo el tiempo. Como aquí el valor real llega al día siguiente, medimos directamente lo que importa:
el error. En problemas donde la respuesta tarda meses (por ejemplo, la mora de un crédito), no hay
esa suerte y se vigila el drift de los datos como señal temprana.

**¿Por qué esperar 7 días antes de dar una alerta?** Para no reaccionar a un solo día raro
(un feriado dispara el error de ese día) y darle a cada modelo nuevo una oportunidad justa.

**¿Por qué reentrenar cuando hay alerta y no cada semana?** Reentrenar "a ciegas" cuesta y
puede empeorar un modelo que funcionaba bien. Reentrenar por alerta responde a lo que pasa en el
mundo. En la versión `v3-nuevos-datos` el job reentrenaba cada 7 días: compáralo con `git diff
v3-nuevos-datos v4-monitoreo -- pipeline/job_diario.py`.

**¿Por qué XGBoost falla tanto con la cuarentena?** Los árboles no extrapolan: nunca vieron una
demanda de 4,000 MW y no pueden predecirla. Hasta que se reentrenan con datos nuevos.

## Datos

Los datos no se incluyen en el repositorio: el código los descarga directamente del COES.
Revisa los [términos y condiciones del COES](https://www.coes.org.pe/Portal/Organizacion/TerminosyCondiciones)
antes de cualquier uso comercial o redistribución.
