import hashlib

import pandas as pd
import pytest

from vuelos import datos
from vuelos.config import CRUDO, HUELLA_CRUDO


def test_el_archivo_de_origen_es_el_documentado():
    assert hashlib.sha256(CRUDO.read_bytes()).hexdigest() == HUELLA_CRUDO


def test_lectura_completa_y_traducida():
    df = datos.leer()
    assert len(df) == 300153
    assert list(df.columns) == datos.COLUMNAS
    assert df["id"].is_unique
    assert set(df["clase"]) == {"economica", "ejecutiva"}
    assert set(df["salida"]) <= set(datos.ORDEN_FRANJAS)
    assert set(df["escalas"]) == {0, 1, 2}
    assert df["dias_anticipacion"].between(1, 49).all()


def _crudo(**cambios):
    fila = {
        "airline": "Vistara", "flight": "UK-1", "source_city": "Delhi", "departure_time": "Morning",
        "stops": "zero", "arrival_time": "Afternoon", "destination_city": "Mumbai", "class": "Economy",
        "duration": 2.0, "days_left": 5, "price": 5000,
    }
    fila.update(cambios)
    return pd.DataFrame([fila])


def test_rechaza_categorias_desconocidas():
    with pytest.raises(ValueError, match="salida"):
        datos.limpiar(_crudo(departure_time="Noon"))


def test_rechaza_valores_imposibles():
    with pytest.raises(ValueError, match="precio"):
        datos.limpiar(_crudo(price=0))
    with pytest.raises(ValueError, match="origen igual"):
        datos.limpiar(_crudo(destination_city="Delhi"))


def test_rechaza_columnas_faltantes():
    with pytest.raises(ValueError, match="Faltan columnas"):
        datos.limpiar(_crudo().drop(columns=["price"]))
