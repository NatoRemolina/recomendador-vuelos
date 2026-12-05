import numpy as np
import pandas as pd
import pytest

from vuelos import evaluar, modelos


def test_metricas_conocidas():
    m = evaluar.metricas([100, 200], [110, 180])
    assert m["mae"] == pytest.approx(15)
    assert m["mape"] == pytest.approx(10)
    assert m["rmse"] == pytest.approx(np.sqrt((100 + 400) / 2))


def test_separar_no_comparte_vuelos(catalogo):
    dev, prueba = evaluar.separar(catalogo)
    assert not set(dev["vuelo"]) & set(prueba["vuelo"])
    assert len(dev) + len(prueba) == len(catalogo)


def test_validar_devuelve_una_prediccion_por_fila(catalogo):
    fuera, pliegues = evaluar.validar(modelos.construir("linea_base"), catalogo, pliegues=3)
    assert fuera.shape == (len(catalogo),)
    assert np.isfinite(fuera).all()
    assert len(pliegues) == 3


def test_validar_con_un_solo_vuelo_avisa(catalogo):
    uno = catalogo[catalogo["vuelo"] == catalogo["vuelo"].iloc[0]]
    with pytest.raises(ValueError, match="al menos dos vuelos"):
        evaluar.validar(modelos.construir("linea_base"), uno)


def test_intervalos_contienen_el_punto():
    real = np.array([100.0, 200, 300, 400, 500, 600])
    pred = real + np.array([10, -20, 30, -5, 15, -25])
    grupos = ["a", "a", "b", "b", "c", "c"]
    mae, bajo, alto = evaluar.intervalo_mae(real, pred, grupos, repeticiones=200)
    assert bajo <= mae <= alto
    assert evaluar.intervalo_reduccion(real, pred, pred, grupos, repeticiones=50)[0] == pytest.approx(0)


def test_sobreprecio_del_mismo_vuelo():
    filas = []
    for vuelo in ["A", "B", "C"]:
        filas += [{"vuelo": vuelo, "clase": "economica", "dias_anticipacion": 2, "precio": 200}]
        filas += [{"vuelo": vuelo, "clase": "economica", "dias_anticipacion": 30, "precio": 100}]
    r = evaluar.sobreprecio_ultimos_dias(pd.DataFrame(filas), repeticiones=50)
    assert r["economica"]["mediana"] == pytest.approx(2.0)
    assert r["economica"]["vuelos"] == 3
