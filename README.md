<div align="center">

# Precio justo de vuelos

**Estima cuánto debería costar un vuelo, señala las ofertas y aconseja si conviene comprar ya o esperar.**

[![Integración continua](https://github.com/NatoRemolina/recomendador-vuelos/actions/workflows/ci.yml/badge.svg)](https://github.com/NatoRemolina/recomendador-vuelos/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-1A73E8)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-1A73E8)
![Datos CC0](https://img.shields.io/badge/Datos-CC0-5f6368)

Trabajo final · Ruta Avanzada · Diplomado de Análisis de Datos y Machine Learning en Python
Facultad de Ciencias Exactas y Naturales, Universidad de Antioquia · 2026

[Artículo (PDF)](reports/articulo.pdf) · [Presentación (PDF)](reports/presentacion.pdf) · [Inicio rápido](#inicio-rápido) · [Resultados](#resultados) · [Arquitectura](#arquitectura) · [API](#api)

![Tablero de recomendaciones](reports/capturas/00_tablero_recomendaciones.jpg)

</div>

## Contenido

1. [Resumen](#resumen)
2. [Inicio rápido](#inicio-rápido)
3. [Qué hace la interfaz](#qué-hace-la-interfaz)
4. [Resultados](#resultados)
5. [Arquitectura](#arquitectura)
6. [API](#api)
7. [Ciclo de machine learning](#ciclo-de-machine-learning)
8. [Desarrollo](#desarrollo)
9. [Estructura del repositorio](#estructura-del-repositorio)
10. [Límites](#límites)
11. [Aplicación a la empresa: Colombia → Estados Unidos](#aplicación-a-la-empresa-colombia--estados-unidos)
12. [Datos, autoría y referencias](#datos-autoría-y-referencias)

## Resumen

Quien compra un tiquete ve decenas de opciones y no sabe si un precio es bueno *para ese vuelo*. Este proyecto aprende el precio esperado de una opción a partir de sus características y lo convierte en tres respuestas:

| Pregunta de quien compra | Respuesta del sistema |
|---|---|
| ¿Cuánto debería costar este vuelo? | Precio esperado con un rango probable del 80 % |
| ¿Cuál de estas opciones es una oferta? | Opciones ordenadas por cuánto más baratas son de lo esperado; con 15 % o más, «oferta» |
| ¿Compro ya o espero? | Curva del precio esperado según la anticipación y un consejo explícito |

| Datos | Modelo servido | Error en vuelos nunca vistos | Mejora frente a la línea base |
|---|---|---|---|
| 300 153 opciones reales, 1 561 vuelos, 30 rutas | XGBoost ajustado con Optuna | 3 057 INR de MAE (16 % de error porcentual) | 29 % (IC 95 %: 23 % a 35 %) |

## Inicio rápido

Solo hace falta **Docker con Compose**. No hay que copiar ningún `.env`: cada variable tiene valor por omisión.

```bash
git clone https://github.com/NatoRemolina/recomendador-vuelos.git
cd recomendador-vuelos
docker compose up --build
```

El primer arranque tarda unos minutos: construye tres imágenes y carga las 300 153 filas en PostgreSQL. Después:

| Servicio | Dirección |
|---|---|
| Interfaz y tablero | <http://localhost:8501> |
| API con documentación interactiva | <http://localhost:8000/docs> |
| PostgreSQL | `localhost:5434` · usuario `vuelos` · clave `vuelos-local` · base `vuelos` |

**Puertos ocupados:** se cambian al levantar, por ejemplo `API_PUERTO=8010 FRONTEND_PUERTO=8511 docker compose up --build`.

**Apagar:** `docker compose down` apaga y conserva los datos de la base; con `-v` también los borra.

## Qué hace la interfaz

La interfaz tiene tres pestañas y solo habla con la API.

| Pestaña | Para qué sirve |
|---|---|
| **Precio justo** | Describes un vuelo (ruta, aerolínea, clase, escalas, horario y anticipación) y obtienes su precio esperado, el rango probable y la curva de «compra ahora o espera» |
| **Ofertas** | Eliges ruta, clase y anticipación, y ves las 10 opciones del catálogo que más bajan frente a lo esperado, con su precio y el esperado lado a lado |
| **Tablero** | **Recomendaciones:** ofertas por ruta, cuánto cuesta comprar tarde en cada ruta, las mayores ofertas y las últimas recomendaciones pedidas. **Datos:** precios por anticipación y aerolínea. **Modelo:** errores con intervalos, hipótesis, SHAP y curva de aprendizaje. **Uso de la API:** predicciones registradas y tiempos de respuesta |

| Precio justo | Ofertas |
|---|---|
| ![Precio justo](reports/capturas/01_precio_justo.jpg) | ![Ofertas](reports/capturas/02_ofertas.jpg) |
| **Tablero · datos** | **Tablero · modelo** |
| ![Tablero, datos](reports/capturas/03_tablero_datos.jpg) | ![Tablero, modelo](reports/capturas/04_tablero_modelo.jpg) |

## Resultados

**Pregunta:** ¿se puede estimar el precio justo de un vuelo que el modelo no ha visto, con un error útil para señalar ofertas y aconsejar cuándo comprar?

| Hipótesis | Resultado en 313 vuelos que ningún modelo vio |
|---|---|
| **H1.** Un modelo aprendido reduce el error de la línea base (mediana por ruta, clase y escalas) | **Se sostiene.** El MAE baja un 29 % (IC 95 %: 23 % a 35 %), de 4 304 a 3 057 rupias |
| **H2.** El mismo vuelo cuesta más si se compra con 1 a 3 días de anticipación que con 15 a 49 | **Se sostiene.** En clase económica cuesta 2,52 veces más (IC 95 %: 2,46 a 2,59); en ejecutiva, 1,16 veces |

| Método | MAE validación (5 pliegues) | MAE prueba [IC 95 %] | MAPE | R² |
|---|---|---|---|---|
| Línea base | 4 045 ± 184 | 4 304 [3 820; 4 808] | 26,5 % | 0,901 |
| Ridge | 4 766 ± 142 | 5 332 [4 807; 5 715] | 23,9 % | 0,837 |
| Random Forest | 2 909 ± 196 | 3 340 [2 864; 3 758] | 16,2 % | 0,934 |
| XGBoost | 2 968 ± 139 | 3 345 [2 939; 3 697] | 16,3 % | 0,936 |
| **XGBoost + Optuna** | **2 870 ± 101** | **3 057 [2 687; 3 381]** | **16,0 %** | **0,947** |

<p align="center"><img src="reports/figuras/02_comparacion_metodos.png" alt="Comparación de métodos" width="640"></p>

**Validación honesta.** Cada vuelo aparece una vez por día de anticipación, así que toda la evaluación agrupa por vuelo y ningún vuelo está a la vez en entrenamiento y en prueba. Con pliegues al azar, el mismo modelo reportaría un MAE de 2 133 en vez de 2 870: un 26 % de optimismo que no se cumpliría con vuelos nuevos.

**Qué pesa en el precio.** Según SHAP, primero la clase, luego la anticipación, la duración y la aerolínea. La hora de salida casi no pesa.

El análisis completo está en el [artículo](reports/articulo.pdf) y en los [cuadernos](notebooks/).

## Arquitectura

```mermaid
flowchart LR
  U[Persona en el navegador] --> F["Frontend · Streamlit<br/>Precio justo · Ofertas · Tablero"]
  F -->|JSON| A["API · FastAPI<br/>/predict · /recomendar<br/>/recomendaciones/resumen · /docs"]
  A -->|SQL| B[("PostgreSQL 17<br/>vuelos · predicciones · modelos")]
  E["ETL<br/>datalake/raw → processed → BD"] --> B
  M["models/<br/>modelo · ficha · precio esperado"] --> A
  M --> E
  T["Entrenamiento fuera de línea<br/>Optuna · MLflow · SHAP"] --> M
```

| Servicio | Qué hace | Imagen |
|---|---|---|
| `db` | PostgreSQL 17 con volumen persistente y `healthcheck` | `postgres:17-alpine` |
| `etl` | Corre una vez al levantar: valida y traduce el CSV, le une el precio esperado de cada opción, lo carga en la base y registra la ficha del modelo. Es idempotente | [`services/etl/Dockerfile`](services/etl/Dockerfile) |
| `api` | Carga el modelo al iniciar, valida la entrada con Pydantic y registra cada predicción con su versión y su tiempo. Responde 503 si no hay modelo | [`services/api/Dockerfile`](services/api/Dockerfile) |
| `frontend` | Interfaz y tablero; solo habla con la API | [`services/frontend/Dockerfile`](services/frontend/Dockerfile) |

Cada servicio arranca cuando el anterior está sano (`depends_on`), y todos corren con un usuario sin privilegios.

## API

La documentación interactiva queda en <http://localhost:8000/docs>.

| Método y ruta | Para qué |
|---|---|
| `GET /health` | Estado de la base, filas cargadas y versión del modelo |
| `POST /predict` | Precio esperado de un vuelo con su intervalo del 80 % |
| `POST /predict/curva` | Precio esperado para cada anticipación (1 a 49 días) y consejo de comprar o esperar |
| `POST /recomendar` | Opciones de una ruta, clase y anticipación, ordenadas por descuento frente a lo esperado |
| `GET /recomendaciones/resumen` | Ofertas y sobreprecio de comprar tarde por ruta, mayores ofertas y últimas recomendaciones |
| `GET /datos` · `GET /datos/resumen` | Catálogo paginado con filtros y sus agregados |
| `GET /metricas` | Ficha del modelo servido y uso registrado de la API |

```bash
curl -X POST localhost:8000/predict -H 'content-type: application/json' -d '{
  "aerolinea": "Vistara", "origen": "Delhi", "destino": "Mumbai", "salida": "mañana",
  "llegada": "tarde", "escalas": 0, "clase": "economica", "duracion_h": 2.25, "dias_anticipacion": 10}'
```

```json
{"precio_esperado": 6667, "intervalo_80": [5152, 8617], "moneda": "INR",
 "version_modelo": "1.0.0+202612050324", "prediccion_id": 1}
```

Una entrada inválida, como un origen igual al destino o una aerolínea desconocida, responde 422 con el detalle.

## Ciclo de machine learning

| Etapa | Dónde |
|---|---|
| 1 · Pregunta e hipótesis | Este README y el [artículo](reports/articulo.pdf) |
| 2 · Ingesta | [`src/vuelos/datos.py`](src/vuelos/datos.py) y [`src/vuelos/etl.py`](src/vuelos/etl.py): `datalake/raw/` → `datalake/processed/` → PostgreSQL |
| 3 · Exploración | [`notebooks/01_eda.ipynb`](notebooks/01_eda.ipynb) |
| 4 · Modelado | [`src/vuelos/modelos.py`](src/vuelos/modelos.py) (línea base, Ridge, Random Forest y XGBoost) y [`notebooks/02_modelado.ipynb`](notebooks/02_modelado.ipynb) |
| 5 · Evaluación | [`src/vuelos/evaluar.py`](src/vuelos/evaluar.py): validación agrupada e intervalos por remuestreo de vuelos; [`notebooks/03_evaluacion.ipynb`](notebooks/03_evaluacion.ipynb) |
| 6 · Servir | [`src/vuelos/api.py`](src/vuelos/api.py) y [`docker-compose.yml`](docker-compose.yml) |
| 7 · Usar | [`services/frontend/app.py`](services/frontend/app.py); cada predicción queda registrada en la base |

**Entrenamiento.** [`src/vuelos/entrenar.py`](src/vuelos/entrenar.py) hace el experimento completo:

1. Separa por vuelo el 20 % para la prueba final.
2. Corre la validación cruzada de 5 pliegues agrupada.
3. Ajusta XGBoost con Optuna en 20 ensayos.
4. Elige el modelo por validación cruzada y lo evalúa una sola vez en la prueba.
5. Lo reentrena con todos los datos.
6. Calcula el precio esperado de cada opción **fuera de pliegue**, que es lo que usa el recomendador.

**Ficha del modelo.** [`models/ficha.json`](models/ficha.json) registra:

- versión y fecha;
- datos usados;
- métricas de validación y de prueba, con intervalos;
- hiperparámetros;
- SHAP;
- curva de aprendizaje;
- resultado de las hipótesis.

El ETL la copia a la tabla `modelos`, y la API la expone en `/metricas`.

**Experimentos.** Cada modelo y cada ensayo de Optuna quedan en MLflow, en `mlruns/mlflow.db`, que no se versiona. Para verlos: `.venv/bin/mlflow ui --backend-store-uri sqlite:///mlruns/mlflow.db`.

**Integración continua.** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) corre ruff y pytest en cada push. Luego levanta el sistema completo con Docker Compose y prueba la API y la interfaz.

## Desarrollo

```bash
make entorno     # .venv con Python 3.12 y requirements-dev.txt
make probar      # ruff y 39 pruebas con pytest y TestClient
make entrenar    # reentrena (unos 3 minutos) y regenera models/ y reports/figuras/
make cuadernos   # ejecuta los cuadernos de principio a fin
make articulo    # genera reports/articulo.pdf y reports/presentacion.pdf desde sus HTML
make arriba      # levanta todo y espera a que esté sano
make abajo       # apaga el sistema
```

Las pruebas cubren:

- la limpieza de datos;
- las métricas y los intervalos;
- cada modelo y el recomendador;
- el ETL, incluida su idempotencia;
- cada endpoint;
- los casos límite: base vacía, modelo ausente y entradas inválidas.

## Estructura del repositorio

```
recomendador-vuelos/
├── datalake/
│   ├── raw/                CSV de origen y su ficha (LEEME.md)
│   └── processed/          lo genera el ETL (no se versiona)
├── models/                 modelo, ficha y precio esperado de cada opción
├── notebooks/              01 exploración · 02 modelado · 03 evaluación
├── reports/                artículo (HTML y PDF), figuras, capturas y propuesta
├── services/
│   ├── api/                Dockerfile, requirements.txt y punto de entrada
│   ├── etl/                Dockerfile y requirements.txt
│   └── frontend/           Dockerfile, requirements.txt e interfaz Streamlit
├── src/vuelos/             datos, modelos, evaluación, entrenamiento, ETL, recomendador y API
├── tests/                  pruebas con pytest
├── docker-compose.yml
├── Makefile
└── requirements-dev.txt
```

## Límites

- **Alcance de los datos:** 50 días de 2022, un solo sitio de reservas y vuelos de ida dentro de India, con precios en rupias. El modelo no se debe usar para otras rutas, otros años ni otra moneda sin reentrenarlo.
- **El consejo de comprar o esperar:** compara vuelos distintos con distinta anticipación, no la serie de precios de un mismo tiquete. Es una estimación, no una garantía.
- **Las ofertas:** una opción marcada como oferta puede reflejar algo que el modelo no ve, por ejemplo una tarifa sin equipaje.

## Aplicación a la empresa: Colombia → Estados Unidos

Este trabajo nace de una empresa con sede en Medellín que viaja desde Colombia sobre todo a ciudades de Estados Unidos, empezando por Miami. El modelo entregado **no** sirve todavía para esas rutas: aprendió con vuelos dentro de India, en rupias, y no conoce esas ciudades ni sus aerolíneas. Lo que sí se traslada sin cambios es el método completo:

- el esquema de una opción de vuelo;
- la validación agrupada por vuelo;
- la línea base, los modelos y Optuna;
- la ficha versionada;
- la API, el tablero y el recomendador de ofertas.

**Rutas prioritarias:** desde cuatro ciudades colombianas hacia las ciudades de Estados Unidos a las que más viaja la empresa. Son 16 rutas, una por cada pareja origen–destino.

| Origen | Destinos en Estados Unidos |
|---|---|
| Medellín (MDE) | Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO), Nueva York (JFK) |
| Bogotá (BOG) | Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO), Nueva York (JFK) |
| Cali (CLO) | Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO), Nueva York (JFK) |
| Cartagena (CTG) | Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO), Nueva York (JFK) |

Los destinos se confirman con el historial de viajes de la empresa. Muchas de estas rutas pueden ser con escala, y eso es justo uno de los rasgos que el modelo aprende.

| Paso | Qué hace falta |
|---|---|
| 1 · Datos | Recolectar a diario las opciones de esas rutas con anticipaciones de 1 a 60 días, con el mismo esquema: aerolínea, escalas, duración, franjas, clase, anticipación y precio en dólares. La fuente es el buscador con licencia que ya usa la empresa |
| 2 · Volumen | Seis a ocho semanas de recolección. La curva de aprendizaje muestra que con unos 300 vuelos el error todavía baja: hacen falta cientos de vuelos distintos, no solo muchas filas |
| 3 · Rasgos nuevos | Ciudad de origen y aeropuerto de conexión, temporada y festivos de Colombia y Estados Unidos, y equipaje facturado |
| 4 · Reentrenar | Adaptar `datos.limpiar` a la nueva fuente y correr `make entrenar`. La validación y la regla de servir el modelo solo si supera a la línea base no cambian |
| 5 · Integrar | El cotizador de la empresa consulta `/predict` y `/recomendar` y muestra el precio justo y la etiqueta de oferta junto a cada opción |

### Ya funciona: datos reales y búsqueda en vivo

La pestaña **Colombia → EE. UU.** de la interfaz muestra estas 16 rutas con precios reales del buscador de vuelos (Google Flights, vía SerpApi):

- el precio más bajo de hoy por ruta, en un mapa de calor;
- el rango típico y el nivel de precio;
- unos 60 días de historial;
- las opciones ordenadas por cuánto más baratas son de lo esperado.

**Búsqueda en vivo.** Con la clave del buscador (`SERPAPI_KEY=... docker compose up --build`), el botón «Buscar ahora» consulta el buscador en ese momento. Cada respuesta se guarda en `datalake/raw/colombia/` para recalibrar el modelo. Tiene un tope diario (`COLOMBIA_TOPE_DIA`, 5 por omisión). Sin clave, la búsqueda queda apagada y el resto funciona con lo ya recogido.

**Calibración.** `make colombia-recolectar FECHA=2027-02-10` recoge las 16 rutas, y `make colombia-entrenar` recalibra con todo lo acumulado.

**Cómo se valida.** La validación agrupa los itinerarios que comparten algún tramo de vuelo, para que un mismo tramo nunca quede a la vez en entrenamiento y en validación. Si el modelo no supera a la línea base con un intervalo positivo, se sirve la línea base.

**Primer resultado** (170 opciones, 5 dic 2026):

| Método | Error |
|---|---|
| Línea base | 124 USD |
| XGBoost | 122 USD |

Todavía no hay diferencia clara, así que se sirve la línea base. Hacen falta más búsquedas, en más fechas.

**Datos fuera del repositorio.** Las respuestas del buscador y el modelo de Colombia no se versionan: son datos de Google Flights y quedan solo en el equipo de quien los recoge.

## Datos, autoría y referencias

- **Datos:** Bathwal, S. (2022). *Flight Price Prediction* [Conjunto de datos, CC0 1.0]. Kaggle. <https://www.kaggle.com/datasets/shubhambathwal/flight-price-prediction>. Columnas, procedencia y huella del archivo en [`datalake/raw/LEEME.md`](datalake/raw/LEEME.md).
- **Autora:** Natalia Patricia Remolina Rodríguez.
- **Presentación del trabajo final:** [`reports/presentacion.pdf`](reports/presentacion.pdf), 13 diapositivas; se regenera con `make articulo` desde [`reports/presentacion.html`](reports/presentacion.html).
- **Propuesta y cambio de alcance:** [`reports/propuesta.md`](reports/propuesta.md).
- **Referencias del método** (XGBoost, Optuna, SHAP, validación agrupada y otras): sección 7 del [artículo](reports/articulo.pdf).
