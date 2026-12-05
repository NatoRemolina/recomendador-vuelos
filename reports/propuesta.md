# Propuesta · Trabajo final, Ruta Avanzada

**Título:** Precio justo de vuelos: un modelo para señalar ofertas y decidir cuándo comprar
**Autora:** Natalia Patricia Remolina Rodríguez
**Diplomado de Análisis de Datos y Machine Learning en Python · Entrega: 5 de diciembre de 2026**

> **Cambio de alcance.** La primera versión de esta propuesta planteaba un recomendador entrenado con un estudio de elección («¿Cuál elegirías?») respondido por personas. El estudio no se pudo hacer a tiempo, y un recomendador entrenado solo con elecciones simuladas habría demostrado lo que uno mismo le puso. Por eso el trabajo pasó a un problema con etiquetas reales: estimar el precio de un vuelo. El recomendador se mantiene como uso del modelo: ordena las opciones por cuánto más baratas son de lo esperado.

## Problema
Quien compra un tiquete ve decenas de opciones y no sabe si un precio es bueno para ese vuelo, ni si comprar ya o esperar.

## Pregunta e hipótesis
**Pregunta:** ¿se puede estimar el precio justo de un vuelo que el modelo no ha visto, con un error útil para señalar ofertas y aconsejar cuándo comprar?

- **H1.** Un modelo aprendido reduce el error absoluto medio de una línea base (mediana por ruta, clase y escalas) en vuelos no vistos.
- **H2.** El mismo vuelo cuesta más si se compra con 1 a 3 días de anticipación que con 15 a 49.

## Datos
*Flight Price Prediction* (Kaggle, licencia CC0): 300 153 opciones de vuelo nacional en India publicadas en Ease My Trip entre febrero y marzo de 2022.

## Método
- **Línea base:** mediana del precio por ruta, clase y escalas.
- **Modelos:** Ridge, Random Forest y XGBoost ajustado con Optuna.
- **Validación:** validación cruzada de 5 pliegues agrupada por vuelo y una prueba final con el 20 % de los vuelos, con intervalos del 95 % por remuestreo de vuelos.
- **Explicación y seguimiento:** SHAP para explicar el modelo y MLflow para registrar los experimentos.

## Arquitectura
`docker compose up --build` levanta PostgreSQL, el ETL, la API FastAPI (`/health`, `/predict`, `/datos`, `/docs`) y una interfaz Streamlit con tablero.
