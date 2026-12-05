# Precio justo de vuelos

Producto de datos de punta a punta. Estima cuánto **debería** costar un vuelo según sus características, señala las **ofertas** (opciones que cuestan claramente menos de lo esperado) y aconseja si conviene **comprar ya o esperar**.

Trabajo final de la Ruta Avanzada del Diplomado de Análisis de Datos y Machine Learning en Python, Facultad de Ciencias Exactas y Naturales, Universidad de Antioquia (2026).

- **Artículo:** [reports/articulo.pdf](reports/articulo.pdf), 3 páginas.
- **Datos:** 300 153 opciones reales de vuelo ([licencia CC0](datalake/raw/LEEME.md)).
- **Modelo servido:** XGBoost ajustado con Optuna.

## Cómo ejecutarlo

Solo hace falta Docker con Compose.

```bash
git clone https://github.com/NatoRemolina/recomendador-vuelos.git
cd recomendador-vuelos
docker compose up --build
```

No hay que copiar ningún `.env`: cada variable tiene valor por omisión. El primer arranque tarda unos minutos (construye tres imágenes y carga 300 153 filas en PostgreSQL). Después:

| Qué | Dónde |
|---|---|
| Interfaz y tablero | <http://localhost:8501> |
| API y documentación interactiva | <http://localhost:8000/docs> |
| PostgreSQL | `localhost:5434`, usuario `vuelos`, clave `vuelos-local`, base `vuelos` |

Si un puerto está ocupado, cámbialo al levantar, por ejemplo `API_PUERTO=8010 FRONTEND_PUERTO=8511 docker compose up --build`. Para apagar: `docker compose down`; los datos de la base se conservan, y para borrarlos se añade `-v`.

## Pregunta, hipótesis y resultado

**Pregunta:** ¿se puede estimar el precio justo de un vuelo que el modelo no ha visto, con un error útil para señalar ofertas y aconsejar cuándo comprar?

| Hipótesis | Resultado en 313 vuelos que ningún modelo vio |
|---|---|
| **H1.** Un modelo aprendido reduce el error de la línea base (mediana por ruta, clase y escalas) | **Se sostiene.** El MAE baja un 29 % (IC 95 %: 23 % a 35 %): de 4 304 a 3 057 rupias. El error porcentual medio es del 16 % |
| **H2.** El mismo vuelo cuesta más si se compra con 1 a 3 días de anticipación que con 15 a 49 | **Se sostiene.** En clase económica cuesta 2,52 veces más (IC 95 %: 2,46 a 2,59); en ejecutiva, 1,16 veces |

| Método | MAE validación (5 pliegues) | MAE prueba [IC 95 %] | MAPE | R² |
|---|---|---|---|---|
| Línea base | 4 045 ± 184 | 4 304 [3 820; 4 808] | 26,5 % | 0,901 |
| Ridge | 4 766 ± 142 | 5 332 [4 807; 5 715] | 23,9 % | 0,837 |
| Random Forest | 2 909 ± 196 | 3 340 [2 864; 3 758] | 16,2 % | 0,934 |
| XGBoost | 2 968 ± 139 | 3 345 [2 939; 3 697] | 16,3 % | 0,936 |
| **XGBoost + Optuna** | **2 870 ± 101** | **3 057 [2 687; 3 381]** | **16,0 %** | **0,947** |

**Validación honesta.** Cada vuelo aparece una vez por día de anticipación, así que toda la evaluación agrupa por vuelo: ningún vuelo está a la vez en entrenamiento y en prueba. Con pliegues al azar, el mismo modelo reportaría un MAE de 2 133 en vez de 2 870, un 26 % de optimismo falso. El detalle está en el [artículo](reports/articulo.pdf) y en los [cuadernos](notebooks/).

## Arquitectura

```mermaid
flowchart LR
  U[Persona en el navegador] --> F["Frontend · Streamlit<br/>Precio justo · Ofertas · Tablero"]
  F -->|JSON| A["API · FastAPI<br/>/health /predict /predict/curva<br/>/recomendar /datos /metricas /docs"]
  A -->|SQL| B[("PostgreSQL 17<br/>vuelos · predicciones · modelos")]
  E["ETL<br/>datalake/raw → processed → BD"] --> B
  M["models/<br/>modelo.joblib · ficha.json<br/>precio_esperado.parquet"] --> A
  M --> E
  T["Entrenamiento fuera de línea<br/>make entrenar · Optuna · MLflow · SHAP"] --> M
```

| Servicio | Qué hace |
|---|---|
| `db` | PostgreSQL 17 con volumen persistente y `healthcheck` |
| `etl` | Corre una vez al levantar. Lee el CSV, lo valida y traduce, le une el precio esperado de cada opción, lo carga en la base y registra la ficha del modelo. Es idempotente: si la base ya está igual, no hace nada |
| `api` | Carga el modelo al iniciar, valida la entrada con Pydantic y registra cada predicción con su versión y su tiempo en la tabla `predicciones`. Responde 503 si no hay modelo |
| `frontend` | Interfaz con tres pestañas que solo habla con la API |

Cada servicio arranca cuando el anterior está sano (`depends_on`). El entrenamiento no corre en Docker: es un paso fuera de línea que deja el modelo versionado en `models/`.

### Endpoints principales

| Método y ruta | Para qué |
|---|---|
| `GET /health` | Estado de la base, filas cargadas, versión del modelo |
| `POST /predict` | Precio esperado de un vuelo e intervalo del 80 % |
| `POST /predict/curva` | Precio esperado para cada anticipación (1 a 49 días) y consejo de comprar o esperar |
| `POST /recomendar` | Opciones de una ruta, clase y anticipación, ordenadas por descuento frente a lo esperado |
| `GET /datos` | Catálogo paginado con filtros |
| `GET /datos/resumen` | Agregados para el tablero |
| `GET /metricas` | Ficha del modelo servido y uso registrado de la API |

Ejemplo:

```bash
curl -X POST localhost:8000/predict -H 'content-type: application/json' -d '{
  "aerolinea": "Vistara", "origen": "Delhi", "destino": "Mumbai", "salida": "mañana",
  "llegada": "tarde", "escalas": 0, "clase": "economica", "duracion_h": 2.25, "dias_anticipacion": 10}'
# {"precio_esperado":6667,"intervalo_80":[5152,8617],"moneda":"INR","version_modelo":"1.0.0+202612050324","prediccion_id":1}
```

## Capturas

| Precio justo | Ofertas |
|---|---|
| ![Precio justo](reports/capturas/01_precio_justo.jpg) | ![Ofertas](reports/capturas/02_ofertas.jpg) |
| **Tablero: datos** | **Tablero: modelo** |
| ![Tablero, datos](reports/capturas/03_tablero_datos.jpg) | ![Tablero, modelo](reports/capturas/04_tablero_modelo.jpg) |

## Ciclo de punta a punta

1. **Pregunta e hipótesis:** se plantean en este README y en el artículo.
2. **Ingesta:** [`src/vuelos/datos.py`](src/vuelos/datos.py) y [`src/vuelos/etl.py`](src/vuelos/etl.py) llevan el CSV de `datalake/raw/` a `datalake/processed/` y a PostgreSQL.
3. **Exploración:** en [`notebooks/01_eda.ipynb`](notebooks/01_eda.ipynb).
4. **Modelado:**
   - [`src/vuelos/modelos.py`](src/vuelos/modelos.py) tiene la línea base, Ridge, Random Forest y XGBoost.
   - [`src/vuelos/entrenar.py`](src/vuelos/entrenar.py) hace la validación cruzada agrupada, Optuna y MLflow.
   - Cuaderno: [`notebooks/02_modelado.ipynb`](notebooks/02_modelado.ipynb).
5. **Evaluación:**
   - [`src/vuelos/evaluar.py`](src/vuelos/evaluar.py) calcula la prueba final con intervalos por remuestreo de vuelos, SHAP y la curva de aprendizaje.
   - Cuaderno: [`notebooks/03_evaluacion.ipynb`](notebooks/03_evaluacion.ipynb).
6. **Servir:** [`src/vuelos/api.py`](src/vuelos/api.py) y [`docker-compose.yml`](docker-compose.yml).
7. **Usar:** la interfaz en [`services/frontend/app.py`](services/frontend/app.py); cada predicción queda registrada en la base.

## Desarrollo

```bash
make entorno     # .venv con Python 3.12 y requirements-dev.txt
make probar      # ruff y 37 pruebas con pytest y TestClient
make entrenar    # reentrena (unos 3 minutos) y regenera models/ y reports/figuras/
make cuadernos   # ejecuta los cuadernos de principio a fin
make articulo    # genera reports/articulo.pdf desde reports/articulo.html
```

**Seguimiento de experimentos.** `make entrenar` registra cada modelo y cada ensayo de Optuna en MLflow, en `mlruns/mlflow.db`, que no se versiona. Para verlos: `.venv/bin/mlflow ui --backend-store-uri sqlite:///mlruns/mlflow.db`.

**Ficha del modelo.** [`models/ficha.json`](models/ficha.json) guarda la versión, la fecha, los datos usados, las métricas de validación y de prueba con sus intervalos, los hiperparámetros, el SHAP medio, la curva de aprendizaje y el resultado de las hipótesis. El ETL la copia a la tabla `modelos` y la API la expone en `/metricas`.

**Integración continua.** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) corre ruff y pytest en cada push. Luego levanta el sistema completo con Docker Compose y prueba `/health`, `/predict` y la interfaz.

## Estructura

```
├── datalake/raw/          CSV de origen y su ficha (LEEME.md)
├── datalake/processed/    lo genera el ETL (no se versiona)
├── models/                modelo, ficha y precio esperado de cada opción
├── notebooks/             01 exploración · 02 modelado · 03 evaluación
├── reports/               artículo (HTML y PDF), figuras, capturas y propuesta
├── services/              un Dockerfile y un requirements.txt por servicio: api, etl, frontend
├── src/vuelos/            datos, modelos, evaluación, entrenamiento, ETL, recomendador y API
├── tests/                 pruebas con pytest
└── docker-compose.yml
```

## Límites

- **Alcance de los datos:** 50 días de 2022, un solo sitio de reservas y vuelos de ida dentro de India, con precios en rupias. El modelo no se debe usar para otras rutas ni otros años sin reentrenarlo.
- **El consejo de comprar o esperar:** compara vuelos distintos con distinta anticipación, no la serie de precios de un mismo tiquete. Es una estimación, no una garantía.
- **Las ofertas:** una opción marcada como oferta puede reflejar algo que el modelo no ve, por ejemplo una tarifa sin equipaje.

## Fuente de los datos

Bathwal, S. (2022). *Flight Price Prediction* [Conjunto de datos, CC0 1.0]. Kaggle. <https://www.kaggle.com/datasets/shubhambathwal/flight-price-prediction>. Detalle, columnas y huella del archivo en [`datalake/raw/LEEME.md`](datalake/raw/LEEME.md).
