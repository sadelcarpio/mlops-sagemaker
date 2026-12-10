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
Para ver qué cambió entre dos etapas: `git diff v0-recap v1-sagemaker`.

| Tag | Qué agrega |
|---|---|
| `v0-recap` | El punto de partida: el sistema final del webinar 1 |
| `v1-sagemaker` | `deploy.sh` y la Lambda se reemplazan por Terraform y dos pipelines de SageMaker: un modelo solo se publica si es bueno |
| `v2-mlflow` | MLflow en la nube para todo el equipo: experimentos y registro de modelos con versiones |
| `v3-ci` | Cada PR corre los tests y muestra su `terraform plan`. GitHub entra a AWS sin claves (OIDC) |
| `v4-cd` | Cada merge a main se despliega y entrena solo; el modelo llega a producción cuando una persona lo aprueba |

## Los pipelines

![Arquitectura](docs/arquitectura.png)

La Lambda del webinar 1 hacía todo en un solo job. Ahora hay **dos pipelines de SageMaker**:

```
Entrenamiento:  Ingesta -> Entrenamiento -> Evaluacion -> ¿MAPE <= 5%? -- sí --> Registrar
                                                                     \-- no --> Rechazado
Prediccion:     Ingesta -> Prediccion          (todos los días a las 6:00 am, EventBridge Scheduler)
```

- **Entrenamiento** (a demanda): entrena con los datos hasta una fecha, evalúa el modelo en las
  4 semanas que no vio y **solo si el error es aceptable** lo registra en MLflow como una nueva
  versión del modelo `demanda-sein`, con el alias `candidato`. Si no, la ejecución termina en
  `Rechazado`. En los dos casos el modelo en producción no cambia: para eso, una persona tiene
  que aprobar el candidato (ver [CD](#cd-de-main-a-producción)).
- **Prediccion** (cada día): predice la demanda de hoy con el modelo que tiene el alias
  `produccion` y deja `s3://<bucket>/predicciones/<fecha>.json`.

**Cada paso es un *processing job*:** SageMaker prende una máquina, copia las entradas desde S3,
corre **nuestra imagen** con un comando (`python -m pipeline.train ...`), sube las salidas a S3 y
apaga la máquina. Cada paso es un script de `pipeline/` que también corre en tu laptop:

```bash
uv sync
uv run python -m pipeline.ingest       # 1. descargar datos del COES          -> data/
uv run python -m pipeline.train        # 2. entrenar                           -> data/modelo/
uv run python -m pipeline.evaluate     # 3. evaluar y guardar el experimento   -> data/evaluacion/
uv run python -m pipeline.registrar    # 4. registrar el modelo (alias candidato)
uv run python -m pipeline.promover     # aprobarlo: el candidato pasa a produccion
uv run python -m pipeline.predict      # predecir la demanda de hoy            -> data/predicciones/

uv run mlflow ui --backend-store-uri sqlite:///mlflow.db   # tu MLflow local en http://localhost:5000
```

## El código

| Archivo | Qué hace |
|---|---|
| `pipeline/config.py` | Toda la configuración en un solo lugar, incluidos los nombres de archivo entre pasos |
| `pipeline/ingest.py` | Descarga la demanda cada 30 min del COES y la convierte en un valor por día |
| `pipeline/features.py` | Construye las features. **La misma función** se usa al entrenar y al predecir |
| `pipeline/train.py` | Entrena XGBoost, sin las últimas 4 semanas (quedan para evaluar) |
| `pipeline/evaluate.py` | Mide el error en esas 4 semanas y deja `evaluacion.json` |
| `pipeline/registrar.py` | Registra el modelo aprobado como nueva versión, con el alias `candidato` |
| `pipeline/promover.py` | Pone el candidato en producción (lo corre el CD después de la aprobación) |
| `pipeline/predict.py` | Predice la demanda de un día con el modelo en producción |
| `pipeline/registro.py` | **Todo lo de MLflow:** guardar experimentos, registrar versiones, promover, cargar el modelo en producción |
| `orquestacion/pipelines.py` | **Los dos pipelines de SageMaker**: qué pasos, en qué orden, con qué entradas y salidas |
| `orquestacion/desplegar.py` | Crea o actualiza los pipelines en SageMaker |
| `orquestacion/ejecutar.py` | Ejecuta un pipeline y espera a que termine; falla si el pipeline falla |

## Tests y CI

```bash
make test          # lo mismo que corre GitHub Actions en cada push: lint + tests DENTRO del contenedor
make test-rapido   # lint + tests en tu máquina, sin Docker (para iterar rápido)
```

El `Makefile` es la única fuente de verdad: CI solo llama a `make test`, `make formato` y `make plan`, así que si
pasa en tu máquina, pasa en CI.

El `Dockerfile` tiene dos etapas: `produccion` (la imagen que corren los pasos de SageMaker) y
`tests` (la misma imagen + pytest + el SDK de SageMaker + los tests).

Los tests usan datos sintéticos y no necesitan internet ni AWS:

- `tests/test_modelo.py`: el modelo funciona y **la evaluación usa días que no vio al entrenar**.
- `tests/test_pasos.py`: los pasos encadenados como en SageMaker, cada uno leyendo las carpetas del anterior.
- `tests/test_pipelines.py`: construye la definición de los pipelines (el JSON que recibe SageMaker)
  y verifica, por ejemplo, que `Registrar` solo ocurre si se cumple la condición.

Cada test usa su propio MLflow en un archivo temporal: el mismo código que en la nube, sin AWS.

## En la nube (AWS)

Requisitos: una cuenta de AWS, la [CLI de AWS](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html),
[Terraform](https://developer.hashicorp.com/terraform/install) y Docker.

```bash
aws login                      # o aws configure
make bootstrap GITHUB=usuario/repo   # una sola vez: el bucket del estado y el rol de GitHub Actions
make desplegar                 # infraestructura (Terraform) + imagen (ECR) + pipelines (SageMaker)

make entrenar                  # entrena con los datos hasta hoy: ~10 min (espera a que termine)
make promover                  # pone en producción el modelo que aprobó el pipeline
make predecir                  # predice hoy con el modelo en producción
make mlflow                    # un enlace a la interfaz de MLflow: experimentos y modelos
make entrenar HASTA=2020-04-15 # "viaja en el tiempo": en plena cuarentena el modelo se rechaza

make destruir                  # borra todo al terminar
```

Las ejecuciones se ven en **SageMaker Studio → Pipelines** (el grafo de pasos, sus logs y sus
parámetros) o con `aws sagemaker list-pipeline-executions --pipeline-name demanda-entrenamiento`.
Las predicciones: `aws s3 ls s3://demanda-sein-<cuenta>/predicciones/`.

La infraestructura está en `infra/`, escrita en Terraform:

| Archivo | Qué crea |
|---|---|
| `infra/bootstrap/main.tf` | Lo que va antes que todo, una sola vez: el bucket del estado y el rol de los PRs |
| `infra/main.tf` | El bucket S3 y el repositorio de imágenes (ECR) |
| `infra/sagemaker.tf` | El rol con el que corren los pipelines y la programación diaria de la predicción |
| `infra/mlflow.tf` | La MLflow App del proyecto y el rol con el que guarda los modelos en S3 |
| `infra/outputs.tf` | Los valores que necesitamos afuera: bucket, repositorio, rol, MLflow |

**Quién hace qué:** Terraform crea la infraestructura (bucket, roles, ECR). Los pipelines los
crea `make pipelines` con el SDK de Python (`orquestacion/`), porque se escriben en Python junto al
código del modelo. Docker construye la imagen.

**Terraform vs. el script de bash:**

- **Declarado, no ordenado.** `deploy.sh` decía *qué hacer* ("si no existe el rol, créalo").
  Los archivos `.tf` dicen *cómo debe quedar*; Terraform compara con lo que hay y hace solo lo necesario.
- **`terraform plan` antes de tocar nada.** Muestra qué se va a crear, cambiar o borrar.
- **Sabe qué creó.** Lo guarda en el *estado*, un archivo en S3 (`demanda-sein-terraform-<cuenta>`).
  Por eso `make destruir` borra todo sin una lista a mano como `destroy.sh`.

**Costo:** cada paso usa una `ml.t3.medium` (~US$ 0.05 por hora) durante unos minutos: una
ejecución del pipeline de entrenamiento cuesta menos de un centavo. S3 y ECR: centavos al mes.
La MLflow App es *serverless* y, según AWS, no tiene costo adicional (ojo: los antiguos *MLflow
Tracking Servers* sí se cobran por hora, aunque nadie los use).

> Si todavía tienes desplegado el webinar 1, bórralo antes con su `infra/destroy.sh`: los recursos
> se llaman igual y Terraform no puede crear algo que ya existe.

## MLflow en la nube

En el webinar 1, MLflow era un archivo en la laptop (`mlflow.db`). Ahora el proyecto tiene una
**MLflow App** de SageMaker que comparte todo el equipo (`make mlflow` da el enlace):

- **Experimentos:** cada ejecución del pipeline de entrenamiento deja una corrida con sus
  parámetros, su MAPE y el modelo, **incluidas las rechazadas**. Así se comparan todos los intentos.
- **Modelos:** cada modelo aprobado es una nueva **versión** de `demanda-sein`. El alias
  `candidato` apunta a la última que aprobó el pipeline; el alias `produccion`, a la que usa la
  predicción diaria (desde la v4, una persona aprueba ese paso).

**Volver a la versión anterior** (si el modelo nuevo resulta malo): en la interfaz de MLflow,
mueve el alias `produccion` a la versión anterior. La predicción de mañana ya la usa. No hay que
reentrenar ni desplegar nada.

El código no sabe dónde está MLflow: lo decide la variable `MLFLOW_TRACKING_URI`. En tu laptop es
`sqlite:///mlflow.db`; en SageMaker, el ARN de la MLflow App (lo pone `orquestacion/pipelines.py`).
Para usar el MLflow de la nube desde tu laptop:
`export MLFLOW_TRACKING_URI=$(terraform -chdir=infra output -raw mlflow)`.

## CI: cada PR muestra qué cambiaría en AWS

Antes, desplegar era correr `make desplegar` desde una laptop y esperar que todo saliera bien.
Ahora cada cambio entra por un **pull request**, y en cada PR GitHub Actions
(`.github/workflows/ci.yml`):

1. Corre los tests (`make test`): el código del modelo y la definición de los pipelines.
2. Revisa el formato de Terraform (`make formato`). No lo arregla: si falla, lo arreglas en tu
   máquina con `terraform fmt -recursive infra` y vuelves a hacer push.
3. Corre `terraform plan` contra la cuenta real y **lo comenta en el PR**: quien revisa ve el
   código y también qué va a crear, cambiar o borrar en AWS.

**GitHub entra a AWS sin claves (OIDC).** No hay ningún `AWS_SECRET_ACCESS_KEY` en GitHub.
GitHub firma un token que dice "soy el repo `usuario/repo`, en un PR" (con el ID numérico del
usuario y del repo: si alguien borra el repo y crea otro con el mismo nombre, no hereda el
acceso); AWS lo verifica y le da credenciales que duran una hora, solo para el rol `demanda-sein-github-plan`. Ese rol confía
únicamente en los PRs de este repo y **solo puede leer**: un PR no puede cambiar nada en AWS.

**El estado de Terraform vive en S3.** Hasta la v2 estaba en tu laptop: GitHub Actions no lo
veía, y dos personas desplegando a la vez lo podían corromper. Ahora está en un bucket con
versiones, y `use_lockfile` hace que solo uno pueda aplicar cambios a la vez.

**Lo que va antes que todo (`make bootstrap`).** El bucket del estado y el rol de GitHub no
pueden vivir en el estado que ellos mismos guardan. Están en `infra/bootstrap/`, que se aplica
una sola vez con tu perfil de administrador y guarda su estado en tu laptop.

Para usarlo en tu propio fork:

```bash
make bootstrap GITHUB=usuario/repo                  # una vez
gh variable set AWS_CUENTA --body <id de tu cuenta> # para que el workflow sepa a qué rol entrar
```

> Si ya desplegaste la v2, tu estado está en `infra/terraform.tfstate`. Para moverlo al bucket:
> `terraform -chdir=infra init -migrate-state -backend-config=bucket=demanda-sein-terraform-<cuenta>`

## CD: de main a producción

Cuando un PR se aprueba y llega a main, GitHub Actions (`.github/workflows/cd.yml`) hace solo lo
que antes hacíamos a mano:

```
tests -> desplegar -> entrenar -> [una persona aprueba] -> promover
```

1. **tests:** otra vez `make test`, ahora sobre el código que quedó en main.
2. **desplegar:** `terraform apply`, la imagen a ECR y los pipelines. La imagen se etiqueta con
   el commit (`demanda-sein:7542ebb`): cada pipeline dice exactamente qué código corre, y volver
   atrás es desplegar el commit anterior.
3. **entrenar:** ejecuta el pipeline de entrenamiento con el código nuevo y espera a que termine.
   Si el modelo se rechaza, el CD se detiene aquí y producción no cambia.
4. **promover:** el modelo aprobado por el pipeline quedó en MLflow como `candidato`. Este job usa
   el *environment* `produccion` de GitHub, que **espera a que una persona lo apruebe** (en la
   pestaña Actions). Recién entonces el alias `produccion` pasa a esa versión y la predicción del
   día siguiente ya la usa.

Hay dos controles: uno automático (el MAPE, en el pipeline) y uno humano (la aprobación, en
GitHub). Quien aprueba puede mirar antes el experimento en MLflow (`make mlflow`).

**De dónde salió cada modelo.** Cada experimento en MLflow tiene dos etiquetas: `commit` (el
código y la imagen con que se entrenó) y `ejecucion` (la ejecución del pipeline en SageMaker, con
sus logs). Desde una versión del modelo se llega a su corrida, y de ahí al commit en GitHub.

| Qué | Dónde queda |
|---|---|
| Parámetros, métricas, modelo, commit y ejecución | MLflow (experimento y versión del modelo) |
| Quién aprobó el paso a producción, y cuándo | GitHub Actions (environment `produccion`) |
| Qué cambió en la infraestructura | El PR (comentario del plan) |
| Los pasos de cada ejecución y sus logs | SageMaker Pipelines y CloudWatch |
| Las predicciones, con la versión del modelo que las hizo | S3 (`predicciones/<fecha>.json`) |

**Los permisos.** El CD usa el rol `demanda-sein-github-despliegue`, que solo confía en la rama
`main` y en el environment `produccion`. Como Terraform crea roles de IAM, ese rol necesita
permisos de administrador: lo que lo protege es **quién puede llegar a main**. Por eso conviene
proteger la rama (Settings → Rules): solo por PR, con los checks de CI en verde.

Para usarlo en tu propio fork, además de lo de la v3: crea el environment `produccion` en
Settings → Environments, con tu usuario como *required reviewer* y solo la rama `main`.

## Preguntas frecuentes

**¿Por qué el pipeline de entrenamiento puede rechazar un modelo?** En el webinar 1 el modelo
nuevo reemplazaba al anterior sin revisión. Ahora tiene que pasar una prueba: su error en las 4
semanas que no vio debe ser de 5% o menos (el parámetro `UmbralMape`). Pruébalo con
`make entrenar HASTA=2020-04-15`: esas 4 semanas son la cuarentena, el modelo se equivoca ~20% y
el pipeline termina en `Rechazado`.

**¿Por qué se publica el modelo que se evaluó, y no uno reentrenado con todos los datos?**
Porque lo que se aprobó debe ser exactamente lo que llega a producción. Si después de evaluar
reentrenáramos con las 4 semanas extra, publicaríamos un modelo que nadie evaluó.

**¿Por qué todos los pasos son processing jobs, incluso el entrenamiento?** SageMaker tiene
también *training jobs*, pensados para GPUs, entrenamiento distribuido o búsqueda de
hiperparámetros. Aquí no hace falta nada de eso, y así cada paso funciona igual: nuestra imagen
+ un comando.

**¿Por qué la ingesta descarga todo el histórico cada vez?** Son ~30 segundos y así cada
ejecución es independiente: no depende de lo que dejó la anterior.

**¿Por qué el SDK v2 de SageMaker y no el v3?** La v3 cambió buena parte de la API y, al
preparar este webinar, todavía tenía errores al definir pipelines con processing jobs. La v2
sigue recibiendo actualizaciones y es la que usan casi todos los ejemplos que encontrarás.

**¿Por qué la hora de Lima en el código?** Los servidores en la nube corren en UTC: después de
las 7 pm en Perú, para el servidor ya es "mañana" (`config.hoy()`, con su test).

**¿Qué pasó con el monitoreo del webinar 1?** Queda fuera de este webinar, que se enfoca en la
infraestructura y el despliegue. La idea es la misma: si el error de la última semana supera el
umbral, ejecutar el pipeline de entrenamiento.

**¿El ID de la cuenta de AWS es un secreto?** No: AWS lo dice explícitamente, y aparece en
cada ARN del `terraform plan` que se comenta en los PRs. Lo que protege la cuenta son los roles y
en quién confían. Igual no está escrito en el código (`vars.AWS_CUENTA`), para que el repo
funcione en cualquier cuenta.

**¿Por qué no se promueve solo, si ya pasó el umbral del MAPE?** El umbral detecta un modelo
claramente malo, pero no todo: un cambio en los datos, una semana atípica, una métrica que mira
otra cosa. Con la aprobación, alguien responde por cada versión que llega a producción. Si el
equipo confía en el umbral, quitar el environment del job `promover` lo vuelve automático.

**¿Por qué el CD reentrena en cada merge?** Porque cambiar el código (features, parámetros,
dependencias) cambia el modelo, y ese modelo tiene que pasar por el mismo umbral y la misma
aprobación. Cuesta menos de un centavo.

**¿Por qué XGBoost falla tanto con la cuarentena?** Los árboles no extrapolan: nunca vieron una
demanda de 4,000 MW y no pueden predecirla. Hasta que se reentrenan con datos nuevos.

## Datos

Los datos no se incluyen en el repositorio: el código los descarga directamente del COES.
Revisa los [términos y condiciones del COES](https://www.coes.org.pe/Portal/Organizacion/TerminosyCondiciones)
antes de cualquier uso comercial o redistribución.
