"""Demanda por ruta (pasajeros de la Aeronáutica Civil): temporada del mes de vuelo y aerolíneas que compiten."""

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from vuelos import db, etl
from vuelos.api import crear_app
from vuelos.colombia import demanda


def _ruta(anios=(2024, 2025), origen="MDE", destino="MIA") -> pd.DataFrame:
    """Dos aerolíneas; enero mueve el doble y septiembre la mitad que un mes normal."""
    peso = {1: 2.0, 9: 0.5}
    filas = []
    for anio in anios:
        for mes in range(1, 13):
            for aerolinea, base in (("Avianca", 600), ("American Airlines", 400)):
                filas.append({"origen": origen, "destino": destino, "anio": anio, "mes": mes,
                              "aerolinea": aerolinea, "pasajeros": int(base * peso.get(mes, 1.0))})
    return pd.DataFrame(filas)


def test_temporada_segun_el_indice():
    assert [demanda.temporada(i) for i in (1.05, 1.049, 0.951, 0.95, None)] == ["alta", "media", "media", "baja", None]


def test_resumen_da_temporada_y_aerolineas():
    r = demanda.resumen(_ruta(), ultimo=(2025, 12), mes_vuelo=1)
    assert r["anios_base"] == [2024, 2025] and r["hasta"] == "2025-12"
    assert r["temporada"] == "alta" and r["indice"] == pytest.approx(1.92, abs=0.01)
    meses = {m["mes"]: m for m in r["meses"]}
    assert len(meses) == 12 and meses[9]["temporada"] == "baja" and meses[5]["temporada"] == "media"
    assert meses[1]["pasajeros"] == 2000
    assert [a["aerolinea"] for a in r["aerolineas"]] == ["Avianca", "American Airlines"]
    assert r["aerolineas"][0]["participacion"] == pytest.approx(0.6) and r["competidoras"] == 2
    assert r["periodo_aerolineas"] == ["2025-01", "2025-12"] and r["pasajeros_ultimo_anio"] == 12500


def test_resumen_solo_usa_anios_completos_y_ultimos_doce_meses():
    df = _ruta(anios=(2024, 2025, 2026))
    df = df[~((df["anio"] == 2026) & (df["mes"] > 9))]
    df = df[~((df["aerolinea"] == "American Airlines") & (df["anio"] * 12 + df["mes"] > 2025 * 12 + 9))]
    r = demanda.resumen(df, ultimo=(2026, 9), mes_vuelo=None)
    assert r["anios_base"] == [2024, 2025] and r["mes_vuelo"] is None and r["temporada"] is None
    assert [a["aerolinea"] for a in r["aerolineas"]] == ["Avianca"]
    assert r["periodo_aerolineas"] == ["2025-10", "2026-09"]


def test_resumen_sin_un_anio_completo_no_inventa_temporada():
    df = _ruta(anios=(2026,))
    df = df[df["mes"].between(4, 9)]
    r = demanda.resumen(df, ultimo=(2026, 9), mes_vuelo=1)
    assert r["anios_base"] == [] and r["temporada"] is None and r["meses"] == []
    assert len(r["aerolineas"]) == 2


def test_descargar_normaliza_la_respuesta(monkeypatch):
    pedido = {}

    class Respuesta:
        def raise_for_status(self):
            return None

        def json(self):
            return [
                {"origen": "MDE", "destino": "MIA", "a_o": "2026", "n_mero_de_mes": "9", "sigla_empresa": "AVA",
                 "nombre": "AVIANCA", "total": "6297"},
                {"origen": "MDE", "destino": "MIA", "a_o": "2026", "n_mero_de_mes": "9", "sigla_empresa": "TAI",
                 "nombre": "TACA INTERNATIONAL", "total": "3"},
                {"origen": "MDE", "destino": "MIA", "a_o": "2026", "n_mero_de_mes": "9", "sigla_empresa": "XYZ",
                 "nombre": "NUEVA AEROLINEA", "total": "10"},
                {"origen": "MDE", "destino": "MIA", "a_o": "2026", "n_mero_de_mes": "9", "sigla_empresa": "AAL",
                 "nombre": "AMERICAN AIRLINES", "total": "9461.0"},
            ]

    def falso_get(url, params, timeout):
        pedido.update(url=url, params=params)
        return Respuesta()

    monkeypatch.setattr(httpx, "get", falso_get)
    df = demanda.descargar(desde=2025)
    assert list(df.columns) == demanda.COLUMNAS
    assert df.to_dict("records") == [
        {"origen": "MDE", "destino": "MIA", "anio": 2026, "mes": 9, "aerolinea": "American", "pasajeros": 9461},
        {"origen": "MDE", "destino": "MIA", "anio": 2026, "mes": 9, "aerolinea": "Avianca", "pasajeros": 6300},
        {"origen": "MDE", "destino": "MIA", "anio": 2026, "mes": 9, "aerolinea": "Nueva Aerolinea", "pasajeros": 10},
    ]
    assert pedido["url"] == demanda.URL
    assert "tipo_vuelo='R'" in pedido["params"]["$where"] and "a_o>=2025" in pedido["params"]["$where"]


def test_tabla_ida_y_vuelta(tmp_path):
    assert demanda.leer(tmp_path).empty and list(demanda.leer(tmp_path).columns) == demanda.COLUMNAS
    assert demanda.exportar(_ruta(), tmp_path) == 48
    pd.testing.assert_frame_equal(
        demanda.leer(tmp_path),
        _ruta().sort_values(["origen", "destino", "anio", "mes", "aerolinea"]).reset_index(drop=True))


def test_tabla_versionada_cubre_las_16_rutas():
    df = demanda.leer()
    assert df.groupby(["origen", "destino"]).ngroups == 16
    assert df["mes"].between(1, 12).all() and (df["pasajeros"] > 0).all()
    assert not df.duplicated(["origen", "destino", "anio", "mes", "aerolinea"]).any()
    assert df["anio"].nunique() >= 3


def test_carga_idempotente_y_endpoint(tmp_path, dir_modelos):
    motor = create_engine(f"sqlite:///{tmp_path / 'd.db'}")
    tablas = tmp_path / "tablas"
    assert etl.cargar_demanda(motor, tablas) == "sin datos"
    with TestClient(crear_app(motor, dir_modelos, tmp_path / "colombia")) as c:
        assert c.get("/colombia/demanda", params={"origen": "MDE", "destino": "MIA"}).json() == {"disponible": False}
    demanda.exportar(_ruta(), tablas)
    assert etl.cargar_demanda(motor, tablas) == "48 filas"
    assert etl.cargar_demanda(motor, tablas) == "48 filas"
    with motor.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.demanda_colombia)).scalar_one() == 48
    with TestClient(crear_app(motor, dir_modelos, tmp_path / "colombia")) as c:
        cuerpo = c.get("/colombia/demanda", params={"origen": "MDE", "destino": "MIA",
                                                    "fecha_vuelo": "2027-09-15"}).json()
        assert cuerpo["disponible"] is True and cuerpo["mes_vuelo"] == 9 and cuerpo["temporada"] == "baja"
        assert len(cuerpo["aerolineas"]) == 2 and cuerpo["fuente"]["licencia"] == "CC BY-SA 4.0"
        sin_fecha = c.get("/colombia/demanda", params={"origen": "MDE", "destino": "MIA"}).json()
        assert sin_fecha["disponible"] is True and sin_fecha["mes_vuelo"] is None and len(sin_fecha["meses"]) == 12
        assert c.get("/colombia/demanda", params={"origen": "BOG", "destino": "JFK"}).json() == {"disponible": False}
        assert c.get("/colombia/demanda", params={"origen": "MDE", "destino": "LAX"}).status_code == 422
        assert c.get("/colombia/demanda", params={"origen": "MDE", "destino": "MIA",
                                                  "fecha_vuelo": "ayer"}).status_code == 422
