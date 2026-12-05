"""ETL: datalake/raw → datalake/processed → base de datos. Es idempotente.

Une cada opción del catálogo con su precio esperado fuera de pliegue (models/precio_esperado.parquet),
calcula el descuento frente a lo esperado y registra la ficha del modelo vigente.

Uso: python -m vuelos.etl
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, func, insert, select

from vuelos import datos, db
from vuelos.colombia import almacen
from vuelos.colombia import datos as datos_colombia
from vuelos.config import CRUDO, MODELOS, PROCESADO


def preparar(crudo: Path = CRUDO, dir_modelos: Path = MODELOS, salida: Path | None = PROCESADO) -> pd.DataFrame:
    df = datos.leer(crudo)
    esperado = dir_modelos / "precio_esperado.parquet"
    if esperado.exists():
        df = df.merge(pd.read_parquet(esperado), on="id", how="left")
    else:
        df["precio_esperado"] = float("nan")
    df["descuento"] = (1 - df["precio"] / df["precio_esperado"]).round(4)
    if salida is not None:
        salida.mkdir(parents=True, exist_ok=True)
        df.to_parquet(salida / "vuelos.parquet", index=False)
    return df


def _registros(df: pd.DataFrame) -> list[tuple]:
    tabla = df[db.COLUMNAS_VUELOS].astype(object)
    tabla = tabla.where(tabla.notna(), None)
    return [tuple(fila) for fila in tabla.itertuples(index=False, name=None)]


def cargar(motor: Engine, df: pd.DataFrame) -> str:
    """Carga el catálogo. Si ya está igual (mismas filas y mismo total de precios esperados), no hace nada."""
    db.crear_tablas(motor)
    with motor.connect() as conn:
        filas, suma = conn.execute(
            select(func.count(), func.coalesce(func.sum(db.vuelos.c.precio_esperado), 0))
        ).one()
    if filas == len(df) and round(float(suma)) == round(float(df["precio_esperado"].fillna(0).sum())):
        return "igual"
    registros = _registros(df)
    with motor.begin() as conn:
        conn.execute(db.vuelos.delete())
        if motor.dialect.name == "postgresql":
            crudo = conn.connection.dbapi_connection
            columnas = ", ".join(db.COLUMNAS_VUELOS)
            with crudo.cursor() as cur, cur.copy(f"COPY vuelos ({columnas}) FROM STDIN") as copia:
                for fila in registros:
                    copia.write_row(fila)
        else:
            conn.execute(insert(db.vuelos), [dict(zip(db.COLUMNAS_VUELOS, f, strict=True)) for f in registros])
    return "cargado"


def registrar_ficha(motor: Engine, dir_modelos: Path = MODELOS) -> str:
    ruta = dir_modelos / "ficha.json"
    if not ruta.exists():
        return "sin ficha"
    ficha = json.loads(ruta.read_text())
    db.crear_tablas(motor)
    with motor.begin() as conn:
        existe = conn.execute(select(db.modelos.c.version).where(db.modelos.c.version == ficha["version"])).first()
        if existe:
            return "igual"
        conn.execute(
            insert(db.modelos).values(
                version=ficha["version"],
                modelo=ficha["modelo_servido"],
                entrenado=ficha["entrenado"],
                ficha=ficha,
                cargado=datetime.now(UTC),
            )
        )
    return "registrada"


def cargar_colombia(motor: Engine, carpeta: Path = datos_colombia.CARPETA, dir_modelos: Path = MODELOS) -> str:
    """Rutas Colombia → Estados Unidos: solo si hay respuestas del buscador guardadas en el equipo."""
    if not carpeta.exists() or not any(carpeta.glob("*.json")):
        return "sin datos del buscador"
    opciones, historial, resumen = datos_colombia.leer(carpeta)
    archivo = dir_modelos / "colombia" / "precio_esperado.parquet"
    esperado = pd.read_parquet(archivo) if archivo.exists() else None
    nuevas = almacen.guardar(motor, almacen.con_esperado(opciones, esperado), historial, resumen, "recolector")
    return f"{nuevas} opciones nuevas de {len(opciones)}"


def main() -> None:
    motor = db.motor()
    df = preparar()
    print(f"ETL: {len(df)} opciones preparadas")
    print(f"ETL: catálogo {cargar(motor, df)}")
    print(f"ETL: ficha {registrar_ficha(motor)}")
    print(f"ETL: Colombia → Estados Unidos: {cargar_colombia(motor)}")


if __name__ == "__main__":
    main()
