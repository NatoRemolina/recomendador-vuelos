"""Modelo de precio para las rutas Colombia → Estados Unidos, con los datos del buscador en vivo.

Mismo método que el modelo principal: línea base, Ridge, Random Forest y XGBoost, validación cruzada de 5 pliegues
agrupada por tramos compartidos e intervalos del 95 % por remuestreo de vuelos. Con pocos datos no hay prueba aparte:
la cifra que se reporta es la de validación cruzada. El modelo se sirve solo si su reducción del error
frente a la línea base tiene un intervalo por encima de cero; si no, se sirve la línea base y se dice.

Entrena con las tablas versionadas de datalake/raw/colombia-eeuu/ (lo recogido en el equipo entra con
`make colombia-tablas`).

Uso: python -m vuelos.colombia.entrenar
"""

import json
from datetime import UTC, datetime

import joblib
import numpy as np
import pandas as pd

from vuelos import evaluar, modelos
from vuelos.colombia import datos
from vuelos.config import MODELOS

CARPETA = MODELOS / "colombia"
CANDIDATOS = {
    "linea_base": {},
    "lineal": {"alpha": 3.0},
    "bosque": {"n_estimators": 300, "max_samples": None, "min_samples_leaf": 2, "max_features": 0.6},
    "xgboost": {"n_estimators": 300, "learning_rate": 0.05, "max_depth": 3, "min_child_weight": 2.0,
                "subsample": 0.9, "colsample_bytree": 0.9},
}
MINIMO_OPCIONES = 40


def grupos_por_tramo(vuelos: pd.Series) -> pd.Series:
    """Itinerarios que comparten algún tramo de vuelo quedan en el mismo grupo (componentes conexas).

    Así la validación nunca deja un mismo tramo, por ejemplo AV 36, en entrenamiento y en validación a la vez.
    """
    padre: dict[str, str] = {}

    def raiz(x: str) -> str:
        while padre.setdefault(x, x) != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    for itinerario in vuelos:
        tramos = itinerario.split(" · ")
        for tramo in tramos[1:]:
            padre[raiz(tramo)] = raiz(tramos[0])
    return vuelos.map(lambda itinerario: raiz(itinerario.split(" · ")[0]))


def main() -> dict:
    # Solo las tablas versionadas, ordenadas por id: quien clone el repositorio obtiene exactamente las mismas cifras.
    # Lo recogido en el equipo entra al modelo después de `make colombia-tablas`, que lo pasa a esas tablas.
    opciones, historial, resumen = datos.leer_tablas()
    opciones = opciones.sort_values("id").reset_index(drop=True)
    CARPETA.mkdir(parents=True, exist_ok=True)
    if len(opciones) < MINIMO_OPCIONES:
        raise SystemExit(f"Hay {len(opciones)} opciones; hacen falta al menos {MINIMO_OPCIONES}. Corre el recolector.")
    # La validación agrupa por componentes de tramos compartidos, no por itinerario
    agrupadas = opciones.assign(vuelo=grupos_por_tramo(opciones["vuelo"]))
    grupos = agrupadas["vuelo"]
    resultados, fuera = {}, {}
    for nombre, hiper in CANDIDATOS.items():
        oof, por_pliegue = evaluar.validar(modelos.construir(nombre, **hiper), agrupadas)
        fuera[nombre] = np.exp(oof)
        resultados[nombre] = {
            "cv": evaluar.resumen_pliegues(por_pliegue),
            "fuera_de_pliegue": evaluar.metricas(opciones["precio"], fuera[nombre]),
            "mae_ic95": evaluar.intervalo_mae(opciones["precio"], fuera[nombre], grupos),
        }
        if nombre != "linea_base":
            resultados[nombre]["reduccion_vs_base_ic95"] = evaluar.intervalo_reduccion(
                opciones["precio"], fuera[nombre], fuera["linea_base"], grupos
            )
    mejor = min((n for n in CANDIDATOS if n != "linea_base"), key=lambda n: resultados[n]["cv"]["mae"][0])
    supera = resultados[mejor]["reduccion_vs_base_ic95"][1] > 0
    servido = mejor if supera else "linea_base"
    final = modelos.construir(servido, **CANDIDATOS[servido]).fit(modelos.rasgos(opciones), modelos.objetivo(opciones))
    joblib.dump(final, CARPETA / "modelo.joblib", compress=3)
    pd.DataFrame({"id": opciones["id"], "precio_esperado": fuera[servido].round(1)}).to_parquet(
        CARPETA / "precio_esperado.parquet", index=False
    )
    residuo = np.log(opciones["precio"].to_numpy(float)) - np.log(fuera[servido])
    ficha = {
        "version": f"colombia-{datetime.now(UTC):%Y%m%d%H%M}",
        "entrenado": datetime.now(UTC).isoformat(timespec="seconds"),
        "datos": {
            "opciones": int(len(opciones)),
            "rutas": int(opciones.groupby(["origen", "destino"]).ngroups),
            "aerolineas": int(opciones["aerolinea"].nunique()),
            "consultas": sorted(opciones["consultado"].unique().tolist()),
            "fechas_de_vuelo": sorted(opciones["fecha_vuelo"].unique().tolist()),
            "historial_puntos": int(len(historial)),
            "moneda": "USD",
        },
        "aerolineas": sorted(opciones["aerolinea"].unique().tolist()),
        "duracion_mediana_h": {
            f"{o}-{d}-{int(e)}": float(v)
            for (o, d, e), v in opciones.groupby(["origen", "destino", "escalas"])["duracion_h"].median().items()
        },
        "validacion": "5 pliegues agrupados por tramos compartidos (un mismo tramo nunca queda a los dos lados); "
        "con pocos datos no hay prueba aparte",
        "grupos_de_validacion": int(grupos.nunique()),
        "metodos": resultados,
        "mejor": mejor,
        "modelo_servido": servido,
        "supera_linea_base": bool(supera),
        "regla": "se sirve el modelo solo si el intervalo del 95 % de su reducción frente a la línea base es positivo",
        "residuo_log": {"q10": float(np.quantile(residuo, 0.1)), "q90": float(np.quantile(residuo, 0.9))},
    }
    (CARPETA / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2))
    for nombre, r in resultados.items():
        red = r.get("reduccion_vs_base_ic95")
        extra = f" · reducción {red[0]:.0%} [{red[1]:.0%}; {red[2]:.0%}]" if red else ""
        print(f"{nombre}: MAE {r['mae_ic95'][0]:.0f} USD [{r['mae_ic95'][1]:.0f}; {r['mae_ic95'][2]:.0f}]{extra}")
    print(f"Servido: {servido} ({'supera' if supera else 'no supera'} a la línea base) · {ficha['version']}")
    return ficha


if __name__ == "__main__":
    main()
