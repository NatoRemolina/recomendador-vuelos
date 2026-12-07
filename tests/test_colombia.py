"""Rutas Colombia → Estados Unidos con respuestas del buscador inventadas (sin red ni clave)."""

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from vuelos import db
from vuelos.api import crear_app
from vuelos.colombia import almacen, datos, entrenar, recolectar
from vuelos.colombia import rutas as rutas_colombia


def _tramo(numero, aerolinea, sale, llega, desde="MDE", hasta="MIA"):
    return {
        "departure_airport": {"id": desde, "time": sale},
        "arrival_airport": {"id": hasta, "time": llega},
        "airline": aerolinea,
        "flight_number": numero,
    }


def _respuesta():
    return {
        "best_flights": [
            {"flights": [_tramo("AV 36", "Avianca", "2027-01-20 06:10", "2027-01-20 10:05")],
             "layovers": [], "total_duration": 235, "price": 300},
        ],
        "other_flights": [
            {"flights": [_tramo("CM 1", "COPA", "2027-01-20 13:00", "2027-01-20 14:20", hasta="PTY"),
                         _tramo("CM 2", "COPA", "2027-01-20 16:00", "2027-01-20 20:30", desde="PTY")],
             "layovers": [{"id": "PTY", "duration": 100}], "total_duration": 450, "price": 410},
            {"flights": [_tramo("AV 36", "Avianca", "2027-01-20 06:10", "2027-01-20 10:05"),
                         _tramo("AA 9", "American", "2027-01-20 12:00", "2027-01-20 15:00", desde="MIA")],
             "layovers": [{"id": "MIA", "duration": 115}], "total_duration": 530, "price": 520},
            {"flights": [], "price": 999},
        ],
        "price_insights": {
            "lowest_price": 300, "price_level": "typical", "typical_price_range": [250, 600],
            "price_history": [[1796360400, 310], [1796446800, 300]],
        },
    }


def test_franjas_iguales_al_catalogo_principal():
    assert [datos.franja(h) for h in (0, 4, 8, 12, 16, 20)] == [
        "trasnoche", "madrugada", "mañana", "tarde", "atardecer", "noche"]


def test_opciones_e_historial_de_una_respuesta():
    filas = datos.opciones_de(_respuesta(), "MDE", "MIA", "2027-01-20", "2026-12-05")
    assert len(filas) == 3
    directo, copa, mixto = filas
    assert directo["escalas"] == 0 and directo["salida"] == "madrugada" and directo["duracion_h"] == pytest.approx(3.92)
    assert directo["dias_anticipacion"] == 46 and directo["precio"] == 300
    assert copa["conexiones"] == "PTY" and copa["aerolinea"] == "COPA"
    assert mixto["aerolinea"] == "Varias" and mixto["vuelo"] == "AV 36 · AA 9"
    historial = datos.historial_de(_respuesta(), "MDE", "MIA", "2027-01-20")
    assert [h["precio_minimo"] for h in historial] == [310, 300]
    assert historial[0]["dias_anticipacion"] > historial[1]["dias_anticipacion"]


def test_grupos_por_tramo_juntan_los_itinerarios_que_comparten_tramo():
    vuelos = pd.Series(["AV 36", "AV 36 · AA 9", "CM 1 · CM 2", "AA 9 · AA 10", "DL 5"])
    grupos = entrenar.grupos_por_tramo(vuelos)
    assert grupos[0] == grupos[1] == grupos[3]
    assert len({grupos[0], grupos[2], grupos[4]}) == 3


def test_guardar_es_idempotente(tmp_path):
    motor = create_engine(f"sqlite:///{tmp_path / 'c.db'}")
    ops = pd.DataFrame(datos.opciones_de(_respuesta(), "MDE", "MIA", "2027-01-20", "2026-12-05"))
    hist = pd.DataFrame(datos.historial_de(_respuesta(), "MDE", "MIA", "2027-01-20"))
    res = pd.DataFrame([{"origen": "MDE", "destino": "MIA", "fecha_vuelo": "2027-01-20", "consultado": "2026-12-05",
                         "precio_mas_bajo": 300, "nivel": "typical", "tipico_min": 250, "tipico_max": 600}])
    assert almacen.guardar(motor, almacen.con_esperado(ops, None), hist, res, "recolector") == 3
    assert almacen.guardar(motor, almacen.con_esperado(ops, None), hist, res, "recolector") == 0
    with motor.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.historial_colombia)).scalar_one() == 2


def test_sin_datos_las_rutas_salen_vacias(cliente_colombia):
    c, _, _ = cliente_colombia
    cuerpo = c.get("/colombia/rutas").json()
    assert len(cuerpo["rutas"]) == 16 and all(r["opciones"] == 0 for r in cuerpo["rutas"])
    assert cuerpo["en_vivo"] is False
    assert c.get("/colombia/opciones", params={"origen": "MDE", "destino": "MIA"}).status_code == 404
    assert c.get("/colombia/modelo").json()["disponible"] is False


def test_en_vivo_apagado_sin_clave_y_validacion(cliente_colombia):
    c, _, _ = cliente_colombia
    futura = (pd.Timestamp.today() + pd.Timedelta(days=40)).date().isoformat()

    def estado(destino, fecha):
        return c.post("/colombia/en-vivo", json={"origen": "MDE", "destino": destino, "fecha": fecha}).status_code

    assert estado("MIA", futura) == 503
    assert estado("MIA", "2020-01-01") == 422
    assert estado("LAX", futura) == 422


def test_en_vivo_guarda_para_recalibrar_y_respeta_el_tope(cliente_colombia, monkeypatch):
    c, motor, carpeta = cliente_colombia
    monkeypatch.setenv("SERPAPI_KEY", "clave-de-prueba")
    monkeypatch.setattr(recolectar, "buscar", lambda *a, **k: _respuesta())
    monkeypatch.setattr(rutas_colombia, "TOPE_DIA", 1)
    fecha = (pd.Timestamp.today() + pd.Timedelta(days=40)).date().isoformat()
    r = c.post("/colombia/en-vivo", json={"origen": "MDE", "destino": "MIA", "fecha": fecha})
    assert r.status_code == 200
    cuerpo = r.json()
    assert len(cuerpo["opciones"]) == 3 and cuerpo["nuevas_para_calibrar"] == 3
    assert cuerpo["busquedas_restantes_hoy"] == 0
    guardados = list(carpeta.glob("MDE_MIA_*.json"))
    assert len(guardados) == 1 and "clave-de-prueba" not in guardados[0].read_text()
    assert json.loads(guardados[0].read_text())["_recolector"]["origen"] == "MDE"
    with motor.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.vuelos_colombia)).scalar_one() == 3
    assert c.get("/colombia/opciones", params={"origen": "MDE", "destino": "MIA"}).json()["total"] == 3
    assert c.post("/colombia/en-vivo", json={"origen": "MDE", "destino": "MIA", "fecha": fecha}).status_code == 429


def test_tablas_derivadas_ida_y_vuelta(tmp_path):
    crudas, tablas = tmp_path / "crudas", tmp_path / "tablas"
    crudas.mkdir()
    respuesta = _respuesta() | {"_recolector": {"origen": "MDE", "destino": "MIA", "fecha": "2027-01-20",
                                                "consultado": "2026-12-05"}}
    (crudas / "MDE_MIA_2027-01-20_2026-12-05.json").write_text(json.dumps(respuesta))
    assert datos.exportar(crudas, tablas) == {"opciones": 3, "historial": 2, "resumen": 1}
    texto = (tablas / "opciones.csv").read_text()
    assert "booking" not in texto and "http" not in texto
    solo_tablas, historial, resumen = datos.cargar(tmp_path / "no-existe", tablas)
    assert len(solo_tablas) == 3 and len(historial) == 2 and len(resumen) == 1
    assert solo_tablas["id"].map(type).eq(str).all()
    assert set(solo_tablas["conexiones"]) == {"", "PTY", "MIA"}
    juntas, _, _ = datos.cargar(crudas, tablas)
    assert len(juntas) == 3


def test_tablas_versionadas_y_modelo_de_colombia():
    opciones, historial, resumen = datos.leer_tablas()
    assert len(opciones) >= 600 and opciones["id"].is_unique
    assert set(opciones["origen"]) == {"MDE", "BOG", "CLO", "CTG"}
    assert set(opciones["destino"]) == {"MIA", "FLL", "MCO", "JFK"}
    assert (opciones["precio"] > 0).all() and opciones["dias_anticipacion"].between(1, 330).all()
    assert len(historial) > 3000 and len(resumen) >= 64


def test_predict_de_colombia(tmp_path):
    from vuelos.config import MODELOS
    motor = create_engine(f"sqlite:///{tmp_path / 'p.db'}")
    vuelo = {"origen": "MDE", "destino": "MIA", "aerolinea": "Avianca", "salida": "mañana", "llegada": "tarde",
             "escalas": 0, "duracion_h": 3.6, "dias_anticipacion": 30}
    with TestClient(crear_app(motor, MODELOS, tmp_path / "colombia")) as c:
        r = c.post("/colombia/predict", json=vuelo)
        assert r.status_code == 200
        cuerpo = r.json()
        bajo, alto = cuerpo["intervalo_80"]
        assert cuerpo["moneda"] == "USD" and 100 < bajo < cuerpo["precio_esperado"] < alto < 3000
        assert cuerpo["aerolinea_conocida"] is True
        assert c.post("/colombia/predict", json={**vuelo, "destino": "LAX"}).status_code == 422
        assert c.post("/colombia/predict", json={**vuelo, "escalas": 5}).status_code == 422
    with TestClient(crear_app(motor, tmp_path, tmp_path / "colombia")) as c:
        assert c.post("/colombia/predict", json=vuelo).status_code == 503


def test_el_entrenamiento_usa_solo_las_tablas_versionadas_y_no_depende_del_orden(tmp_path, monkeypatch):
    crudas = tmp_path / "crudas"
    crudas.mkdir()
    extra = _respuesta() | {"_recolector": {"origen": "MDE", "destino": "MIA", "fecha": "2027-01-20",
                                            "consultado": "2026-12-01"}}
    (crudas / "MDE_MIA_2027-01-20_2026-12-01.json").write_text(json.dumps(extra))
    monkeypatch.setattr(datos, "CARPETA", crudas)
    monkeypatch.setattr(entrenar, "CANDIDATOS", {"linea_base": {}, "lineal": {"alpha": 3.0},
                                                 "bosque": {"n_estimators": 20, "min_samples_leaf": 2}})
    tablas = datos.leer_tablas()
    resultados = []
    for semilla in (None, 1):
        carpeta = tmp_path / f"modelo_{semilla}"
        monkeypatch.setattr(entrenar, "CARPETA", carpeta)
        if semilla is not None:
            barajadas = (tablas[0].sample(frac=1, random_state=semilla), *tablas[1:])
            monkeypatch.setattr(datos, "leer_tablas", lambda *a, b=barajadas, **k: b)
        ficha = entrenar.main()
        assert ficha["datos"]["opciones"] == len(tablas[0])
        resultados.append((ficha["metodos"], pd.read_parquet(carpeta / "precio_esperado.parquet")))
    def redondear(x):
        if isinstance(x, dict):
            return {k: redondear(v) for k, v in x.items()}
        if isinstance(x, list):
            return [redondear(v) for v in x]
        return round(x, 8) if isinstance(x, float) else x

    assert redondear(resultados[0][0]) == redondear(resultados[1][0])
    pd.testing.assert_frame_equal(resultados[0][1], resultados[1][1], check_exact=False, rtol=1e-9)


def test_recargar_sin_estimacion_no_borra_el_precio_esperado_ni_la_fuente(tmp_path):
    motor = create_engine(f"sqlite:///{tmp_path / 'r.db'}")
    ops = pd.DataFrame(datos.opciones_de(_respuesta(), "MDE", "MIA", "2027-01-20", "2026-12-05"))
    hist = pd.DataFrame(datos.historial_de(_respuesta(), "MDE", "MIA", "2027-01-20"))
    esperado = pd.DataFrame({"id": ops["id"], "precio_esperado": [400.0, 400.0, 400.0]})
    almacen.guardar(motor, almacen.con_esperado(ops, esperado), hist, pd.DataFrame(), "en_vivo")
    almacen.guardar(motor, almacen.con_esperado(ops, None), hist, pd.DataFrame(), "catalogo", actualizar=True)
    with motor.connect() as conn:
        filas = conn.execute(select(db.vuelos_colombia.c.fuente, db.vuelos_colombia.c.precio_esperado)).all()
    assert filas and all(f == ("en_vivo", 400.0) for f in filas)


def test_la_api_estima_al_arrancar_las_opciones_sin_precio_esperado(tmp_path):
    from vuelos.config import MODELOS
    motor = create_engine(f"sqlite:///{tmp_path / 'e.db'}")
    ops = pd.DataFrame(datos.opciones_de(_respuesta(), "MDE", "MIA", "2027-01-20", "2026-12-05"))
    res = pd.DataFrame([{"origen": "MDE", "destino": "MIA", "fecha_vuelo": "2027-01-20", "consultado": "2026-12-05",
                         "precio_mas_bajo": 300, "nivel": "typical", "tipico_min": 250, "tipico_max": 600}])
    almacen.guardar(motor, almacen.con_esperado(ops, None), pd.DataFrame(), res, "recolector")
    with TestClient(crear_app(motor, MODELOS, tmp_path / "colombia")) as c:
        cuerpo = c.get("/colombia/opciones", params={"origen": "MDE", "destino": "MIA",
                                                     "fecha_vuelo": "2027-01-20"}).json()
    assert cuerpo["total"] == 3
    assert all(o["precio_esperado"] and o["etiqueta"] != "sin estimación" for o in cuerpo["opciones"])
