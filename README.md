<div align="center">

# Precio justo de vuelos

**Estima cuánto debería costar un vuelo de Colombia a Estados Unidos, señala las ofertas y aconseja cuándo comprar.**

[![Integración continua](https://github.com/NatoRemolina/recomendador-vuelos/actions/workflows/ci.yml/badge.svg)](https://github.com/NatoRemolina/recomendador-vuelos/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-1A73E8)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-1A73E8)
![Precios en USD](https://img.shields.io/badge/Precios-USD-5f6368)

Trabajo final · Ruta Avanzada · Diplomado de Análisis de Datos y Machine Learning en Python
Facultad de Ciencias Exactas y Naturales, Universidad de Antioquia · 2026

[Artículo (PDF)](reports/articulo.pdf) · [Presentación (PDF)](reports/presentacion.pdf) · [Inicio rápido](#inicio-rápido) · [Resultados](#resultados-colombia--estados-unidos) · [Arquitectura](#arquitectura) · [API](#api)

![Rutas Colombia → Estados Unidos](reports/capturas/05_colombia_mapa.jpg)

</div>

## Contenido

1. [Resumen](#resumen)
2. [Inicio rápido](#inicio-rápido)
3. [Qué hace la interfaz](#qué-hace-la-interfaz)
4. [Resultados: Colombia → Estados Unidos](#resultados-colombia--estados-unidos)
5. [Resultados del método a gran escala (India)](#resultados-del-método-a-gran-escala-india)
6. [Arquitectura](#arquitectura)
7. [API](#api)
8. [Ciclo de machine learning](#ciclo-de-machine-learning)
9. [Desarrollo](#desarrollo)
10. [Estructura del repositorio](#estructura-del-repositorio)
11. [Límites](#límites)
12. [Cómo se sigue calibrando](#cómo-se-sigue-calibrando)
13. [La aplicación: el método en la plataforma de la empresa](#la-aplicación-el-método-en-la-plataforma-de-la-empresa)
14. [Datos, autoría y referencias](#datos-autoría-y-referencias)

## Resumen

Una empresa con sede en Medellín viaja con frecuencia a Estados Unidos. Quien compra el tiquete ve decenas de opciones y no sabe si un precio es bueno *para ese vuelo*. Este proyecto aprende el precio esperado de una opción a partir de sus características y lo convierte en tres respuestas:

| Pregunta de quien compra | Respuesta del sistema |
|---|---|
| ¿Cuánto debería costar este vuelo? | Precio esperado en dólares, con un rango probable del 80 % |
| ¿Cuál de estas opciones es una oferta? | Opciones ordenadas por cuánto más baratas son de lo esperado; con 15 % o más, «oferta» |
| ¿Cómo se ha movido el precio? | Historial de 60 días de la ruta, rango típico y nivel de precio |

El trabajo tiene dos partes, con el mismo método y el mismo código:

| | Foco: Colombia → Estados Unidos | Validación del método a gran escala |
|---|---|---|
| **Datos** | 633 opciones reales en dólares: 16 rutas desde Medellín, Bogotá, Cali y Cartagena hacia Miami, Fort Lauderdale, Orlando y Nueva York | 300 153 opciones de vuelos nacionales de India, en rupias (conjunto abierto, CC0) |
| **Modelo servido** | Random Forest | XGBoost ajustado con Optuna |
| **Error** | 117 USD de MAE en validación cruzada | 3 057 INR de MAE en vuelos nunca vistos |
| **Mejora frente a la línea base** | 25 % (IC 95 %: 12 % a 34 %) | 29 % (IC 95 %: 23 % a 35 %) |

Los datos de Colombia son pocos todavía, y por eso el método se probó antes con un conjunto abierto mucho más grande: las dos hipótesis del [artículo](reports/articulo.pdf) se contrastan con ese conjunto, y Colombia es su aplicación. El sistema queda listo para seguir recogiendo precios de las rutas de la empresa y recalibrar.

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

La interfaz tiene cuatro pestañas y solo habla con la API.

| Pestaña | Para qué sirve |
|---|---|
| **Colombia → EE. UU.** | Mapa de precios de las 16 rutas por fecha de vuelo; por ruta, el precio más bajo, el rango típico, la temporada del mes de vuelo y las aerolíneas que compiten, el historial de 60 días y las opciones ordenadas por descuento. Un formulario estima el precio en dólares de cualquier vuelo, y la búsqueda en vivo consulta el buscador en ese momento |
| **Precio justo (India)** | Precio esperado de un vuelo del conjunto abierto, con su rango y la curva de «compra ahora o espera» |
| **Ofertas (India)** | Las 10 opciones del catálogo abierto que más bajan frente a lo esperado |
| **Tablero del método** | La tabla del modelo de Colombia (error, intervalo, MAPE y mejora frente a la línea base de cada método) y, para India, recomendaciones por ruta, datos, errores con intervalos, hipótesis, SHAP, curva de aprendizaje y uso de la API |

| Mapa de precios | Una ruta en detalle |
|---|---|
| ![Mapa de precios](reports/capturas/05_colombia_mapa.jpg) | ![Ruta en detalle](reports/capturas/06_colombia_ruta.jpg) |
| **Predicción en dólares y modelos** | **Tablero del método** |
| ![Predicción](reports/capturas/07_colombia_prediccion.jpg) | ![Tablero](reports/capturas/00_tablero_metodo.jpg) |

## Resultados: Colombia → Estados Unidos

**Datos.** 633 opciones de vuelo recogidas el 5 de diciembre de 2026 con el buscador de vuelos (Google Flights, vía SerpApi). Son 16 rutas, 11 aerolíneas (más itinerarios que combinan varias) y 5 fechas de vuelo, entre 7 y 75 días de anticipación (cuatro fechas con las 16 rutas y una con una sola ruta), solo ida y en clase económica. Detalle en [`datalake/raw/colombia-eeuu/LEEME.md`](datalake/raw/colombia-eeuu/LEEME.md).

| Método | MAE en validación cruzada [IC 95 %] | MAPE | Reducción frente a la base [IC 95 %] |
|---|---|---|---|
| Línea base (mediana por ruta, clase y escalas) | 156 USD [141; 174] | 31,4 % | — |
| Ridge | 120 USD [106; 142] | 22,9 % | 23 % [11; 30] |
| **Random Forest (servido)** | **117 USD [100; 146]** | **22,5 %** | **25 % [12; 34]** |
| XGBoost | 130 USD [106; 162] | 25,4 % | 17 % [1; 31] |

**Cómo se validó.** Validación cruzada de 5 pliegues. Los itinerarios que comparten algún tramo de vuelo (por ejemplo, el mismo AV 36 en dos opciones) quedan siempre en el mismo pliegue, para que el modelo no «recuerde» un tramo que ya vio. Con tan pocos datos no hay un conjunto de prueba aparte: la cifra es la de validación cruzada. El modelo se entrena solo con las tablas versionadas, ordenadas por opción, así que `make colombia-entrenar` da las mismas cifras en cualquier copia del repositorio.

**Lo que hay que leer con cuidado.**

- **Pocas fechas:** con cinco fechas de vuelo, la anticipación y la temporada están mezcladas. El 26 de diciembre cuesta más por ser temporada alta, no solo por faltar 21 días.
- **Error todavía alto:** 117 dólares en promedio, un 23 % del precio de cada tiquete. Sirve para separar una oferta clara de un precio caro, no para afinar al dólar.
- **Random Forest y Ridge empatan:** los dos superan a la línea base, pero la diferencia entre ellos (3 %, IC 95 %: −5 % a 9 %) no se distingue de cero. Se sirve Random Forest porque tuvo el menor error en validación cruzada, no porque sea claramente mejor.
- **Rango del 80 %:** el rango probable sale de los residuos fuera de pliegue. Calculado solo con los otros pliegues, contiene el precio real en el 80 % de las opciones de Colombia; en India, en el 82 % de los vuelos de prueba.
- **Regla de uso:** el modelo se sirve porque su mejora frente a la línea base tiene un intervalo por encima de cero. Si al recalibrar deja de cumplirlo, la API vuelve a servir la línea base y lo dice.

## Resultados del método a gran escala (India)

Para probar el método con datos suficientes se usó un conjunto abierto de 300 153 opciones de vuelos nacionales de India (Ease My Trip, 2022, licencia CC0), con precios en rupias.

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
  U[Persona en el navegador] --> F["Frontend · Streamlit<br/>Colombia → EE. UU. · Precio justo · Ofertas · Tablero"]
  F -->|JSON| A["API · FastAPI<br/>/predict · /recomendar · /colombia/*<br/>/datos · /metricas · /docs"]
  A -->|SQL| B[("PostgreSQL 17<br/>vuelos · vuelos_colombia · demanda_colombia<br/>predicciones · modelos")]
  A -. búsqueda en vivo, opcional .-> S["Buscador de vuelos<br/>Google Flights vía SerpApi"]
  O["datos.gov.co<br/>Aeronáutica Civil"] -. make colombia-demanda .-> E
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
| `POST /colombia/predict` | Precio esperado en dólares de un vuelo Colombia → Estados Unidos, con su rango del 80 % |
| `GET /colombia/rutas` · `/opciones` · `/historial` | Las 16 rutas por fecha de vuelo: precios, opciones ordenadas por descuento e historial |
| `GET /colombia/demanda` | Temporada de cada mes y aerolíneas de una ruta, con los pasajeros que publica la Aeronáutica Civil |
| `GET /colombia/modelo` | Ficha del modelo de Colombia: datos, errores y si supera a la línea base |
| `POST /colombia/en-vivo` | Consulta el buscador en ese momento y guarda el resultado para recalibrar (requiere clave) |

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
make probar      # ruff y 84 pruebas con pytest y TestClient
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
│   ├── raw/                CSV abierto de India, tablas de Colombia → EE. UU. (colombia-eeuu/) y sus fichas
│   │   └── colombia/       respuestas crudas del buscador (solo en el equipo, no se versionan)
│   └── processed/          lo genera el ETL (no se versiona)
├── models/                 modelo, ficha y precio esperado de cada opción; en colombia/, el modelo de esas rutas
├── notebooks/              01 exploración · 02 modelado · 03 evaluación (método, con el conjunto de India) · 04 el modelo de Colombia por dentro
├── reports/                artículo y presentación (HTML y PDF), generar_pdf.py, figuras, capturas y propuesta
├── services/
│   ├── api/                Dockerfile, requirements.txt y punto de entrada
│   ├── etl/                Dockerfile y requirements.txt
│   └── frontend/           Dockerfile, requirements.txt e interfaz Streamlit
├── src/vuelos/             datos, modelos, evaluación, entrenamiento, ETL, recomendador y API
│   └── colombia/           recolector, tablas, modelo, demanda por ruta y rutas /colombia de la API
├── tests/                  pruebas con pytest
├── .github/workflows/      integración continua
├── docker-compose.yml
├── .env.example            valores por omisión; la clave del buscador va vacía
├── Makefile
└── requirements-dev.txt
```

## Límites

- **Datos de Colombia:** 633 opciones de un solo día de consulta y cinco fechas de vuelo. Alcanzan para superar a la línea base, no para un modelo fino; la anticipación y la temporada están mezcladas.
- **Datos de India:** 50 días de 2022, un solo sitio de reservas y vuelos dentro de India, en rupias. Ese modelo valida el método; no se usa para las rutas de Colombia.
- **El consejo de comprar o esperar:** compara vuelos distintos con distinta anticipación, no la serie de precios de un mismo tiquete. Es una estimación, no una garantía.
- **Las ofertas:** una opción marcada como oferta puede reflejar algo que el modelo no ve, por ejemplo una tarifa sin equipaje.

## Cómo se sigue calibrando

El modelo de Colombia mejora con cada búsqueda nueva. El ciclo es este:

| Paso | Cómo |
|---|---|
| 1 · Recoger | `make colombia-recolectar FECHA=2027-03-10` busca las 16 rutas para esa fecha (requiere la clave del buscador en `SERPAPI_KEY`). La búsqueda en vivo de la interfaz también guarda lo que trae, con un tope diario (`COLOMBIA_TOPE_DIA`, 5 por omisión) que se reserva antes de buscar: cuenta toda búsqueda pagada, también la que falla, y no se pasa aunque lleguen varias peticiones a la vez |
| 2 · Derivar | `make colombia-tablas` actualiza las tablas versionadas de `datalake/raw/colombia-eeuu/`. Las respuestas crudas del buscador quedan solo en el equipo |
| 3 · Recalibrar | `make colombia-entrenar` reentrena y compara contra la línea base con la misma validación. [`notebooks/04_modelo_colombia.ipynb`](notebooks/04_modelo_colombia.ipynb) abre el modelo servido: error frente a la línea base, qué características usa, qué aprendió de cada una, un árbol que resume sus reglas y dónde se equivoca |
| 4 · Servir | Al levantar de nuevo, el ETL carga las opciones con su precio esperado y la API usa el modelo nuevo |

**Qué falta para un modelo más firme:** más fechas de vuelo, para separar la anticipación de la temporada; recoger las mismas rutas en días distintos, para ver cómo se mueve el precio de un mismo vuelo; y rasgos de temporada y festivos.

**Temporada y competencia.** La pestaña muestra, por ruta, cuánto se aleja cada mes del mes promedio en pasajeros y qué aerolíneas los llevan. Sale de los datos abiertos de la Aeronáutica Civil (`make colombia-demanda` los actualiza, sin clave). Son pasajeros, no precios: hoy dan contexto para leer el precio y sirven para elegir qué fechas recoger. Entrarán al modelo como rasgo cuando haya fechas de vuelo en más meses; con las de hoy, en tres meses distintos, no se podría calibrar.

**Sin clave del buscador** todo lo demás funciona: la pestaña usa los datos versionados y la búsqueda en vivo queda apagada.

## La aplicación: el método en la plataforma de la empresa

Este trabajo nace de una necesidad real. La empresa que motiva el caso cotiza viajes de trabajo desde Colombia hacia Estados Unidos y necesita saber si el precio de un vuelo es razonable antes de comprarlo. El método de este repositorio se llevó a su plataforma de operación como el **módulo de predicción de precios de sus 16 rutas**. Allí se construyó de nuevo con los datos que recoge la propia plataforma; el código de la plataforma es privado y aquí solo se describe.

| Pieza | Cómo funciona en la plataforma |
|---|---|
| Datos | Cada dos días busca las 16 rutas, rotando la anticipación entre 7, 21, 45 y 75 días, y nunca gasta la reserva del cupo de búsquedas pagas que se deja para cotizar |
| Modelo | Las mismas prácticas de este trabajo, con scikit-learn y numpy: línea base (mediana de la ruta), Ridge, Random Forest y XGBoost; todo el preprocesamiento dentro de un `Pipeline`, sin fuga; validación agrupada (las búsquedas que comparten un vuelo quedan del mismo lado); búsqueda de hiperparámetros anidada; intervalos del 95 % remuestreando grupos completos e importancia por permutación |
| Regla de uso | Entre los métodos cuya mejora frente a la línea base tiene el límite inferior del intervalo por encima de cero, se usa el de menor error. Si ninguno lo cumple, no se muestra un precio esperado y se dice por qué |
| Ciclo de vida | Se reentrena cada semana con lo recogido; el modelo se guarda con su huella, que se verifica antes de cargarlo |
| Pantalla | Una sección de predicción para administración, con la misma tabla del «Tablero del método» de este repositorio: error medio con su intervalo, MAPE, mejora frente a la línea base y cuál se usa |

**Resultado con los datos que tiene hoy la plataforma** (777 opciones de ida y vuelta): Ridge se equivoca 122 USD [IC 95 %: 81 a 163], un 26 % menos que la línea base [13 % a 37 %]. Random Forest y XGBoost también bajan el error, pero sus intervalos todavía cruzan el cero, así que no se usan. El rango del 80 %, medido con límites de otros pliegues, contiene el precio real en el 75 % de los casos.

**Estado:** integrado y probado (unas 1.760 pruebas en SQLite y PostgreSQL y 760 en la interfaz web), en revisión final antes de publicarse. Todavía no está en producción.

## Datos, autoría y referencias

- **Datos de Colombia → Estados Unidos:** búsquedas propias en Google Flights a través de SerpApi, 5 de diciembre de 2026; solo se versionan las tablas derivadas ([detalle](datalake/raw/colombia-eeuu/LEEME.md)).
- **Pasajeros por ruta y aerolínea:** Unidad Administrativa Especial de Aeronáutica Civil. *Transporte Aéreo Comercial – Tráfico Origen-Destino (Colombia)* [Conjunto de datos, CC BY-SA 4.0]. Datos Abiertos Colombia. <https://www.datos.gov.co/Transporte/Transporte-A-reo-Comercial-Tr-fico-Origen-Destino-/gb6w-ynu4>. La tabla derivada `datalake/raw/colombia-eeuu/demanda.csv` se comparte con esa misma licencia.
- **Datos abiertos del método:** Bathwal, S. (2022). *Flight Price Prediction* [Conjunto de datos, CC0 1.0]. Kaggle. <https://www.kaggle.com/datasets/shubhambathwal/flight-price-prediction>. Columnas, procedencia y huella del archivo en [`datalake/raw/LEEME.md`](datalake/raw/LEEME.md).
- **Autora:** Natalia Patricia Remolina Rodríguez.
- **Presentación del trabajo final:** [`reports/presentacion.pdf`](reports/presentacion.pdf), 14 diapositivas; se regenera con `make articulo` desde [`reports/presentacion.html`](reports/presentacion.html).
- **Propuesta y cambio de alcance:** [`reports/propuesta.md`](reports/propuesta.md).
- **Referencias del método** (XGBoost, Optuna, SHAP, validación agrupada y otras): sección 7 del [artículo](reports/articulo.pdf).
