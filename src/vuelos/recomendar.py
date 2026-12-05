"""Recomendador de ofertas: ordena las opciones de una búsqueda por cuánto más baratas son de lo esperado.

El precio esperado de cada opción viene del modelo entrenado sin ese vuelo (fuera de pliegue), así
una opción no se juzga con un modelo que ya la conocía.
"""

import math

import pandas as pd

UMBRAL = 0.15


def etiqueta(descuento: float | None) -> str:
    if descuento is None or (isinstance(descuento, float) and math.isnan(descuento)):
        return "sin estimación"
    if descuento >= UMBRAL:
        return "oferta"
    if descuento <= -UMBRAL:
        return "cara"
    return "precio normal"


def dias_cercanos(disponibles: list[int], pedido: int) -> int | None:
    """El día con datos más cercano al pedido; ante un empate, el de más anticipación."""
    if not disponibles:
        return None
    return min(disponibles, key=lambda d: (abs(d - pedido), -d))


def ordenar(opciones: pd.DataFrame, top: int = 10) -> list[dict]:
    if opciones.empty:
        return []
    tabla = opciones.copy()
    if "descuento" not in tabla or tabla["descuento"].isna().all():
        tabla["descuento"] = 1 - tabla["precio"] / tabla["precio_esperado"]
    barata = tabla["precio"].min()
    rapida = tabla["duracion_h"].min()
    tabla = tabla.sort_values(["descuento", "precio", "id"], ascending=[False, True, True], na_position="last")
    salida = []
    for posicion, fila in enumerate(tabla.head(top).itertuples(index=False), start=1):
        descuento = None if pd.isna(fila.descuento) else round(float(fila.descuento), 4)
        esperado = None if pd.isna(fila.precio_esperado) else round(float(fila.precio_esperado))
        salida.append(
            {
                "posicion": posicion,
                "id": fila.id if isinstance(fila.id, str) else int(fila.id),
                "aerolinea": fila.aerolinea,
                "vuelo": fila.vuelo,
                "salida": fila.salida,
                "llegada": fila.llegada,
                "escalas": int(fila.escalas),
                "duracion_h": float(fila.duracion_h),
                "precio": int(fila.precio),
                "precio_esperado": esperado,
                "descuento": descuento,
                "etiqueta": etiqueta(descuento),
                "mas_barata": bool(fila.precio == barata),
                "mas_rapida": bool(fila.duracion_h == rapida),
            }
        )
    return salida
