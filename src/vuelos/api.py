"""API del servicio: precio justo de un vuelo, curva por anticipación, ofertas y datos para el tablero."""

import json
import logging
import math
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Engine, case, desc, func, insert, select
from sqlalchemy.exc import SQLAlchemyError

from vuelos import __version__, datos, db, recomendar
from vuelos.colombia import almacen as almacen_colombia
from vuelos.colombia import datos as datos_colombia
from vuelos.colombia import rutas as rutas_colombia
from vuelos.config import MODELOS, MONEDA
from vuelos.modelos import RASGOS

registro = logging.getLogger("vuelos.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

Aerolinea = Literal[tuple(datos.AEROLINEAS.values())]
Ciudad = Literal[tuple(datos.CIUDADES)]
Franja = Literal[tuple(datos.ORDEN_FRANJAS)]
Clase = Literal["economica", "ejecutiva"]


class Ruta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origen: Ciudad
    destino: Ciudad

    @model_validator(mode="after")
    def _distintas(self):
        if self.origen == self.destino:
            raise ValueError("El origen y el destino deben ser distintos")
        return self


class Perfil(Ruta):
    aerolinea: Aerolinea
    salida: Franja
    llegada: Franja
    escalas: int = Field(ge=0, le=2, description="0, 1 o 2 (2 significa dos o más)")
    clase: Clase
    duracion_h: float = Field(gt=0, le=50)


class VueloEntrada(Perfil):
    dias_anticipacion: int = Field(ge=1, le=49)

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "aerolinea": "Vistara",
                    "origen": "Delhi",
                    "destino": "Mumbai",
                    "salida": "mañana",
                    "llegada": "tarde",
                    "escalas": 0,
                    "clase": "economica",
                    "duracion_h": 2.25,
                    "dias_anticipacion": 10,
                }
            ]
        },
    )


class Prediccion(BaseModel):
    precio_esperado: int
    intervalo_80: tuple[int, int]
    moneda: str = MONEDA
    version_modelo: str
    prediccion_id: int | None


class PuntoCurva(BaseModel):
    dias_anticipacion: int
    precio_esperado: int


class Curva(BaseModel):
    puntos: list[PuntoCurva]
    dias_actuales: int
    mejor_dia: int
    ahorro_esperando: int
    consejo: str
    version_modelo: str
    prediccion_id: int | None


class CurvaEntrada(Perfil):
    dias_actuales: int = Field(default=30, ge=1, le=49)


class Consulta(Ruta):
    clase: Clase = "economica"
    dias_anticipacion: int = Field(default=15, ge=1, le=49)
    top: int = Field(default=10, ge=1, le=50)


class Opcion(BaseModel):
    posicion: int
    id: int
    aerolinea: str
    vuelo: str
    salida: str
    llegada: str
    escalas: int
    duracion_h: float
    precio: int
    precio_esperado: int | None
    descuento: float | None
    etiqueta: str
    mas_barata: bool
    mas_rapida: bool


class Recomendacion(BaseModel):
    opciones: list[Opcion]
    dias_usados: int
    aviso: str | None
    total_opciones: int
    version_modelo: str
    prediccion_id: int | None


def _cargar_modelo(dir_modelos: Path):
    archivo, ficha = dir_modelos / "modelo.joblib", dir_modelos / "ficha.json"
    if not archivo.exists() or not ficha.exists():
        registro.warning("No hay modelo en %s: /predict responderá 503", dir_modelos)
        return None, None
    return joblib.load(archivo), json.loads(ficha.read_text())


def _apto_json(valor):
    """Los números no finitos (NaN, infinito) no caben en JSON: en el detalle del error van como texto."""
    if isinstance(valor, float) and not math.isfinite(valor):
        return str(valor)
    if isinstance(valor, dict):
        return {clave: _apto_json(v) for clave, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [_apto_json(v) for v in valor]
    return valor


def crear_app(
    motor: Engine | None = None, dir_modelos: Path | None = None, carpeta_colombia: Path | None = None
) -> FastAPI:
    @asynccontextmanager
    async def vida(app: FastAPI):
        app.state.motor = motor or db.motor()
        try:
            db.crear_tablas(app.state.motor)
        except SQLAlchemyError as error:
            registro.error("No se pudo preparar la base: %s", type(error).__name__)
        app.state.modelo, app.state.ficha = _cargar_modelo(dir_modelos or MODELOS)
        try:
            completadas = almacen_colombia.completar_esperado(app.state.motor, colombia.modelo)
            if completadas:
                registro.info("Precio esperado calculado para %s opciones de Colombia que no lo tenían", completadas)
        except SQLAlchemyError as error:
            registro.error("No se pudo completar el precio esperado de Colombia: %s", type(error).__name__)
        yield

    colombia = rutas_colombia.construir(dir_modelos or MODELOS, carpeta_colombia or datos_colombia.CARPETA)

    app = FastAPI(
        title="Precio justo de vuelos",
        version=__version__,
        description="Predice el precio esperado de un vuelo, aconseja cuándo comprar y recomienda ofertas.",
        lifespan=vida,
    )

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(request: Request, error: RequestValidationError):
        # Sin esto, una entrada con NaN o infinito se rechaza bien pero el 422 no se puede escribir y sale un 500.
        return JSONResponse(status_code=422, content={"detail": _apto_json(jsonable_encoder(error.errors()))})

    @app.middleware("http")
    async def medir(request: Request, siguiente):
        inicio = time.perf_counter()
        respuesta = await siguiente(request)
        registro.info("%s %s %s %.0f ms", request.method, request.url.path, respuesta.status_code,
                      (time.perf_counter() - inicio) * 1000)
        return respuesta

    def version(request: Request) -> str:
        ficha = request.app.state.ficha
        return ficha["version"] if ficha else "sin-modelo"

    def exigir_modelo(request: Request):
        if request.app.state.modelo is None:
            raise HTTPException(503, "Modelo no disponible: ejecuta `make entrenar` y reinicia la API")
        return request.app.state.modelo

    def anotar(request: Request, tipo: str, entrada: dict, resultado: dict, inicio: float) -> int | None:
        try:
            with request.app.state.motor.begin() as conn:
                fila = conn.execute(
                    insert(db.predicciones)
                    .values(
                        creado=datetime.now(UTC),
                        tipo=tipo,
                        version_modelo=version(request),
                        entrada=entrada,
                        resultado=resultado,
                        ms=int((time.perf_counter() - inicio) * 1000),
                    )
                    .returning(db.predicciones.c.id)
                ).scalar_one()
            return int(fila)
        except SQLAlchemyError as error:
            registro.error("No se pudo registrar la predicción: %s", type(error).__name__)
            return None

    def predecir(modelo, filas: list[dict]) -> np.ndarray:
        return np.exp(modelo.predict(pd.DataFrame(filas)[RASGOS]))

    @app.get("/health")
    def salud(request: Request):
        try:
            with request.app.state.motor.connect() as conn:
                n = conn.execute(select(func.count()).select_from(db.vuelos)).scalar_one()
        except SQLAlchemyError:
            raise HTTPException(503, "Base de datos sin conexión") from None
        return {
            "estado": "ok",
            "base": "ok",
            "vuelos": int(n),
            "modelo": request.app.state.modelo is not None,
            "version_modelo": version(request),
        }

    @app.post("/predict", response_model=Prediccion)
    def predict(entrada: VueloEntrada, request: Request):
        inicio = time.perf_counter()
        modelo = exigir_modelo(request)
        precio = float(predecir(modelo, [entrada.model_dump()])[0])
        r = request.app.state.ficha["residuo_log"]
        resultado = {
            "precio_esperado": round(precio),
            "intervalo_80": (round(precio * np.exp(r["q10"])), round(precio * np.exp(r["q90"]))),
        }
        pid = anotar(request, "precio", entrada.model_dump(), resultado, inicio)
        return {**resultado, "version_modelo": version(request), "prediccion_id": pid}

    @app.post("/predict/curva", response_model=Curva)
    def curva(entrada: CurvaEntrada, request: Request):
        """Precio esperado del mismo vuelo para cada anticipación, y si conviene esperar."""
        inicio = time.perf_counter()
        modelo = exigir_modelo(request)
        base = entrada.model_dump(exclude={"dias_actuales"})
        dias = list(range(1, 50))
        precios = predecir(modelo, [{**base, "dias_anticipacion": d} for d in dias])
        puntos = [
            {"dias_anticipacion": d, "precio_esperado": round(float(p))}
            for d, p in zip(dias, precios, strict=True)
        ]
        actual = puntos[entrada.dias_actuales - 1]["precio_esperado"]
        futuros = puntos[: entrada.dias_actuales]
        mejor = min(futuros, key=lambda p: (p["precio_esperado"], -p["dias_anticipacion"]))
        ahorro = actual - mejor["precio_esperado"]
        if ahorro <= 0.03 * actual:
            consejo = "Compra ahora: según el modelo, esperar no lo abarata."
        else:
            consejo = (f"Esperar hasta {mejor['dias_anticipacion']} días antes podría ahorrar unas {ahorro:,} "
                       f"{MONEDA}, pero es una estimación promedio, no una garantía.").replace(",", ".")
        resultado = {"dias_actuales": entrada.dias_actuales, "mejor_dia": mejor["dias_anticipacion"],
                     "ahorro_esperando": ahorro, "consejo": consejo}
        pid = anotar(request, "curva", entrada.model_dump(), resultado, inicio)
        return {"puntos": puntos, **resultado, "version_modelo": version(request), "prediccion_id": pid}

    @app.post("/recomendar", response_model=Recomendacion)
    def recomendar_ofertas(consulta: Consulta, request: Request):
        inicio = time.perf_counter()
        t = db.vuelos
        filtro = (t.c.origen == consulta.origen) & (t.c.destino == consulta.destino) & (t.c.clase == consulta.clase)
        with request.app.state.motor.connect() as conn:
            disponibles = [d for (d,) in conn.execute(select(t.c.dias_anticipacion).where(filtro).distinct())]
            dias = recomendar.dias_cercanos(disponibles, consulta.dias_anticipacion)
            if dias is None:
                raise HTTPException(404, f"No hay vuelos de {consulta.origen} a {consulta.destino} en clase "
                                         f"{consulta.clase} en el catálogo")
            filas = conn.execute(select(t).where(filtro & (t.c.dias_anticipacion == dias))).mappings().all()
        opciones = recomendar.ordenar(pd.DataFrame(filas), consulta.top)
        aviso = None
        if dias != consulta.dias_anticipacion:
            aviso = f"No hay datos con {consulta.dias_anticipacion} días de anticipación; se muestran los de {dias}."
        resultado = {"dias_usados": dias, "total_opciones": len(filas),
                     "primera": opciones[0]["vuelo"] if opciones else None}
        pid = anotar(request, "recomendacion", consulta.model_dump(), resultado, inicio)
        return {"opciones": opciones, "dias_usados": dias, "aviso": aviso, "total_opciones": len(filas),
                "version_modelo": version(request), "prediccion_id": pid}

    @app.get("/datos")
    def listar_datos(
        request: Request,
        origen: Ciudad | None = None,
        destino: Ciudad | None = None,
        clase: Clase | None = None,
        limite: int = Query(50, ge=1, le=500),
        desplazamiento: int = Query(0, ge=0, le=10_000_000),
    ):
        """Catálogo de opciones de vuelo, paginado, con su precio esperado y su descuento."""
        t = db.vuelos
        consulta = select(t)
        for columna, valor in (("origen", origen), ("destino", destino), ("clase", clase)):
            if valor is not None:
                consulta = consulta.where(t.c[columna] == valor)
        with request.app.state.motor.connect() as conn:
            total = conn.execute(select(func.count()).select_from(consulta.subquery())).scalar_one()
            filas = conn.execute(consulta.order_by(t.c.id).limit(limite).offset(desplazamiento)).mappings().all()
        return {
            "total": int(total),
            "limite": limite,
            "desplazamiento": desplazamiento,
            "filas": [dict(f) for f in filas],
        }

    @app.get("/datos/resumen")
    def resumen_datos(request: Request):
        """Agregados del catálogo para el tablero (promedios por anticipación, aerolínea y escalas)."""
        t = db.vuelos
        with request.app.state.motor.connect() as conn:
            total = conn.execute(select(func.count(), func.count(func.distinct(t.c.vuelo)))).one()
            ofertas = conn.execute(select(func.count()).where(t.c.descuento >= recomendar.UMBRAL)).scalar_one()

            def agrupar(*columnas):
                cols = [t.c[c] for c in columnas]
                q = select(*cols, func.avg(t.c.precio).label("precio_medio"), func.count().label("n"))
                return [dict(f) for f in conn.execute(q.group_by(*cols).order_by(*cols)).mappings()]

            return {
                "filas": int(total[0]),
                "vuelos": int(total[1]),
                "ofertas": int(ofertas),
                "por_anticipacion": agrupar("clase", "dias_anticipacion"),
                "por_aerolinea": agrupar("clase", "aerolinea"),
                "por_escalas": agrupar("clase", "escalas"),
                "por_ruta": agrupar("origen", "destino"),
            }

    @app.get("/recomendaciones/resumen")
    def resumen_recomendaciones(
        request: Request,
        clase: Clase = "economica",
        top: int = Query(10, ge=1, le=50),
    ):
        """Lo que recomienda el sistema, agregado para el tablero: ofertas por ruta, cuánto cuesta comprar
        tarde en cada ruta, las mayores ofertas del catálogo y las últimas recomendaciones pedidas."""
        t, p = db.vuelos, db.predicciones
        es_oferta = case((t.c.descuento >= recomendar.UMBRAL, 1), else_=0)
        tarde = case((t.c.dias_anticipacion <= 3, t.c.precio))
        temprano = case((t.c.dias_anticipacion >= 15, t.c.precio))
        with request.app.state.motor.connect() as conn:
            rutas = conn.execute(
                select(
                    t.c.origen,
                    t.c.destino,
                    func.count().label("opciones"),
                    func.sum(es_oferta).label("ofertas"),
                    func.avg(tarde).label("precio_tarde"),
                    func.avg(temprano).label("precio_temprano"),
                )
                .where(t.c.clase == clase)
                .group_by(t.c.origen, t.c.destino)
                .order_by(t.c.origen, t.c.destino)
            ).mappings().all()
            mejores = conn.execute(
                select(t)
                .where(t.c.clase == clase, t.c.descuento.is_not(None))
                .order_by(desc(t.c.descuento), t.c.precio, t.c.id)
                .limit(top)
            ).mappings().all()
            ultimas = conn.execute(
                select(p.c.id, p.c.creado, p.c.entrada, p.c.resultado)
                .where(p.c.tipo == "recomendacion")
                .order_by(desc(p.c.id))
                .limit(10)
            ).mappings().all()
        por_ruta = []
        for r in rutas:
            ofertas = int(r["ofertas"] or 0)
            sobreprecio = None
            if r["precio_tarde"] and r["precio_temprano"]:
                sobreprecio = round(float(r["precio_tarde"]) / float(r["precio_temprano"]), 3)
            por_ruta.append(
                {
                    "origen": r["origen"],
                    "destino": r["destino"],
                    "opciones": int(r["opciones"]),
                    "ofertas": ofertas,
                    "pct_ofertas": round(ofertas / r["opciones"], 4) if r["opciones"] else 0.0,
                    "sobreprecio_comprar_tarde": sobreprecio,
                }
            )
        total = sum(r["opciones"] for r in por_ruta)
        return {
            "clase": clase,
            "umbral_oferta": recomendar.UMBRAL,
            "opciones": total,
            "ofertas": sum(r["ofertas"] for r in por_ruta),
            "por_ruta": por_ruta,
            "mejores_ofertas": [
                {
                    "id": int(f["id"]),
                    "ruta": f"{f['origen']} → {f['destino']}",
                    "dias_anticipacion": int(f["dias_anticipacion"]),
                    "aerolinea": f["aerolinea"],
                    "vuelo": f["vuelo"],
                    "escalas": int(f["escalas"]),
                    "duracion_h": float(f["duracion_h"]),
                    "precio": int(f["precio"]),
                    "precio_esperado": round(float(f["precio_esperado"])),
                    "descuento": round(float(f["descuento"]), 4),
                }
                for f in mejores
            ],
            "ultimas": [
                {
                    "id": int(u["id"]),
                    "creado": u["creado"].isoformat() if isinstance(u["creado"], datetime) else u["creado"],
                    "ruta": f"{u['entrada'].get('origen')} → {u['entrada'].get('destino')}",
                    "clase": u["entrada"].get("clase"),
                    "dias_pedidos": u["entrada"].get("dias_anticipacion"),
                    "dias_usados": u["resultado"].get("dias_usados"),
                    "opciones": u["resultado"].get("total_opciones"),
                    "primera": u["resultado"].get("primera"),
                }
                for u in ultimas
            ],
        }

    @app.get("/metricas")
    def metricas(request: Request):
        """Ficha del modelo servido y uso registrado de la API."""
        p = db.predicciones
        with request.app.state.motor.connect() as conn:
            ficha_db = conn.execute(select(db.modelos.c.ficha).order_by(desc(db.modelos.c.cargado)).limit(1)).scalar()
            por_tipo = {k: int(v) for k, v in conn.execute(select(p.c.tipo, func.count()).group_by(p.c.tipo))}
            recientes = conn.execute(select(p).order_by(desc(p.c.id)).limit(500)).mappings().all()
        ms = [f["ms"] for f in recientes]
        return {
            "modelo": ficha_db or request.app.state.ficha,
            "predicciones": {
                "total": sum(por_tipo.values()),
                "por_tipo": por_tipo,
                "ms_p50": float(np.percentile(ms, 50)) if ms else None,
                "ms_p95": float(np.percentile(ms, 95)) if ms else None,
                "ultimas": [
                    {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in dict(f).items()}
                    for f in recientes[:25]
                ],
            },
        }

    app.include_router(colombia)

    return app
