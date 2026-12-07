"""Entradas raras, respuestas raras del buscador y escrituras simultáneas: nunca un 500."""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select, text
from test_colombia import _respuesta, _tramo

from vuelos import db
from vuelos.colombia import almacen, datos, recolectar
from vuelos.colombia import rutas as rutas_colombia

VUELO_CO = {"origen": "MDE", "destino": "MIA", "aerolinea": "Avianca", "salida": "mañana", "llegada": "tarde",
            "escalas": 0, "duracion_h": 3.6, "dias_anticipacion": 30}


@pytest.mark.parametrize("valor", ["1e999", "-1e999", "NaN", "Infinity"])
def test_un_numero_no_finito_da_422(cliente, vuelo_valido, valor):
    for ruta, cuerpo in (("/predict", vuelo_valido), ("/predict/curva", vuelo_valido), ("/colombia/predict", VUELO_CO)):
        crudo = json.dumps({**cuerpo, "duracion_h": 0.123456789}).replace("0.123456789", valor)
        r = cliente.post(ruta, content=crudo, headers={"content-type": "application/json"})
        assert r.status_code == 422, (ruta, valor, r.status_code)
        assert r.json()["detail"]


def test_un_desplazamiento_enorme_da_422(cliente):
    assert cliente.get("/datos", params={"desplazamiento": 10**20}).status_code == 422
    assert cliente.get("/datos", params={"desplazamiento": 1_000_000}).status_code == 200


def _lote(consultado="2026-12-05"):
    respuesta = _respuesta()
    ops = pd.DataFrame(datos.opciones_de(respuesta, "MDE", "MIA", "2027-01-20", consultado))
    hist = pd.DataFrame(datos.historial_de(respuesta, "MDE", "MIA", "2027-01-20"))
    res = pd.DataFrame([{"origen": "MDE", "destino": "MIA", "fecha_vuelo": "2027-01-20", "consultado": consultado,
                         "precio_mas_bajo": 300, "nivel": "typical", "tipico_min": 250, "tipico_max": 600}])
    return almacen.con_esperado(ops, None), hist, res


def _guardar_a_la_vez(motor, hilos, rondas=5):
    db.crear_tablas(motor)
    for ronda in range(rondas):
        ops, hist, res = _lote(f"2026-12-{ronda + 1:02d}")
        barrera = threading.Barrier(hilos)

        def guardar(_, barrera=barrera, ops=ops, hist=hist, res=res):
            barrera.wait()
            return almacen.guardar(motor, ops, hist, res, "en_vivo")

        with ThreadPoolExecutor(max_workers=hilos) as grupo:
            nuevas = list(grupo.map(guardar, range(hilos)))
        assert sum(nuevas) == len(ops)
    with motor.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.vuelos_colombia)).scalar_one() == 3 * rondas
        assert conn.execute(select(func.count()).select_from(db.resumen_colombia)).scalar_one() == rondas


def test_guardar_aguanta_varias_busquedas_iguales_a_la_vez(tmp_path):
    _guardar_a_la_vez(create_engine(f"sqlite:///{tmp_path / 'g.db'}", connect_args={"timeout": 30}), 4)


@pytest.mark.skipif(not os.environ.get("PRUEBAS_PG_URL"), reason="sin PostgreSQL de pruebas (PRUEBAS_PG_URL)")
def test_guardar_aguanta_varias_busquedas_iguales_a_la_vez_en_postgresql():
    motor = create_engine(os.environ["PRUEBAS_PG_URL"], pool_size=10)
    with motor.begin() as conn:
        for tabla in ("vuelos_colombia", "historial_colombia", "resumen_colombia"):
            conn.execute(text(f"drop table if exists {tabla}"))
    _guardar_a_la_vez(motor, 4)


def test_una_opcion_repetida_en_la_respuesta_se_cuenta_una_vez():
    respuesta = _respuesta()
    respuesta["best_flights"].append(respuesta["best_flights"][0])
    filas = datos.opciones_de(respuesta, "MDE", "MIA", "2027-01-20", "2026-12-05")
    assert len(filas) == 3 and len({f["id"] for f in filas}) == 3


def test_un_archivo_roto_no_detiene_la_lectura(tmp_path):
    bueno = _respuesta() | {"_recolector": {"origen": "MDE", "destino": "MIA", "fecha": "2027-01-20",
                                            "consultado": "2026-12-05"}}
    (tmp_path / "MDE_MIA_2027-01-20_2026-12-05.json").write_text(json.dumps(bueno))
    (tmp_path / "BOG_JFK_2027-01-20_2026-12-05.json").write_text(json.dumps(bueno)[:500])
    (tmp_path / "CLO_MCO_2027-01-20_2026-12-05.json").write_text(json.dumps({"_recolector": {"origen": "CLO"}}))
    opciones, historial, resumen = datos.leer(tmp_path)
    assert len(opciones) == 3 and len(resumen) == 1


@pytest.fixture
def vivo(cliente_colombia, monkeypatch):
    c, motor, carpeta = cliente_colombia
    monkeypatch.setenv("SERPAPI_KEY", "clave-de-prueba")
    monkeypatch.setattr(rutas_colombia, "TOPE_DIA", 10)
    fecha = (pd.Timestamp.today() + pd.Timedelta(days=40)).date().isoformat()
    return c, carpeta, {"origen": "MDE", "destino": "MIA", "fecha": fecha}


def _respuesta_sin_hora():
    r = _respuesta()
    del r["best_flights"][0]["flights"][0]["departure_airport"]["time"]
    return r


@pytest.mark.parametrize("falla", [
    lambda *a, **k: (_ for _ in ()).throw(json.JSONDecodeError("no es JSON", "<html>", 0)),
    lambda *a, **k: _respuesta_sin_hora(),
    lambda *a, **k: {"best_flights": "no es una lista"},
])
def test_una_respuesta_rara_del_buscador_da_502(vivo, monkeypatch, falla):
    c, _, pedido = vivo
    monkeypatch.setattr(recolectar, "buscar", falla)
    r = c.post("/colombia/en-vivo", json=pedido)
    assert r.status_code == 502, r.text


def test_dos_busquedas_el_mismo_dia_guardan_dos_archivos(vivo, monkeypatch):
    c, carpeta, pedido = vivo
    monkeypatch.setattr(recolectar, "buscar", lambda *a, **k: _respuesta())
    assert c.post("/colombia/en-vivo", json=pedido).status_code == 200
    otra = _respuesta()
    otra["best_flights"].append({"flights": [_tramo("AV 40", "Avianca", "2027-01-20 18:00", "2027-01-20 21:50")],
                                 "layovers": [], "total_duration": 230, "price": 350})
    monkeypatch.setattr(recolectar, "buscar", lambda *a, **k: otra)
    assert c.post("/colombia/en-vivo", json=pedido).status_code == 200
    assert len(list(carpeta.glob("MDE_MIA_*.json"))) == 2
    assert not list(carpeta.glob("*.tmp"))
