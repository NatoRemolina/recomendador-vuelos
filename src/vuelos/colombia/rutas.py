"""Endpoints de las rutas Colombia → Estados Unidos: catálogo, historial, modelo y búsqueda en vivo."""

import json
import logging
import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import httpx
import joblib
import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Integer, func, insert, select

from vuelos import db, recomendar
from vuelos.colombia import DESTINOS, ORIGENES, almacen, cupo, datos, demanda, recolectar
from vuelos.modelos import RASGOS

registro = logging.getLogger("vuelos.colombia")
Origen = Literal[tuple(ORIGENES)]
Destino = Literal[tuple(DESTINOS)]
TOPE_DIA = int(os.environ.get("COLOMBIA_TOPE_DIA", "5"))


class BusquedaEnVivo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origen: Origen
    destino: Destino
    fecha: date = Field(description="Fecha de salida, de 1 a 330 días desde hoy")

    @model_validator(mode="after")
    def _fecha_valida(self):
        hoy = datetime.now(UTC).date()
        if not hoy + timedelta(days=1) <= self.fecha <= hoy + timedelta(days=330):
            raise ValueError("La fecha de salida debe estar entre mañana y 330 días desde hoy")
        return self


class VueloColombia(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origen: Origen
    destino: Destino
    aerolinea: str = Field(min_length=1, max_length=40)
    salida: Literal[tuple(datos.FRANJAS)]
    llegada: Literal[tuple(datos.FRANJAS)]
    escalas: int = Field(ge=0, le=2)
    duracion_h: float = Field(gt=0, le=60)
    dias_anticipacion: int = Field(ge=1, le=330)


def cargar_modelo(dir_modelos: Path):
    carpeta = dir_modelos / "colombia"
    if not (carpeta / "modelo.joblib").exists() or not (carpeta / "ficha.json").exists():
        return None, None
    return joblib.load(carpeta / "modelo.joblib"), json.loads((carpeta / "ficha.json").read_text())


def construir(dir_modelos: Path, carpeta: Path) -> APIRouter:
    r = APIRouter(prefix="/colombia", tags=["Colombia → Estados Unidos"])
    modelo, ficha = cargar_modelo(dir_modelos)

    @r.get("/modelo")
    def ficha_modelo():
        """Ficha del modelo de Colombia: datos usados, error en validación cruzada y si supera a la línea base."""
        return {"disponible": ficha is not None, "ficha": ficha}

    @r.post("/predict")
    def predecir(vuelo: VueloColombia, request: Request):
        """Precio esperado en dólares de un vuelo Colombia → Estados Unidos, con su rango probable del 80 %."""
        inicio = time.perf_counter()
        if modelo is None:
            raise HTTPException(503, "Todavía no hay modelo de estas rutas: corre `make colombia-entrenar`")
        fila = pd.DataFrame([{**vuelo.model_dump(), "clase": "economica"}])
        precio = float(np.exp(modelo.predict(fila[RASGOS]))[0])
        q = ficha["residuo_log"]
        resultado = {"precio_esperado": round(precio),
                     "intervalo_80": [round(precio * np.exp(q["q10"])), round(precio * np.exp(q["q90"]))]}
        p = db.predicciones
        with request.app.state.motor.begin() as conn:
            pid = conn.execute(insert(p).values(
                creado=datetime.now(UTC), tipo="precio_colombia", version_modelo=ficha["version"],
                entrada=vuelo.model_dump(), resultado=resultado,
                ms=int((time.perf_counter() - inicio) * 1000)).returning(p.c.id)).scalar_one()
        return {**resultado, "moneda": "USD", "version_modelo": ficha["version"], "modelo": ficha["modelo_servido"],
                "aerolinea_conocida": vuelo.aerolinea in ficha.get("aerolineas", []), "prediccion_id": int(pid)}

    def fechas_de_vuelo(conn) -> list[str]:
        s = db.resumen_colombia
        return sorted(f for (f,) in conn.execute(select(s.c.fecha_vuelo).distinct()))

    def fecha_elegida(conn, fecha_vuelo: str | None) -> str | None:
        """La fecha pedida si existe; si no, entre las que tienen más rutas, la más cercana a 45 días desde hoy."""
        s = db.resumen_colombia
        rutas_por_fecha = dict(conn.execute(
            select(s.c.fecha_vuelo, func.count(func.distinct(s.c.origen + s.c.destino))).group_by(s.c.fecha_vuelo)
        ).all())
        if not rutas_por_fecha:
            return None
        if fecha_vuelo in rutas_por_fecha:
            return fecha_vuelo
        completas = [f for f, n in rutas_por_fecha.items() if n == max(rutas_por_fecha.values())]
        objetivo = datetime.now(UTC).date() + timedelta(days=45)
        return min(sorted(completas), key=lambda f: abs((date.fromisoformat(f) - objetivo).days))

    @r.get("/rutas")
    def rutas(request: Request, fecha_vuelo: str | None = None):
        """Las 16 rutas para una fecha de vuelo: precio más bajo, rango típico y nivel de la última consulta."""
        t, s = db.vuelos_colombia, db.resumen_colombia
        with request.app.state.motor.connect() as conn:
            fechas = fechas_de_vuelo(conn)
            fecha = fecha_elegida(conn, fecha_vuelo)
            conteo = {
                (o, d): (int(n), int(ofertas or 0))
                for o, d, n, ofertas in conn.execute(
                    select(t.c.origen, t.c.destino, func.count(),
                           func.sum((t.c.descuento >= recomendar.UMBRAL).cast(Integer)))
                    .where(t.c.fecha_vuelo == fecha)
                    .group_by(t.c.origen, t.c.destino)
                )
            }
            resumenes = conn.execute(
                select(s).where(s.c.fecha_vuelo == fecha).order_by(s.c.consultado)
            ).mappings().all()
        ultimo = {(f["origen"], f["destino"]): dict(f) for f in resumenes}
        salida = []
        for o in ORIGENES:
            for d in DESTINOS:
                f = ultimo.get((o, d), {})
                n, ofertas = conteo.get((o, d), (0, 0))
                salida.append({
                    "origen": o, "origen_nombre": ORIGENES[o], "destino": d, "destino_nombre": DESTINOS[d],
                    "opciones": n, "ofertas": ofertas, "precio_mas_bajo": f.get("precio_mas_bajo"),
                    "tipico_min": f.get("tipico_min"), "tipico_max": f.get("tipico_max"),
                    "nivel": f.get("nivel"), "consultado": f.get("consultado"),
                })
        return {"fecha_vuelo": fecha, "fechas": fechas, "rutas": salida,
                "en_vivo": bool(os.environ.get("SERPAPI_KEY")), "tope_dia": TOPE_DIA}

    @r.get("/opciones")
    def opciones(request: Request, origen: Origen, destino: Destino, fecha_vuelo: str | None = None, top: int = 20):
        """Opciones de la ruta para una fecha de vuelo, ordenadas por descuento frente a lo esperado."""
        t = db.vuelos_colombia
        with request.app.state.motor.connect() as conn:
            fecha = fecha_elegida(conn, fecha_vuelo)
            ruta = (t.c.origen == origen) & (t.c.destino == destino) & (t.c.fecha_vuelo == fecha)
            consultado = conn.execute(select(func.max(t.c.consultado)).where(ruta)).scalar()
            if consultado is None:
                raise HTTPException(404, f"Todavía no hay datos de {ORIGENES[origen]} a {DESTINOS[destino]}")
            filas = conn.execute(select(t).where(ruta & (t.c.consultado == consultado))).mappings().all()
        df = pd.DataFrame(filas)
        lista = recomendar.ordenar(df, top=max(1, min(top, 50)))
        conexiones = dict(zip(df["id"], df["conexiones"], strict=True))
        for o in lista:
            o["conexiones"] = conexiones.get(o["id"], "")
        return {"consultado": consultado, "fecha_vuelo": fecha, "total": len(df), "opciones": lista}

    @r.get("/historial")
    def historial(request: Request, origen: Origen, destino: Destino, fecha_vuelo: str | None = None):
        """Precio más bajo de la ruta para una fecha de vuelo en cada día anterior, según el buscador."""
        h = db.historial_colombia
        with request.app.state.motor.connect() as conn:
            fecha = fecha_elegida(conn, fecha_vuelo)
            filas = conn.execute(
                select(h).where(h.c.origen == origen, h.c.destino == destino, h.c.fecha_vuelo == fecha)
                .order_by(h.c.dia)
            ).mappings().all()
        return {"fecha_vuelo": fecha, "puntos": [dict(f) for f in filas]}

    @r.get("/demanda")
    def demanda_ruta(request: Request, origen: Origen, destino: Destino, fecha_vuelo: date | None = None):
        """Temporada del mes de vuelo y aerolíneas de la ruta, con los pasajeros de la Aeronáutica Civil."""
        t = db.demanda_colombia
        with request.app.state.motor.connect() as conn:
            if fecha_vuelo is None:
                elegida = fecha_elegida(conn, None)
                fecha_vuelo = date.fromisoformat(elegida) if elegida else None
            ultimo = conn.execute(select(t.c.anio, t.c.mes).order_by(t.c.anio.desc(), t.c.mes.desc()).limit(1)).first()
            filas = conn.execute(
                select(t.c.anio, t.c.mes, t.c.aerolinea, t.c.pasajeros).where(t.c.origen == origen,
                                                                             t.c.destino == destino)
            ).mappings().all()
        if not filas:
            return {"disponible": False}
        cuerpo = demanda.resumen(pd.DataFrame(filas), (int(ultimo.anio), int(ultimo.mes)),
                                 fecha_vuelo.month if fecha_vuelo else None)
        return {"disponible": True, "origen": origen, "destino": destino,
                "fecha_vuelo": fecha_vuelo.isoformat() if fecha_vuelo else None, **cuerpo, "fuente": demanda.FUENTE}

    @r.post("/en-vivo")
    def en_vivo(busqueda: BusquedaEnVivo, request: Request):
        """Consulta el buscador ahora, guarda el resultado para recalibrar y lo puntúa con el modelo."""
        inicio = time.perf_counter()
        clave = os.environ.get("SERPAPI_KEY")
        if not clave:
            raise HTTPException(503, "La búsqueda en vivo está apagada: falta la clave del buscador (SERPAPI_KEY)")
        p = db.predicciones
        dia = datetime.now(UTC).date()
        hoy = dia.isoformat()
        # Se reserva antes de buscar: cuenta aunque la búsqueda falle, porque igual se paga.
        usadas = cupo.reservar(request.app.state.motor, dia, TOPE_DIA)
        if usadas is None:
            raise HTTPException(429, f"Se alcanzó el tope de {TOPE_DIA} búsquedas en vivo de hoy")
        fecha = busqueda.fecha.isoformat()
        try:
            respuesta = recolectar.buscar(busqueda.origen, busqueda.destino, fecha, clave)
            ops = pd.DataFrame(datos.opciones_de(respuesta, busqueda.origen, busqueda.destino, fecha, hoy))
            historial_df = pd.DataFrame(datos.historial_de(respuesta, busqueda.origen, busqueda.destino, fecha))
            insights = respuesta.get("price_insights") or {}
            rango = (list(insights.get("typical_price_range") or []) + [None, None])[:2]
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as error:
            # Respuesta caída o con una forma que no se entiende: el cupo ya se descontó, porque se pagó.
            raise HTTPException(502, f"El buscador no respondió bien ({type(error).__name__})") from None
        respuesta["_recolector"] = {"origen": busqueda.origen, "destino": busqueda.destino, "fecha": fecha,
                                    "consultado": hoy}
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            # Con la hora en el nombre, una segunda búsqueda del mismo día no pisa la primera.
            nombre = f"{busqueda.origen}_{busqueda.destino}_{fecha}_{hoy}_{datetime.now(UTC):%H%M%S%f}.json"
            recolectar.escribir(carpeta / nombre, respuesta)
        except OSError:
            registro.warning("No se pudo guardar la respuesta en %s", carpeta)
        if ops.empty:
            raise HTTPException(404, "El buscador no devolvió opciones para esa ruta y fecha")
        esperado = None
        if modelo is not None:
            esperado = pd.DataFrame({"id": ops["id"], "precio_esperado": np.exp(modelo.predict(ops[RASGOS])).round(1)})
        ops = almacen.con_esperado(ops, esperado)
        resumen_df = pd.DataFrame([{"origen": busqueda.origen, "destino": busqueda.destino, "fecha_vuelo": fecha,
                                    "consultado": hoy, "precio_mas_bajo": insights.get("lowest_price"),
                                    "nivel": insights.get("price_level"), "tipico_min": rango[0],
                                    "tipico_max": rango[1]}])
        nuevas = almacen.guardar(request.app.state.motor, ops, historial_df, resumen_df, "en_vivo")
        lista = recomendar.ordenar(ops, top=20)
        resultado = {"opciones": len(ops), "nuevas": nuevas, "primera": lista[0]["vuelo"] if lista else None,
                     "precio_mas_bajo": insights.get("lowest_price")}
        with request.app.state.motor.begin() as conn:
            pid = conn.execute(insert(p).values(
                creado=datetime.now(UTC), tipo="en_vivo", version_modelo=ficha["version"] if ficha else "sin-modelo",
                entrada=busqueda.model_dump(mode="json"), resultado=resultado,
                ms=int((time.perf_counter() - inicio) * 1000)).returning(p.c.id)).scalar_one()
        return {"consultado": hoy, "fecha_vuelo": fecha, "opciones": lista, "nuevas_para_calibrar": nuevas,
                "precio_mas_bajo": insights.get("lowest_price"), "nivel": insights.get("price_level"),
                "tipico": rango, "historial": historial_df.to_dict("records"), "prediccion_id": int(pid),
                "busquedas_restantes_hoy": TOPE_DIA - usadas}

    r.modelo = modelo  # la API lo usa al arrancar para estimar las opciones que no traen precio esperado
    return r
