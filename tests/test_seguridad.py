"""La clave del buscador no se filtra a los registros y el sistema no queda abierto a la red."""

import logging

import httpx
import pytest
import yaml

from vuelos.colombia import recolectar
from vuelos.config import RAIZ

CLAVE = "clave-secreta-de-prueba"


def _con_respuesta(monkeypatch, estado, cuerpo):
    transporte = httpx.MockTransport(lambda peticion: httpx.Response(estado, json=cuerpo))

    def get(url, **opciones):
        with httpx.Client(transport=transporte) as cliente:
            return cliente.get(url, **opciones)

    monkeypatch.setattr(httpx, "get", get)


def test_la_clave_no_queda_en_los_registros(monkeypatch, caplog):
    _con_respuesta(monkeypatch, 200, {"best_flights": []})
    caplog.set_level(logging.DEBUG)
    recolectar.buscar("MDE", "MIA", "2027-01-20", CLAVE)
    assert CLAVE not in caplog.text


def test_un_error_del_buscador_no_lleva_la_clave(monkeypatch, caplog):
    _con_respuesta(monkeypatch, 401, {"error": "Invalid API key"})
    caplog.set_level(logging.DEBUG)
    with pytest.raises(RuntimeError) as error:
        recolectar.buscar("MDE", "MIA", "2027-01-20", CLAVE)
    assert CLAVE not in str(error.value) and "401" in str(error.value)
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert CLAVE not in caplog.text


def test_los_puertos_solo_escuchan_en_el_equipo():
    compose = yaml.safe_load((RAIZ / "docker-compose.yml").read_text())
    publicados = [(nombre, puerto) for nombre, servicio in compose["services"].items()
                  for puerto in servicio.get("ports", [])]
    assert {nombre for nombre, _ in publicados} == {"db", "api", "frontend"}
    for nombre, puerto in publicados:
        assert str(puerto).startswith("127.0.0.1:"), f"{nombre} publica {puerto} hacia toda la red"
