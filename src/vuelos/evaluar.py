"""Métricas, validación cruzada agrupada por vuelo e intervalos por remuestreo de vuelos."""

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from vuelos.config import FRACCION_PRUEBA, PLIEGUES, SEMILLA
from vuelos.modelos import objetivo, rasgos


def metricas(precio_real, precio_predicho) -> dict:
    real = np.asarray(precio_real, dtype=float)
    pred = np.asarray(precio_predicho, dtype=float)
    error = pred - real
    total = ((real - real.mean()) ** 2).sum()
    return {
        "mae": float(np.abs(error).mean()),
        "mape": float((np.abs(error) / real).mean() * 100),
        "rmse": float(np.sqrt((error**2).mean())),
        "r2": float(1 - (error**2).sum() / total) if total > 0 else float("nan"),
    }


def separar(df: pd.DataFrame, fraccion: float = FRACCION_PRUEBA, semilla: int = SEMILLA):
    """Separa por vuelo: ningún vuelo queda a la vez en desarrollo y en prueba."""
    corte = GroupShuffleSplit(n_splits=1, test_size=fraccion, random_state=semilla)
    i_dev, i_prueba = next(corte.split(df, groups=df["vuelo"]))
    return df.iloc[i_dev].reset_index(drop=True), df.iloc[i_prueba].reset_index(drop=True)


def validar(modelo, df: pd.DataFrame, pliegues: int = PLIEGUES) -> tuple[np.ndarray, list[dict]]:
    """Validación cruzada agrupada por vuelo. Devuelve el log-precio fuera de pliegue y las métricas de cada pliegue."""
    pliegues = min(pliegues, df["vuelo"].nunique())
    if pliegues < 2:
        raise ValueError("Hacen falta al menos dos vuelos distintos para validar")
    X, y = rasgos(df), objetivo(df)
    fuera = np.empty(len(df))
    por_pliegue = []
    for entreno, prueba in GroupKFold(n_splits=pliegues).split(X, y, groups=df["vuelo"]):
        copia = clone(modelo).fit(X.iloc[entreno], y[entreno])
        fuera[prueba] = copia.predict(X.iloc[prueba])
        por_pliegue.append(metricas(np.exp(y[prueba]), np.exp(fuera[prueba])))
    return fuera, por_pliegue


def resumen_pliegues(por_pliegue: list[dict]) -> dict:
    tabla = pd.DataFrame(por_pliegue)
    return {m: [float(tabla[m].mean()), float(tabla[m].std(ddof=1))] for m in tabla.columns}


def intervalo_mae(
    precio_real, precio_predicho, grupos, repeticiones: int = 1000, semilla: int = SEMILLA
) -> list[float]:
    """MAE con intervalo del 95 % remuestreando vuelos completos (las filas de un vuelo no son independientes)."""
    tabla = pd.DataFrame(
        {"g": np.asarray(grupos), "e": np.abs(np.asarray(precio_predicho) - np.asarray(precio_real))}
    )
    suma = tabla.groupby("g")["e"].agg(["sum", "count"])
    s, n = suma["sum"].to_numpy(), suma["count"].to_numpy()
    rng = np.random.default_rng(semilla)
    idx = rng.integers(0, len(s), size=(repeticiones, len(s)))
    muestras = s[idx].sum(axis=1) / n[idx].sum(axis=1)
    return [float(s.sum() / n.sum()), float(np.percentile(muestras, 2.5)), float(np.percentile(muestras, 97.5))]


def intervalo_reduccion(
    precio_real, pred_modelo, pred_base, grupos, repeticiones: int = 1000, semilla: int = SEMILLA
) -> list[float]:
    """Reducción relativa del MAE del modelo frente a la línea base (pareada, por vuelo), con intervalo del 95 %."""
    real = np.asarray(precio_real, dtype=float)
    tabla = pd.DataFrame(
        {
            "g": np.asarray(grupos),
            "m": np.abs(np.asarray(pred_modelo) - real),
            "b": np.abs(np.asarray(pred_base) - real),
        }
    )
    suma = tabla.groupby("g")[["m", "b"]].sum()
    m, b = suma["m"].to_numpy(), suma["b"].to_numpy()
    rng = np.random.default_rng(semilla)
    idx = rng.integers(0, len(m), size=(repeticiones, len(m)))
    muestras = 1 - m[idx].sum(axis=1) / b[idx].sum(axis=1)
    return [float(1 - m.sum() / b.sum()), float(np.percentile(muestras, 2.5)), float(np.percentile(muestras, 97.5))]


def sobreprecio_ultimos_dias(
    df: pd.DataFrame, cerca=(1, 3), lejos=(15, 49), repeticiones: int = 1000, semilla: int = SEMILLA
) -> dict:
    """Para cada vuelo y clase con precios en las dos ventanas: cuánto más cuesta comprar cerca de la fecha.

    Se compara el mismo vuelo consigo mismo, así la diferencia no viene de otras rutas o aerolíneas.
    """
    marcado = df.assign(
        ventana=np.select(
            [df["dias_anticipacion"].between(*cerca), df["dias_anticipacion"].between(*lejos)],
            ["cerca", "lejos"],
            default="",
        )
    )
    marcado = marcado[marcado["ventana"] != ""]
    medias = marcado.groupby(["vuelo", "clase", "ventana"])["precio"].mean().unstack("ventana").dropna()
    resultado = {}
    for clase, tabla in medias.groupby(level="clase"):
        razon = (tabla["cerca"] / tabla["lejos"]).to_numpy()
        rng = np.random.default_rng(semilla)
        muestras = np.median(razon[rng.integers(0, len(razon), size=(repeticiones, len(razon)))], axis=1)
        resultado[clase] = {
            "vuelos": int(len(razon)),
            "mediana": float(np.median(razon)),
            "ic95": [float(np.percentile(muestras, 2.5)), float(np.percentile(muestras, 97.5))],
        }
    return resultado
