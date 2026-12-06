"""Guarda en la base lo que traen el recolector y la búsqueda en vivo. Cada escritura es idempotente."""

import pandas as pd
from sqlalchemy import Engine, delete, insert, select
from sqlalchemy.exc import IntegrityError

from vuelos import db

COLUMNAS = [c.name for c in db.vuelos_colombia.columns]


def _filas(df: pd.DataFrame, columnas: list[str]) -> list[dict]:
    tabla = df.reindex(columns=columnas).astype(object)
    return tabla.where(tabla.notna(), None).to_dict("records")


def guardar(
    motor: Engine, opciones: pd.DataFrame, historial: pd.DataFrame, resumen: pd.DataFrame, fuente: str,
    actualizar: bool = False,
) -> int:
    """Inserta lo que no exista todavía y devuelve cuántas opciones nuevas entraron.

    Con `actualizar`, las que ya existían se reescriben: así el ETL deja al día su precio esperado
    cuando el modelo se recalibra. Si otra escritura simultánea guardó las mismas filas (dos búsquedas iguales a la
    vez), se reintenta una vez: la segunda pasada ya las encuentra y no las repite.
    """
    db.crear_tablas(motor)
    try:
        return _guardar(motor, opciones, historial, resumen, fuente, actualizar)
    except IntegrityError:
        return _guardar(motor, opciones, historial, resumen, fuente, actualizar)


def _guardar(
    motor: Engine, opciones: pd.DataFrame, historial: pd.DataFrame, resumen: pd.DataFrame, fuente: str,
    actualizar: bool,
) -> int:
    nuevas = 0
    with motor.begin() as conn:
        if not opciones.empty:
            ids = opciones["id"].tolist()
            existentes = {i for (i,) in conn.execute(select(db.vuelos_colombia.c.id))} & set(ids)
            nuevas_n = len(ids) - len(existentes)
            if actualizar and existentes:
                conn.execute(delete(db.vuelos_colombia).where(db.vuelos_colombia.c.id.in_(sorted(existentes))))
                existentes = set()
            faltan = opciones[~opciones["id"].isin(existentes)].assign(fuente=fuente)
            if not faltan.empty:
                conn.execute(insert(db.vuelos_colombia), _filas(faltan, COLUMNAS))
            nuevas = nuevas_n
        for tabla, df, llave in (
            (db.historial_colombia, historial, ["origen", "destino", "fecha_vuelo", "dia"]),
            (db.resumen_colombia, resumen, ["origen", "destino", "fecha_vuelo", "consultado"]),
        ):
            for fila in _filas(df, [c.name for c in tabla.columns]):
                conn.execute(delete(tabla).where(*[tabla.c[k] == fila[k] for k in llave]))
                conn.execute(insert(tabla).values(**fila))
    return nuevas


def con_esperado(opciones: pd.DataFrame, esperado: pd.DataFrame | None) -> pd.DataFrame:
    df = opciones.copy()
    if esperado is not None and not esperado.empty:
        df = df.merge(esperado, on="id", how="left")
    else:
        df["precio_esperado"] = float("nan")
    df["descuento"] = (1 - df["precio"] / df["precio_esperado"]).round(4)
    return df
