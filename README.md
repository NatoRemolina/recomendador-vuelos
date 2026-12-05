# ¿Qué vuelo elegirías? Recomendador de vuelos para viajes de trabajo

Trabajo final de la Ruta Avanzada del Diplomado de Análisis de Datos y Machine Learning en Python (Universidad de Antioquia).

> **Estado: esqueleto.** El repositorio tiene la estructura y la propuesta; los servicios todavía no están construidos. Este aviso se quita cuando `docker compose up --build` levante el sistema completo.

## Pregunta
Cuando una persona elige un vuelo para un viaje de trabajo, ¿un modelo que aprende de elecciones ordena las opciones mejor que «el más barato» y que una regla fija de costo total esperado?

La propuesta completa está en [reports/propuesta.md](reports/propuesta.md).

## Estructura
| Carpeta | Contenido |
|---|---|
| `notebooks/` | Exploración, modelado y evaluación, en orden |
| `datalake/raw/` | Datos de origen: muestra del catálogo de vuelos y respuestas anónimas del estudio |
| `datalake/processed/` | Tablas listas para cargar en la base |
| `src/` | Módulos de datos, rasgos, simulación y modelos |
| `models/` | Modelo entrenado y su ficha de versión |
| `services/api/` | API FastAPI: `/health`, `/predict`, `/datos`, `/docs` |
| `services/frontend/` | Interfaz: recomendar, estudio «¿Cuál elegirías?» y tablero |
| `services/etl/` | Carga `datalake/processed/` en PostgreSQL |
| `services/buscador/` | Opcional: enriquecimiento desde fuentes públicas que lo permiten |
| `reports/` | Propuesta, figuras y artículo |

## Fuentes de datos
- **Flight Prices** (Expedia, publicado en Kaggle por Dillon Wong), licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Aquí se versiona una muestra; el archivo completo (31 GB) se descarga aparte.
- **Estudio de elección propio:** respuestas anónimas, sin datos personales.
