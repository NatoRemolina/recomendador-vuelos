"""Lectura y limpieza del catálogo de vuelos.

El archivo de origen está en inglés; aquí se renombra y se traduce a un esquema estable
que usan el ETL, los modelos y la API.
"""

from pathlib import Path

import pandas as pd

from vuelos.config import CRUDO

RENOMBRES = {
    "airline": "aerolinea",
    "flight": "vuelo",
    "source_city": "origen",
    "departure_time": "salida",
    "stops": "escalas",
    "arrival_time": "llegada",
    "destination_city": "destino",
    "class": "clase",
    "duration": "duracion_h",
    "days_left": "dias_anticipacion",
    "price": "precio",
}

FRANJAS = {
    "Early_Morning": "madrugada",
    "Morning": "mañana",
    "Afternoon": "tarde",
    "Evening": "atardecer",
    "Night": "noche",
    "Late_Night": "trasnoche",
}
ORDEN_FRANJAS = list(FRANJAS.values())
ESCALAS = {"zero": 0, "one": 1, "two_or_more": 2}
CLASES = {"Economy": "economica", "Business": "ejecutiva"}
AEROLINEAS = {
    "SpiceJet": "SpiceJet",
    "AirAsia": "AirAsia",
    "Vistara": "Vistara",
    "GO_FIRST": "GO FIRST",
    "Indigo": "Indigo",
    "Air_India": "Air India",
}
CIUDADES = ["Bangalore", "Chennai", "Delhi", "Hyderabad", "Kolkata", "Mumbai"]

COLUMNAS = [
    "id",
    "aerolinea",
    "vuelo",
    "origen",
    "salida",
    "escalas",
    "llegada",
    "destino",
    "clase",
    "duracion_h",
    "dias_anticipacion",
    "precio",
]


def limpiar(crudo: pd.DataFrame) -> pd.DataFrame:
    """Renombra, traduce y valida. El `id` es la posición de la fila en el archivo de origen."""
    faltan = set(RENOMBRES) - set(crudo.columns)
    if faltan:
        raise ValueError(f"Faltan columnas en el archivo de origen: {sorted(faltan)}")
    df = crudo[list(RENOMBRES)].rename(columns=RENOMBRES).copy()
    df.insert(0, "id", range(len(df)))
    df["salida"] = df["salida"].map(FRANJAS)
    df["llegada"] = df["llegada"].map(FRANJAS)
    df["escalas"] = df["escalas"].map(ESCALAS)
    df["clase"] = df["clase"].map(CLASES)
    df["aerolinea"] = df["aerolinea"].map(AEROLINEAS)
    for columna in ["salida", "llegada", "escalas", "clase", "aerolinea"]:
        if df[columna].isna().any():
            raise ValueError(f"Valor desconocido en la columna {columna}")
    df["escalas"] = df["escalas"].astype("int64")
    df["duracion_h"] = df["duracion_h"].astype("float64")
    df["dias_anticipacion"] = df["dias_anticipacion"].astype("int64")
    df["precio"] = df["precio"].astype("int64")
    problemas = []
    if (df["precio"] <= 0).any():
        problemas.append("precio no positivo")
    if (df["duracion_h"] <= 0).any():
        problemas.append("duración no positiva")
    if not df["dias_anticipacion"].between(1, 49).all():
        problemas.append("anticipación fuera de 1 a 49 días")
    if (df["origen"] == df["destino"]).any():
        problemas.append("origen igual al destino")
    if problemas:
        raise ValueError("Datos inválidos: " + ", ".join(problemas))
    return df[COLUMNAS]


def leer(ruta: Path = CRUDO) -> pd.DataFrame:
    """Lee el archivo de origen y lo devuelve limpio."""
    return limpiar(pd.read_csv(ruta))
