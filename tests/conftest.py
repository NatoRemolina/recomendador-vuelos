import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from vuelos import datos, etl, modelos
from vuelos.api import crear_app


@pytest.fixture(scope="session")
def catalogo():
    """Muestra fija del catálogo real: rápida y con las 30 rutas."""
    return datos.leer().groupby(["origen", "destino"]).head(200).reset_index(drop=True)


@pytest.fixture(scope="session")
def dir_modelos(tmp_path_factory, catalogo):
    """Un modelo pequeño entrenado con la muestra, con su ficha y su precio esperado."""
    carpeta = tmp_path_factory.mktemp("modelos")
    modelo = modelos.construir("xgboost", n_estimators=40).fit(modelos.rasgos(catalogo), modelos.objetivo(catalogo))
    import joblib

    joblib.dump(modelo, carpeta / "modelo.joblib")
    esperado = np.exp(modelo.predict(modelos.rasgos(catalogo)))
    catalogo.assign(precio_esperado=esperado)[["id", "precio_esperado"]].to_parquet(carpeta / "precio_esperado.parquet")
    ficha = {
        "version": "prueba-1",
        "modelo_servido": "xgboost",
        "entrenado": "2026-12-04T00:00:00+00:00",
        "residuo_log": {"q10": -0.2, "q90": 0.2},
    }
    (carpeta / "ficha.json").write_text(json.dumps(ficha))
    return carpeta


@pytest.fixture
def motor(tmp_path, catalogo, dir_modelos):
    m = create_engine(f"sqlite:///{tmp_path / 'prueba.db'}")
    df = catalogo.merge(
        __import__("pandas").read_parquet(dir_modelos / "precio_esperado.parquet"), on="id", how="left"
    )
    df["descuento"] = 1 - df["precio"] / df["precio_esperado"]
    etl.cargar(m, df)
    etl.registrar_ficha(m, dir_modelos)
    return m


@pytest.fixture
def cliente(motor, dir_modelos):
    with TestClient(crear_app(motor, dir_modelos)) as c:
        yield c


@pytest.fixture
def vuelo_valido():
    return {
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


@pytest.fixture
def cliente_colombia(tmp_path, dir_modelos, monkeypatch):
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    motor = create_engine(f"sqlite:///{tmp_path / 'col.db'}")
    with TestClient(crear_app(motor, dir_modelos, tmp_path / "colombia")) as c:
        yield c, motor, tmp_path / "colombia"
