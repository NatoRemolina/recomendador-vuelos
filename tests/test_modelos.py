import numpy as np
import pytest

from vuelos import modelos


def test_linea_base_usa_la_mediana_del_grupo_y_la_de_la_clase(catalogo):
    base = modelos.LineaBase().fit(modelos.rasgos(catalogo), modelos.objetivo(catalogo))
    fila = catalogo.iloc[[0]]
    grupo = catalogo[
        (catalogo["origen"] == fila["origen"].iloc[0])
        & (catalogo["destino"] == fila["destino"].iloc[0])
        & (catalogo["clase"] == fila["clase"].iloc[0])
        & (catalogo["escalas"] == fila["escalas"].iloc[0])
    ]
    assert base.predict(modelos.rasgos(fila))[0] == pytest.approx(np.median(modelos.objetivo(grupo)))
    rara = fila.assign(escalas=9)
    clase = catalogo[catalogo["clase"] == fila["clase"].iloc[0]]
    assert base.predict(modelos.rasgos(rara))[0] == pytest.approx(np.median(modelos.objetivo(clase)))


@pytest.mark.parametrize("nombre", ["linea_base", "lineal", "bosque", "xgboost"])
def test_cada_modelo_entrena_y_predice(catalogo, nombre):
    hiper = {"n_estimators": 20} if nombre in ("bosque", "xgboost") else {}
    m = modelos.construir(nombre, **hiper).fit(modelos.rasgos(catalogo), modelos.objetivo(catalogo))
    pred = m.predict(modelos.rasgos(catalogo.head(50)))
    assert pred.shape == (50,)
    assert np.isfinite(pred).all()


def test_categoria_nueva_no_rompe_los_arboles(catalogo):
    m = modelos.construir("xgboost", n_estimators=10).fit(modelos.rasgos(catalogo), modelos.objetivo(catalogo))
    nueva = catalogo.head(1).assign(aerolinea="Otra")
    assert np.isfinite(m.predict(modelos.rasgos(nueva))).all()


def test_modelo_desconocido():
    with pytest.raises(ValueError, match="desconocido"):
        modelos.construir("magia")
