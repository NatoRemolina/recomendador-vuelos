"""El tope diario de búsquedas en vivo se cumple con peticiones simultáneas y cuenta también las fallidas."""

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests.test_colombia import _respuesta
from vuelos import db
from vuelos.api import crear_app
from vuelos.colombia import cupo, recolectar
from vuelos.colombia import rutas as rutas_colombia


@pytest.fixture
def cliente_vivo(tmp_path, dir_modelos, monkeypatch):
    monkeypatch.setenv("SERPAPI_KEY", "clave-de-prueba")
    motor = create_engine(f"sqlite:///{tmp_path / 'vivo.db'}", connect_args={"timeout": 30})
    with TestClient(crear_app(motor, dir_modelos, tmp_path / "colombia")) as c:
        yield c


def _pedido(dias=40):
    fecha = (pd.Timestamp.today() + pd.Timedelta(days=dias)).date().isoformat()
    return {"origen": "MDE", "destino": "MIA", "fecha": fecha}


def test_peticiones_simultaneas_no_pasan_del_tope(cliente_vivo, monkeypatch):
    llamadas = []
    candado = threading.Lock()

    def buscar_lento(*args, **kwargs):
        with candado:
            llamadas.append(1)
        time.sleep(0.3)
        return _respuesta()

    monkeypatch.setattr(recolectar, "buscar", buscar_lento)
    monkeypatch.setattr(rutas_colombia, "TOPE_DIA", 2)
    with ThreadPoolExecutor(max_workers=8) as hilos:
        estados = list(hilos.map(lambda _: cliente_vivo.post("/colombia/en-vivo", json=_pedido()).status_code,
                                 range(8)))
    assert len(llamadas) <= 2, f"se pagaron {len(llamadas)} búsquedas con un tope de 2"
    assert estados.count(200) == 2 and estados.count(429) == 6, estados


def test_las_busquedas_fallidas_cuentan_para_el_tope(cliente_vivo, monkeypatch):
    def falla(*args, **kwargs):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(recolectar, "buscar", falla)
    monkeypatch.setattr(rutas_colombia, "TOPE_DIA", 2)
    assert cliente_vivo.post("/colombia/en-vivo", json=_pedido()).status_code == 502
    monkeypatch.setattr(recolectar, "buscar", lambda *a, **k: {"best_flights": [], "other_flights": []})
    assert cliente_vivo.post("/colombia/en-vivo", json=_pedido()).status_code == 404
    monkeypatch.setattr(recolectar, "buscar", lambda *a, **k: _respuesta())
    assert cliente_vivo.post("/colombia/en-vivo", json=_pedido()).status_code == 429


def _reservas_simultaneas(motor, tope, intentos):
    db.crear_tablas(motor)
    dia = date(2027, 1, 20)
    barrera = threading.Barrier(intentos)

    def intento(_):
        barrera.wait()
        return cupo.reservar(motor, dia, tope)

    with ThreadPoolExecutor(max_workers=intentos) as hilos:
        resultados = list(hilos.map(intento, range(intentos)))
    concedidas = sorted(r for r in resultados if r is not None)
    assert concedidas == list(range(1, tope + 1))
    assert cupo.reservar(motor, date(2027, 1, 21), tope) == 1


def test_la_reserva_es_atomica_en_sqlite(tmp_path):
    _reservas_simultaneas(create_engine(f"sqlite:///{tmp_path / 'cupo.db'}", connect_args={"timeout": 30}), 5, 20)


@pytest.mark.skipif(not os.environ.get("PRUEBAS_PG_URL"), reason="sin PostgreSQL de pruebas (PRUEBAS_PG_URL)")
def test_la_reserva_es_atomica_en_postgresql():
    motor = create_engine(os.environ["PRUEBAS_PG_URL"], pool_size=20)
    with motor.begin() as conn:
        conn.execute(text("drop table if exists cupo_en_vivo"))
    _reservas_simultaneas(motor, 5, 20)
