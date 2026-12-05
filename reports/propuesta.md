# Propuesta · Trabajo final, Ruta Avanzada

**Título:** ¿Qué vuelo elegirías? Un recomendador que aprende a ordenar opciones de viaje de trabajo
**Autora:** Natalia Patricia Remolina Rodríguez
**Diplomado de Análisis de Datos y Machine Learning en Python · Entrega: 5 de diciembre de 2026**

## Problema
Quien organiza un viaje de trabajo compara decenas de vuelos, y el más barato rara vez es el que conviene: puede ser una tarifa básica sin cambios, tener dos escalas o llegar tarde. Los buscadores ordenan por precio. Una plataforma propia de cotización de viajes ordena por una regla fija de «costo total esperado» (precio, equipaje, riesgo de cambio de fecha, traslado). Ninguna de las dos se ha contrastado con lo que la gente elige.

## Pregunta e hipótesis
**Pregunta:** cuando una persona elige un vuelo para un viaje de trabajo, ¿un modelo que aprende de elecciones ordena las opciones mejor que «el más barato» y que la regla de costo total esperado?

**Hipótesis:** el modelo aprendido deja la opción elegida entre sus tres primeras más veces que la regla de costo total, medido sobre elecciones de personas que no vio al entrenar. Se contrasta con validación cruzada agrupada por persona e intervalos del 95 % por remuestreo.

## Datos
| Capa | Fuente | Uso |
|---|---|---|
| Opciones de vuelo | «Flight Prices» (Expedia, Kaggle, licencia CC BY 4.0): itinerarios de 16 aeropuertos de EE. UU., abril a octubre de 2022, con tarifa, tipo de tarifa, reembolso, escalas, duración y horarios. Se versiona una muestra de menos de 50 MB | Conjuntos reales de opciones |
| Elecciones | Estudio propio «¿Cuál elegirías?»: cada persona ve 12 escenarios con 6 opciones reales en orden aleatorio y elige una. Respuestas anónimas, sin datos personales. Meta: 300 sesiones | La etiqueta; de aquí salen las cifras del artículo |
| Elecciones simuladas | Viajeros con preferencias conocidas sobre el mismo catálogo | Comprobar que el método recupera preferencias conocidas y estudiar cuántos datos hacen falta. No entran en las cifras principales |

## Método
- **Líneas base:** azar, la más barata, la más rápida y la regla de costo total esperado.
- **Modelos:** logit condicional (elección discreta, interpretable) y árboles que aprenden a ordenar (XGBoost, objetivo `rank:ndcg`) con búsqueda de hiperparámetros.
- **Evaluación:** acierto en la primera y en las tres primeras, MRR y NDCG@3; cinco pliegues agrupados por persona; techo de acierto estimado con un escenario repetido.
- **Explicación:** coeficientes del logit (cuánto se paga por una hora menos o por un vuelo directo) y valores SHAP por opción.
- **Ciclo:** experimentos en MLflow, modelo versionado con su ficha y registro de cada predicción en la base.

## Arquitectura (boceto)
```mermaid
flowchart LR
  U[Persona] --> F[Interfaz · Streamlit<br/>Recomendar · ¿Cuál elegirías? · Tablero]
  F -->|JSON| A[API · FastAPI<br/>/health /predict /datos /docs]
  A -->|SQL| B[(PostgreSQL<br/>opciones · respuestas · predicciones)]
  M[models/ · modelo y ficha] --> A
  E[ETL · datalake → BD] --> B
  W[Búsqueda web opcional<br/>respeta robots.txt] -.-> B
```
Todo levanta con `docker compose up --build`, sin claves.

## Límites previstos
- Las elecciones son declaradas: la persona dice qué elegiría, no compra.
- El catálogo es de 2022, solo de ida y solo de EE. UU.
- Si el modelo no supera a la regla, ese es el resultado y así se reporta.

## Consultas al docente
1. ¿Se aceptan como datos propios las respuestas anónimas de un estudio de elección hecho con la misma interfaz del proyecto?
2. ¿El trabajo puede ser individual con este alcance?
