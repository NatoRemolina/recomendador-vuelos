"""Tablas de la base. El mismo esquema corre en PostgreSQL (Docker) y en SQLite (pruebas)."""

from functools import lru_cache

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Engine,
    Float,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    create_engine,
)

from vuelos.config import DATABASE_URL

metadata = MetaData()

vuelos = Table(
    "vuelos",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("aerolinea", String(40), nullable=False),
    Column("vuelo", String(20), nullable=False),
    Column("origen", String(20), nullable=False),
    Column("salida", String(20), nullable=False),
    Column("escalas", SmallInteger, nullable=False),
    Column("llegada", String(20), nullable=False),
    Column("destino", String(20), nullable=False),
    Column("clase", String(12), nullable=False),
    Column("duracion_h", Float, nullable=False),
    Column("dias_anticipacion", SmallInteger, nullable=False),
    Column("precio", Integer, nullable=False),
    Column("precio_esperado", Float),
    Column("descuento", Float),
)
Index("ix_vuelos_busqueda", vuelos.c.origen, vuelos.c.destino, vuelos.c.clase, vuelos.c.dias_anticipacion)

predicciones = Table(
    "predicciones",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("creado", DateTime(timezone=True), nullable=False),
    Column("tipo", String(20), nullable=False),
    Column("version_modelo", String(40), nullable=False),
    Column("entrada", JSON, nullable=False),
    Column("resultado", JSON, nullable=False),
    Column("ms", Integer, nullable=False),
)
Index("ix_predicciones_creado", predicciones.c.creado)

modelos = Table(
    "modelos",
    metadata,
    Column("version", String(40), primary_key=True),
    Column("modelo", String(40), nullable=False),
    Column("entrenado", String(40), nullable=False),
    Column("ficha", JSON, nullable=False),
    Column("cargado", DateTime(timezone=True), nullable=False),
)

COLUMNAS_VUELOS = [c.name for c in vuelos.columns]


@lru_cache
def motor(url: str | None = None) -> Engine:
    return create_engine(url or DATABASE_URL, pool_pre_ping=True)


def crear_tablas(m: Engine) -> None:
    metadata.create_all(m)
