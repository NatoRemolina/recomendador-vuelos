from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from vuelos import db
from vuelos.api import crear_app


def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json()["modelo"] is True and r.json()["vuelos"] > 0


def test_docs(cliente):
    assert cliente.get("/docs").status_code == 200
    assert "/predict" in cliente.get("/openapi.json").json()["paths"]


def test_predict_registra_la_prediccion(cliente, motor, vuelo_valido):
    r = cliente.post("/predict", json=vuelo_valido)
    assert r.status_code == 200
    cuerpo = r.json()
    bajo, alto = cuerpo["intervalo_80"]
    assert bajo < cuerpo["precio_esperado"] < alto
    assert cuerpo["version_modelo"] == "prueba-1"
    with motor.connect() as conn:
        fila = conn.execute(select(db.predicciones).where(db.predicciones.c.id == cuerpo["prediccion_id"])).one()
    assert fila.tipo == "precio" and fila.entrada["origen"] == "Delhi"


def test_predict_valida_la_entrada(cliente, vuelo_valido):
    assert cliente.post("/predict", json={**vuelo_valido, "destino": "Delhi"}).status_code == 422
    assert cliente.post("/predict", json={**vuelo_valido, "aerolinea": "Otra"}).status_code == 422
    assert cliente.post("/predict", json={**vuelo_valido, "dias_anticipacion": 0}).status_code == 422
    assert cliente.post("/predict", json={**vuelo_valido, "extra": 1}).status_code == 422


def test_curva(cliente, vuelo_valido):
    entrada = {k: v for k, v in vuelo_valido.items() if k != "dias_anticipacion"} | {"dias_actuales": 20}
    r = cliente.post("/predict/curva", json=entrada)
    assert r.status_code == 200
    cuerpo = r.json()
    assert len(cuerpo["puntos"]) == 49
    assert 1 <= cuerpo["mejor_dia"] <= 20
    assert cuerpo["ahorro_esperando"] >= 0


def test_recomendar_ordena_por_descuento(cliente):
    r = cliente.post("/recomendar", json={"origen": "Delhi", "destino": "Mumbai", "clase": "economica",
                                          "dias_anticipacion": 49, "top": 5})
    assert r.status_code == 200
    opciones = r.json()["opciones"]
    assert opciones
    descuentos = [o["descuento"] for o in opciones]
    assert descuentos == sorted(descuentos, reverse=True)
    assert r.json()["dias_usados"] >= 1


def test_recomendar_usa_el_dia_mas_cercano(cliente, catalogo):
    ruta = catalogo[(catalogo["origen"] == "Delhi") & (catalogo["destino"] == "Mumbai")
                    & (catalogo["clase"] == "economica")]
    faltante = next(d for d in range(1, 50) if d not in set(ruta["dias_anticipacion"]))
    r = cliente.post("/recomendar", json={"origen": "Delhi", "destino": "Mumbai", "clase": "economica",
                                          "dias_anticipacion": faltante})
    assert r.status_code == 200
    assert r.json()["aviso"] and r.json()["dias_usados"] != faltante


def test_datos_y_resumen(cliente):
    r = cliente.get("/datos", params={"origen": "Delhi", "limite": 3, "desplazamiento": 1})
    assert r.status_code == 200
    assert len(r.json()["filas"]) == 3 and all(f["origen"] == "Delhi" for f in r.json()["filas"])
    assert cliente.get("/datos", params={"limite": 0}).status_code == 422
    resumen = cliente.get("/datos/resumen").json()
    assert resumen["filas"] > 0 and resumen["por_anticipacion"]


def test_metricas_cuentan_el_uso(cliente, vuelo_valido):
    cliente.post("/predict", json=vuelo_valido)
    cuerpo = cliente.get("/metricas").json()
    assert cuerpo["modelo"]["version"] == "prueba-1"
    assert cuerpo["predicciones"]["por_tipo"]["precio"] >= 1


def test_sin_modelo_responde_503(motor, tmp_path, vuelo_valido):
    with TestClient(crear_app(motor, tmp_path)) as c:
        assert c.get("/health").json()["modelo"] is False
        assert c.post("/predict", json=vuelo_valido).status_code == 503


def test_base_vacia(tmp_path, dir_modelos):
    vacia = create_engine(f"sqlite:///{tmp_path / 'vacia.db'}")
    with TestClient(crear_app(vacia, dir_modelos)) as c:
        assert c.get("/health").json()["vuelos"] == 0
        r = c.post("/recomendar", json={"origen": "Delhi", "destino": "Mumbai"})
        assert r.status_code == 404
        assert c.get("/datos/resumen").json()["filas"] == 0
        assert c.get("/metricas").json()["predicciones"]["total"] == 0
    with vacia.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.predicciones)).scalar_one() == 0


def test_resumen_de_recomendaciones(cliente):
    cliente.post("/recomendar", json={"origen": "Delhi", "destino": "Mumbai", "clase": "economica"})
    r = cliente.get("/recomendaciones/resumen", params={"clase": "economica", "top": 5})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["opciones"] > 0 and len(cuerpo["por_ruta"]) > 1
    assert all(0 <= f["pct_ofertas"] <= 1 for f in cuerpo["por_ruta"])
    assert sum(f["ofertas"] for f in cuerpo["por_ruta"]) == cuerpo["ofertas"]
    descuentos = [o["descuento"] for o in cuerpo["mejores_ofertas"]]
    assert len(descuentos) == 5 and descuentos == sorted(descuentos, reverse=True)
    assert cuerpo["ultimas"][0]["ruta"] == "Delhi → Mumbai"
    assert cliente.get("/recomendaciones/resumen", params={"clase": "primera"}).status_code == 422


def test_resumen_de_recomendaciones_con_base_vacia(tmp_path, dir_modelos):
    vacia = create_engine(f"sqlite:///{tmp_path / 'vacia2.db'}")
    with TestClient(crear_app(vacia, dir_modelos)) as c:
        cuerpo = c.get("/recomendaciones/resumen").json()
    assert cuerpo["opciones"] == 0 and cuerpo["por_ruta"] == [] and cuerpo["mejores_ofertas"] == []
