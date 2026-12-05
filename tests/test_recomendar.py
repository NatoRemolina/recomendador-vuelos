import math

import pandas as pd

from vuelos import recomendar


def _opciones(precios, esperados, duraciones=None):
    n = len(precios)
    return pd.DataFrame(
        {
            "id": range(n),
            "aerolinea": ["A"] * n,
            "vuelo": [f"V{i}" for i in range(n)],
            "salida": ["mañana"] * n,
            "llegada": ["tarde"] * n,
            "escalas": [0] * n,
            "duracion_h": duraciones or [2.0] * n,
            "precio": precios,
            "precio_esperado": esperados,
            "descuento": [float("nan")] * n,
        }
    )


def test_etiquetas():
    assert recomendar.etiqueta(0.2) == "oferta"
    assert recomendar.etiqueta(0.0) == "precio normal"
    assert recomendar.etiqueta(-0.3) == "cara"
    assert recomendar.etiqueta(None) == "sin estimación"
    assert recomendar.etiqueta(math.nan) == "sin estimación"


def test_ordena_por_descuento_y_marca_barata_y_rapida():
    salida = recomendar.ordenar(_opciones([100, 80, 120], [100, 120, 200], [3.0, 5.0, 1.0]))
    assert [o["id"] for o in salida] == [2, 1, 0]
    assert salida[0]["etiqueta"] == "oferta" and salida[0]["mas_rapida"]
    assert [o["mas_barata"] for o in salida] == [False, True, False]


def test_precios_identicos_y_sin_estimacion():
    salida = recomendar.ordenar(_opciones([100, 100], [None, 100]))
    assert salida[0]["id"] == 1
    assert salida[1]["etiqueta"] == "sin estimación"
    assert all(o["mas_barata"] for o in salida)


def test_vacio_y_top():
    assert recomendar.ordenar(_opciones([], [])) == []
    assert len(recomendar.ordenar(_opciones([1, 2, 3], [2, 2, 2]), top=2)) == 2


def test_dias_cercanos():
    assert recomendar.dias_cercanos([5, 10, 20], 12) == 10
    assert recomendar.dias_cercanos([10, 14], 12) == 14
    assert recomendar.dias_cercanos([], 12) is None
