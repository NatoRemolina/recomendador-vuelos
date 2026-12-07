"""Guarda en la base lo que traen el recolector y la búsqueda en vivo. Cada escritura es idempotente."""

import numpy as np
import pandas as pd
from sqlalchemy import Engine, bindparam, func, select, update

from vuelos import db

COLUMNAS = [c.name for c in db.vuelos_colombia.columns]


def _filas(df: pd.DataFrame, columnas: list[str]) -> list[dict]:
    tabla = df.reindex(columns=columnas).astype(object)
    return tabla.where(tabla.notna(), None).to_dict("records")


def _insertar(dialecto: str):
    if dialecto == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as insertar
    elif dialecto == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as insertar
    else:  # pragma: no cover - el sistema solo usa PostgreSQL y las pruebas SQLite
        raise NotImplementedError(f"Base no soportada: {dialecto}")
    return insertar


def guardar(
    motor: Engine, opciones: pd.DataFrame, historial: pd.DataFrame, resumen: pd.DataFrame, fuente: str,
    actualizar: bool = False,
) -> int:
    """Inserta lo que no exista todavía y devuelve cuántas opciones nuevas entraron.

    Cada escritura es un INSERT ... ON CONFLICT, así que varias búsquedas iguales a la vez no chocan entre sí.
    Con `actualizar`, las opciones que ya existían se reescriben (así el ETL deja al día su precio esperado cuando
    el modelo se recalibra), pero un precio esperado vacío no borra el que ya había y se conserva la fuente
    original (catálogo o búsqueda en vivo). El historial y el resumen de la ruta siempre quedan con el último dato.
    """
    db.crear_tablas(motor)
    t = db.vuelos_colombia
    nuevas = 0
    with motor.begin() as conn:
        insertar = _insertar(conn.dialect.name)
        if not opciones.empty:
            filas = _filas(opciones.drop_duplicates("id").assign(fuente=fuente), COLUMNAS)
            orden = insertar(t)
            if actualizar:
                ids = [f["id"] for f in filas]
                existentes = {i for (i,) in conn.execute(select(t.c.id).where(t.c.id.in_(ids)))}
                nuevas = len(ids) - len(existentes)
                conservar = {"id", "fuente"}
                cambios = {c.name: orden.excluded[c.name] for c in t.columns if c.name not in conservar}
                for columna in ("precio_esperado", "descuento"):
                    cambios[columna] = func.coalesce(orden.excluded[columna], t.c[columna])
                conn.execute(orden.on_conflict_do_update(index_elements=["id"], set_=cambios), filas)
            else:
                insertadas = conn.execute(orden.on_conflict_do_nothing(index_elements=["id"]).returning(t.c.id), filas)
                nuevas = len(insertadas.all())
        for tabla, df in ((db.historial_colombia, historial), (db.resumen_colombia, resumen)):
            filas = _filas(df, [c.name for c in tabla.columns])
            if not filas:
                continue
            llave = [c.name for c in tabla.primary_key.columns]
            orden = insertar(tabla)
            resto = {c.name: orden.excluded[c.name] for c in tabla.columns if c.name not in llave}
            conn.execute(orden.on_conflict_do_update(index_elements=llave, set_=resto), filas)
    return nuevas


def con_esperado(opciones: pd.DataFrame, esperado: pd.DataFrame | None) -> pd.DataFrame:
    df = opciones.copy()
    if esperado is not None and not esperado.empty:
        df = df.merge(esperado, on="id", how="left")
    else:
        df["precio_esperado"] = float("nan")
    df["descuento"] = (1 - df["precio"] / df["precio_esperado"]).round(4)
    return df


def completar_esperado(motor: Engine, modelo) -> int:
    """Estima con el modelo servido las opciones que no traen precio esperado y devuelve cuántas completó.

    Son las que el ETL carga de las respuestas guardadas en el equipo: no están en las tablas versionadas, así que
    el modelo no las vio al entrenar y su estimación no es de muestra.
    """
    if modelo is None:
        return 0
    from vuelos.modelos import RASGOS  # aquí y no arriba: la imagen del ETL no instala scikit-learn

    t = db.vuelos_colombia
    with motor.connect() as conn:
        faltan = pd.DataFrame(conn.execute(select(t).where(t.c.precio_esperado.is_(None))).mappings().all())
    if faltan.empty:
        return 0
    esperado = np.exp(modelo.predict(faltan[RASGOS])).round(1)
    filas = [
        {"clave": i, "esperado": float(e), "descuento": round(float(1 - p / e), 4)}
        for i, p, e in zip(faltan["id"], faltan["precio"], esperado, strict=True)
    ]
    with motor.begin() as conn:
        conn.execute(
            update(t).where(t.c.id == bindparam("clave"))
            .values(precio_esperado=bindparam("esperado"), descuento=bindparam("descuento")),
            filas,
        )
    return len(filas)
