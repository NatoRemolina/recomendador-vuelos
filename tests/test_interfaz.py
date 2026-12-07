"""La interfaz contra una API real con los datos de Colombia: ninguna pantalla muestra «nan» ni un error crudo."""

import re
import socket
import threading
import time

import pytest
import uvicorn
from sqlalchemy import create_engine
from streamlit.testing.v1 import AppTest

from vuelos import etl
from vuelos.api import crear_app
from vuelos.config import MODELOS, RAIZ

APP = str(RAIZ / "services" / "frontend" / "app.py")


@pytest.fixture(scope="module")
def api_colombia(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("api")
    motor = create_engine(f"sqlite:///{carpeta / 'ui.db'}", connect_args={"check_same_thread": False})
    etl.cargar_colombia(motor, carpeta=carpeta / "sin-crudas", dir_modelos=MODELOS)
    etl.cargar_demanda(motor)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(crear_app(motor, MODELOS, carpeta / "colombia"), host="127.0.0.1",
                                             port=puerto, log_level="warning"))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    for _ in range(100):
        if servidor.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{puerto}"
    servidor.should_exit = True
    hilo.join(timeout=10)


def _textos(at):
    partes = [m.value for m in at.metric] + [m.label for m in at.metric]
    partes += [e.value for e in at.markdown] + [e.value for e in at.caption]
    partes += [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.error]
    return " ".join(str(p) for p in partes)


def test_una_ruta_sin_datos_en_esa_fecha_no_muestra_nan(api_colombia, monkeypatch):
    monkeypatch.setenv("API_URL", api_colombia)
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.selectbox(key="co_fecha").set_value("2027-01-19").run()
    at.selectbox(key="co_origen").set_value("BOG").run()
    texto = _textos(at)
    assert not at.exception
    assert not re.search(r"\bnan\b|\bnull\b", texto.lower()), texto
    assert "404" not in texto
    assert any("No hay datos de Bogotá → Miami" in i.value for i in at.info)


def test_una_ruta_con_datos_muestra_sus_cifras(api_colombia, monkeypatch):
    monkeypatch.setenv("API_URL", api_colombia)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="co_fecha").set_value("2027-01-20").run()
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Más bajo en la consulta"].startswith("US$ ")
    assert not re.search(r"\bnan\b", " ".join(metricas.values()).lower())


def test_el_tablero_muestra_la_tabla_del_modelo_de_colombia(api_colombia, monkeypatch):
    import json

    monkeypatch.setenv("API_URL", api_colombia)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    ficha = json.loads((MODELOS / "colombia" / "ficha.json").read_text())
    tablas = [d.value for d in at.dataframe if "Reducción frente a la línea base" in d.value.columns]
    assert len(tablas) == 1
    tabla = tablas[0].set_index("Método")
    assert list(tabla.index) == ["Línea base", "Ridge", "Random Forest", "XGBoost"]
    servido = {"bosque": "Random Forest", "lineal": "Ridge", "xgboost": "XGBoost", "linea_base": "Línea base"}
    assert tabla.loc[servido[ficha["modelo_servido"]], "Servido"] == "Sí"
    mae = ficha["metodos"]["bosque"]["mae_ic95"]
    assert tabla.loc["Random Forest", "Error medio (US$)"] == f"{mae[0]:.0f} [{mae[1]:.0f}; {mae[2]:.0f}]"
    assert tabla.loc["Línea base", "Reducción frente a la línea base"] == "—"
    assert any(ficha["version"] in m.value for m in at.markdown)
