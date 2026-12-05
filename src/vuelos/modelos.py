"""Línea base y modelos de precio. Todos predicen el logaritmo del precio."""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, SplineTransformer, StandardScaler
from xgboost import XGBRegressor

from vuelos.config import SEMILLA

CATEGORICAS = ["aerolinea", "origen", "destino", "salida", "llegada", "clase"]
NUMERICAS = ["escalas", "duracion_h", "dias_anticipacion"]
RASGOS = CATEGORICAS + NUMERICAS

NOMBRES = {
    "linea_base": "Línea base: mediana por ruta, clase y escalas",
    "lineal": "Regresión lineal regularizada (Ridge)",
    "bosque": "Bosque aleatorio (Random Forest)",
    "xgboost": "XGBoost con hiperparámetros por defecto del proyecto",
    "xgboost_optuna": "XGBoost ajustado con Optuna",
}


def rasgos(df: pd.DataFrame) -> pd.DataFrame:
    return df[RASGOS]


def objetivo(df: pd.DataFrame) -> np.ndarray:
    return np.log(df["precio"].to_numpy(dtype=float))


class LineaBase(BaseEstimator, RegressorMixin):
    """Mediana del log-precio por ruta, clase y escalas; si el grupo no se vio, la de la clase."""

    grupos = ["origen", "destino", "clase", "escalas"]

    def fit(self, X: pd.DataFrame, y):
        tabla = X[self.grupos].copy()
        tabla["y"] = np.asarray(y, dtype=float)
        self.mediana_grupo_ = tabla.groupby(self.grupos)["y"].median().to_dict()
        self.mediana_clase_ = tabla.groupby("clase")["y"].median().to_dict()
        self.mediana_global_ = float(np.median(tabla["y"]))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        claves = list(X[self.grupos].itertuples(index=False, name=None))
        salida = []
        for clave in claves:
            valor = self.mediana_grupo_.get(clave)
            if valor is None:
                valor = self.mediana_clase_.get(clave[2], self.mediana_global_)
            salida.append(valor)
        return np.asarray(salida, dtype=float)


def lineal(alpha: float = 1.0) -> Pipeline:
    previo = ColumnTransformer(
        [
            ("categoricas", OneHotEncoder(handle_unknown="ignore"), CATEGORICAS + ["escalas"]),
            ("duracion", StandardScaler(), ["duracion_h"]),
            ("anticipacion", SplineTransformer(n_knots=6, degree=3), ["dias_anticipacion"]),
        ]
    )
    return Pipeline([("previo", previo), ("modelo", Ridge(alpha=alpha))])


def _ordinal() -> ColumnTransformer:
    """Codifica las categorías como enteros; a los árboles les basta y no multiplica columnas."""
    return ColumnTransformer(
        [
            (
                "categoricas",
                OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
                CATEGORICAS,
            )
        ],
        remainder="passthrough",
        verbose_feature_names_out=False,
    ).set_output(transform="pandas")


def bosque(**hiper) -> Pipeline:
    parametros = {"n_estimators": 120, "max_samples": 0.3, "min_samples_leaf": 5, "max_features": 0.6}
    parametros.update(hiper)
    modelo = RandomForestRegressor(random_state=SEMILLA, n_jobs=-1, **parametros)
    return Pipeline([("previo", _ordinal()), ("modelo", modelo)])


def xgboost(**hiper) -> Pipeline:
    parametros = {
        "n_estimators": 400,
        "learning_rate": 0.1,
        "max_depth": 8,
        "min_child_weight": 1.0,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "reg_lambda": 1.0,
    }
    parametros.update(hiper)
    modelo = XGBRegressor(tree_method="hist", random_state=SEMILLA, n_jobs=-1, **parametros)
    return Pipeline([("previo", _ordinal()), ("modelo", modelo)])


def construir(nombre: str, **hiper):
    if nombre == "linea_base":
        return LineaBase()
    if nombre == "lineal":
        return lineal(**hiper)
    if nombre == "bosque":
        return bosque(**hiper)
    if nombre in ("xgboost", "xgboost_optuna"):
        return xgboost(**hiper)
    raise ValueError(f"Modelo desconocido: {nombre}")
