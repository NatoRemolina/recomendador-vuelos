"""Entrena, evalúa y guarda el modelo de precio.

Orden del experimento:
1. Se separa un 20 % de los vuelos como prueba final; no se mira hasta el paso 5.
2. Validación cruzada de 5 pliegues agrupada por vuelo, sobre el 80 % restante, para la línea base y los modelos.
3. Optuna ajusta XGBoost con 3 pliegues agrupados dentro del 80 %; cada ensayo queda en MLflow.
4. Se elige el modelo por su error en validación cruzada.
5. Todos se evalúan una sola vez en la prueba, con intervalos del 95 % por remuestreo de vuelos.
6. El modelo elegido se reentrena con todos los datos para servirlo, y se calcula el precio esperado
   de cada opción del catálogo fuera de pliegue (sin haber visto ese vuelo), que usa el recomendador.

Uso: python -m vuelos.entrenar [--intentos 20]
"""

import argparse
import json
import time
from datetime import UTC, datetime

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, KFold

from vuelos import __version__, datos, evaluar, modelos
from vuelos.config import FIGURAS, MODELOS, PLIEGUES, SEMILLA

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

GRIS = "#9AA0A6"
AZUL = "#1A73E8"
CANDIDATOS = ["linea_base", "lineal", "bosque", "xgboost"]


def _mlflow():
    """MLflow es opcional: si no está instalado, el entrenamiento sigue igual."""
    try:
        import mlflow

        (MODELOS.parent / "mlruns").mkdir(exist_ok=True)
        mlflow.set_tracking_uri(f"sqlite:///{MODELOS.parent / 'mlruns' / 'mlflow.db'}")
        mlflow.set_experiment("precio-vuelos")
        return mlflow
    except Exception:  # noqa: BLE001
        return None


def ajustar_xgboost(dev: pd.DataFrame, intentos: int, mlflow) -> tuple[dict, float]:
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    X, y = modelos.rasgos(dev), modelos.objetivo(dev)
    cortes = list(GroupKFold(n_splits=3).split(X, y, groups=dev["vuelo"]))

    def objetivo(ensayo):
        hiper = {
            "n_estimators": ensayo.suggest_int("n_estimators", 200, 900, step=100),
            "learning_rate": ensayo.suggest_float("learning_rate", 0.03, 0.3, log=True),
            "max_depth": ensayo.suggest_int("max_depth", 4, 11),
            "min_child_weight": ensayo.suggest_float("min_child_weight", 1.0, 30.0, log=True),
            "subsample": ensayo.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": ensayo.suggest_float("colsample_bytree", 0.5, 1.0),
            "reg_lambda": ensayo.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
        }
        errores = []
        for entreno, prueba in cortes:
            m = modelos.construir("xgboost", **hiper).fit(X.iloc[entreno], y[entreno])
            errores.append(np.abs(np.exp(m.predict(X.iloc[prueba])) - np.exp(y[prueba])).mean())
        mae = float(np.mean(errores))
        if mlflow:
            with mlflow.start_run(run_name=f"optuna-{ensayo.number}", nested=True):
                mlflow.log_params(hiper)
                mlflow.log_metric("mae_cv3", mae)
        return mae

    estudio = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=SEMILLA))
    estudio.optimize(objetivo, n_trials=intentos)
    return estudio.best_params, float(estudio.best_value)


def figura_anticipacion(df: pd.DataFrame, ruta):
    tabla = df.groupby(["clase", "dias_anticipacion"])["precio"].median().reset_index()
    fig, ejes = plt.subplots(1, 2, figsize=(8, 3), sharex=True)
    for eje, clase in zip(ejes, ["economica", "ejecutiva"], strict=True):
        t = tabla[tabla["clase"] == clase]
        eje.plot(t["dias_anticipacion"], t["precio"], color=AZUL, lw=2)
        eje.set_title(f"Clase {'económica' if clase == 'economica' else 'ejecutiva'}", fontsize=10)
        eje.set_xlabel("Días de anticipación")
        eje.grid(alpha=0.3)
    ejes[0].set_ylabel("Precio mediano (INR)")
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def figura_metodos(resultados: dict, ruta):
    nombres = list(resultados)
    medias = [resultados[n]["prueba"]["mae_ic95"][0] for n in nombres]
    bajos = [resultados[n]["prueba"]["mae_ic95"][0] - resultados[n]["prueba"]["mae_ic95"][1] for n in nombres]
    altos = [resultados[n]["prueba"]["mae_ic95"][2] - resultados[n]["prueba"]["mae_ic95"][0] for n in nombres]
    colores = [GRIS if n == "linea_base" else AZUL for n in nombres]
    etiquetas = {
        "linea_base": "Línea base",
        "lineal": "Ridge",
        "bosque": "Random Forest",
        "xgboost": "XGBoost",
        "xgboost_optuna": "XGBoost + Optuna",
    }
    fig, eje = plt.subplots(figsize=(6.5, 2.8))
    eje.barh([etiquetas[n] for n in nombres], medias, xerr=[bajos, altos], color=colores, capsize=3)
    eje.invert_yaxis()
    eje.set_xlabel("Error absoluto medio en la prueba (INR), con IC 95 %")
    eje.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def explicar(modelo, prueba: pd.DataFrame, ruta) -> dict:
    import shap

    muestra = prueba.sample(n=min(2000, len(prueba)), random_state=SEMILLA)
    X = modelo.named_steps["previo"].transform(modelos.rasgos(muestra))
    explicador = shap.TreeExplainer(modelo.named_steps["modelo"])
    valores = explicador.shap_values(X)
    medio = dict(zip(X.columns, np.abs(valores).mean(axis=0).round(4).tolist(), strict=True))
    orden = sorted(medio, key=medio.get)
    fig, eje = plt.subplots(figsize=(6, 3))
    eje.barh(orden, [medio[k] for k in orden], color=AZUL)
    eje.set_xlabel("|SHAP| medio (efecto sobre el log-precio)")
    eje.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)
    return dict(sorted(medio.items(), key=lambda kv: -kv[1]))


def curva_aprendizaje(dev, prueba, hiper, ruta) -> list[dict]:
    vuelos = dev["vuelo"].drop_duplicates().sample(frac=1, random_state=SEMILLA).to_list()
    puntos = []
    for fraccion in [0.05, 0.1, 0.25, 0.5, 1.0]:
        elegidos = set(vuelos[: max(2, int(len(vuelos) * fraccion))])
        parte = dev[dev["vuelo"].isin(elegidos)]
        m = modelos.construir("xgboost", **hiper).fit(modelos.rasgos(parte), modelos.objetivo(parte))
        mae = evaluar.metricas(prueba["precio"], np.exp(m.predict(modelos.rasgos(prueba))))["mae"]
        puntos.append({"fraccion": fraccion, "filas": int(len(parte)), "vuelos": len(elegidos), "mae": round(mae, 1)})
    fig, eje = plt.subplots(figsize=(5, 2.8))
    eje.plot([p["filas"] for p in puntos], [p["mae"] for p in puntos], "o-", color=AZUL)
    eje.set_xscale("log")
    eje.set_xlabel("Filas de entrenamiento")
    eje.set_ylabel("MAE en la prueba (INR)")
    eje.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)
    return puntos


def figura_real_predicho(real, predicho, ruta):
    rng = np.random.default_rng(SEMILLA)
    idx = rng.choice(len(real), size=min(4000, len(real)), replace=False)
    fig, eje = plt.subplots(figsize=(4, 3.6))
    eje.scatter(np.asarray(real)[idx], np.asarray(predicho)[idx], s=4, alpha=0.3, color=AZUL)
    tope = max(np.max(real), np.max(predicho))
    eje.plot([0, tope], [0, tope], color=GRIS, lw=1)
    eje.set_xlabel("Precio real (INR)")
    eje.set_ylabel("Precio predicho (INR)")
    eje.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def main(intentos: int = 20) -> dict:
    inicio = time.time()
    MODELOS.mkdir(parents=True, exist_ok=True)
    FIGURAS.mkdir(parents=True, exist_ok=True)
    mlflow = _mlflow()
    df = datos.leer()
    dev, prueba = evaluar.separar(df)
    print(f"Datos: {len(df)} filas · desarrollo {len(dev)} · prueba {len(prueba)}")

    if mlflow:
        mlflow.start_run(run_name=f"entrenamiento-{datetime.now(UTC):%Y%m%d-%H%M}")

    # 2-3. Validación cruzada y ajuste con Optuna
    cv = {}
    for nombre in CANDIDATOS:
        _, por_pliegue = evaluar.validar(modelos.construir(nombre), dev)
        cv[nombre] = evaluar.resumen_pliegues(por_pliegue)
        print(f"CV {nombre}: MAE {cv[nombre]['mae'][0]:.0f} ± {cv[nombre]['mae'][1]:.0f}")
    mejores, mejor_mae = ajustar_xgboost(dev, intentos, mlflow)
    print(f"Optuna ({intentos} ensayos): MAE {mejor_mae:.0f} con {mejores}")
    _, por_pliegue = evaluar.validar(modelos.construir("xgboost_optuna", **mejores), dev)
    cv["xgboost_optuna"] = evaluar.resumen_pliegues(por_pliegue)

    # Contraste: la misma validación sin agrupar por vuelo (fuga entre filas del mismo vuelo)
    X_dev, y_dev = modelos.rasgos(dev), modelos.objetivo(dev)
    sin_agrupar = []
    for entreno, val in KFold(PLIEGUES, shuffle=True, random_state=SEMILLA).split(X_dev):
        m = modelos.construir("xgboost", **mejores).fit(X_dev.iloc[entreno], y_dev[entreno])
        sin_agrupar.append(evaluar.metricas(np.exp(y_dev[val]), np.exp(m.predict(X_dev.iloc[val])))["mae"])

    # 4. Elección por validación cruzada
    servido = min((n for n in cv if n != "linea_base"), key=lambda n: cv[n]["mae"][0])
    hiper = mejores if servido == "xgboost_optuna" else {}

    # 5. Prueba final, una sola vez
    resultados, predichos = {}, {}
    for nombre in [*CANDIDATOS, "xgboost_optuna"]:
        m = modelos.construir(nombre, **(mejores if nombre == "xgboost_optuna" else {}))
        m.fit(X_dev, y_dev)
        predichos[nombre] = np.exp(m.predict(modelos.rasgos(prueba)))
        resultados[nombre] = {
            "titulo": modelos.NOMBRES[nombre],
            "cv": cv[nombre],
            "prueba": evaluar.metricas(prueba["precio"], predichos[nombre]),
        }
        resultados[nombre]["prueba"]["mae_ic95"] = evaluar.intervalo_mae(
            prueba["precio"], predichos[nombre], prueba["vuelo"]
        )
        if nombre != "linea_base":
            resultados[nombre]["reduccion_vs_base_ic95"] = evaluar.intervalo_reduccion(
                prueba["precio"], predichos[nombre], predichos["linea_base"], prueba["vuelo"]
            )
        if nombre == servido:
            modelo_dev = m
        if mlflow:
            with mlflow.start_run(run_name=nombre, nested=True):
                mlflow.log_metrics({f"cv_{k}": v[0] for k, v in cv[nombre].items()})
                prueba_m = {f"prueba_{k}": v for k, v in resultados[nombre]["prueba"].items() if k != "mae_ic95"}
                mlflow.log_metrics(prueba_m)
        print(f"Prueba {nombre}: MAE {resultados[nombre]['prueba']['mae']:.0f}")

    shap_medio = explicar(modelo_dev, prueba, FIGURAS / "03_shap.png")
    curva = curva_aprendizaje(dev, prueba, hiper, FIGURAS / "04_curva_aprendizaje.png")
    figura_anticipacion(df, FIGURAS / "01_precio_por_anticipacion.png")
    figura_metodos(resultados, FIGURAS / "02_comparacion_metodos.png")
    figura_real_predicho(prueba["precio"], predichos[servido], FIGURAS / "05_real_vs_predicho.png")

    # 6. Modelo final y precio esperado fuera de pliegue para el catálogo
    final = modelos.construir(servido, **hiper).fit(modelos.rasgos(df), modelos.objetivo(df))
    joblib.dump(final, MODELOS / "modelo.joblib", compress=3)
    fuera, _ = evaluar.validar(modelos.construir(servido, **hiper), df)
    pd.DataFrame({"id": df["id"], "precio_esperado": np.exp(fuera).round(1)}).to_parquet(
        MODELOS / "precio_esperado.parquet", index=False
    )
    residuo = modelos.objetivo(df) - fuera

    sobreprecio = evaluar.sobreprecio_ultimos_dias(df)
    reduccion = resultados[servido]["reduccion_vs_base_ic95"]
    ficha = {
        "version": f"{__version__}+{datetime.now(UTC):%Y%m%d%H%M}",
        "entrenado": datetime.now(UTC).isoformat(timespec="seconds"),
        "semilla": SEMILLA,
        "datos": {
            "filas": int(len(df)),
            "vuelos": int(df["vuelo"].nunique()),
            "rutas": int(df.groupby(["origen", "destino"]).ngroups),
            "desarrollo": {"filas": int(len(dev)), "vuelos": int(dev["vuelo"].nunique())},
            "prueba": {"filas": int(len(prueba)), "vuelos": int(prueba["vuelo"].nunique())},
            "moneda": "INR",
        },
        "rasgos": modelos.RASGOS,
        "objetivo": "log(precio)",
        "validacion": "5 pliegues agrupados por vuelo sobre el 80 % de los vuelos; prueba final con el 20 % restante",
        "modelo_servido": servido,
        "titulo_servido": modelos.NOMBRES[servido],
        "hiperparametros": hiper,
        "optuna": {"intentos": intentos, "mejor_mae_cv3": round(mejor_mae, 1), "mejores": mejores},
        "metodos": resultados,
        "validacion_sin_agrupar_mae": [float(np.mean(sin_agrupar)), float(np.std(sin_agrupar, ddof=1))],
        "residuo_log": {
            "q10": float(np.quantile(residuo, 0.10)),
            "q90": float(np.quantile(residuo, 0.90)),
            "cobertura_nominal": 0.8,
        },
        "shap_medio": shap_medio,
        "curva_aprendizaje": curva,
        "hipotesis": {
            "h1": {
                "enunciado": "El modelo elegido reduce el error absoluto medio de la línea base en vuelos que no vio",
                "reduccion_ic95": reduccion,
                "se_sostiene": reduccion[1] > 0,
            },
            "h2": {
                "enunciado": "El mismo vuelo cuesta más si se compra con 1 a 3 días de anticipación que con 15 a 49",
                "razon_mediana_por_clase": sobreprecio,
                "se_sostiene": all(v["ic95"][0] > 1 for v in sobreprecio.values()),
            },
        },
        "segundos": round(time.time() - inicio, 1),
    }
    (MODELOS / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2))
    if mlflow:
        mlflow.log_dict(ficha, "ficha.json")
        mlflow.end_run()
    print(f"Listo en {ficha['segundos']} s · servido: {servido} · versión {ficha['version']}")
    return ficha


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--intentos", type=int, default=20)
    main(parser.parse_args().intentos)
