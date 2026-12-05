"""Demanda por ruta: pasajeros mensuales Colombia → Estados Unidos, por aerolínea.

Fuente: Aeronáutica Civil de Colombia, «Transporte Aéreo Comercial – Tráfico Origen-Destino», publicado en
datos.gov.co con licencia CC BY-SA 4.0. Son los pasajeros que cada aerolínea reportó entre ese origen y ese
destino en vuelos regulares. En los datos aparecen aerolíneas sin vuelo directo en la ruta (Copa, por Panamá):
la cifra incluye a quienes conectan con la misma aerolínea. No trae precios; da la temporada de cada mes y
las aerolíneas que compiten.

La consulta no necesita clave. La tabla derivada se versiona para que el sistema levante sin red.

Uso: python -m vuelos.colombia.demanda [--desde 2023]
"""

import argparse
from pathlib import Path

import pandas as pd

from vuelos.colombia import DESTINOS, ORIGENES
from vuelos.colombia.datos import TABLAS

URL = "https://www.datos.gov.co/resource/gb6w-ynu4.json"
FUENTE = {
    "nombre": "Aeronáutica Civil de Colombia · Transporte Aéreo Comercial – Tráfico Origen-Destino",
    "url": "https://www.datos.gov.co/Transporte/Transporte-A-reo-Comercial-Tr-fico-Origen-Destino-/gb6w-ynu4",
    "licencia": "CC BY-SA 4.0",
}
DESDE = 2023
COLUMNAS = ["origen", "destino", "anio", "mes", "aerolinea", "pasajeros"]
LLAVE = ["origen", "destino", "anio", "mes", "aerolinea"]
ALTA, BAJA = 1.05, 0.95
COMPITE = 0.05   # participación mínima para contar a una aerolínea como competidora de la ruta
# Sigla OACI → nombre comercial, igual al que usa el catálogo de opciones. Las filiales van con su grupo.
MARCAS = {
    "AVA": "Avianca", "TAI": "Avianca", "LRC": "Avianca", "GLG": "Avianca",
    "AAL": "American", "NKS": "Spirit", "JBU": "JetBlue", "CMP": "COPA", "DAL": "Delta", "UAL": "United",
    "ARE": "LATAM", "LAN": "LATAM", "UAE": "Emirates", "AMX": "Aeromexico", "ACA": "Air Canada",
    "VVC": "Viva", "RPB": "AeroRepública", "FFT": "Frontier", "DWI": "Arajet",
    "KLM": "KLM", "ARG": "Aerolíneas Argentinas",
}


def _lista(codigos) -> str:
    return ",".join(f"'{c}'" for c in codigos)


def descargar(desde: int = DESDE) -> pd.DataFrame:
    """Pasajeros por ruta, mes y aerolínea en vuelos regulares, desde enero del año indicado."""
    import httpx  # solo hace falta para actualizar la tabla; el ETL la lee ya versionada y corre sin red

    parametros = {
        "$select": "origen,destino,a_o,n_mero_de_mes,sigla_empresa,max(nombre) as nombre,"
                   "sum(pasajeros) as total",   # otro nombre: el portal confunde el alias con la columna del filtro
        "$where": f"origen in({_lista(ORIGENES)}) AND destino in({_lista(DESTINOS)}) AND tipo_vuelo='R' "
                  f"AND pasajeros>0 AND a_o>={int(desde)}",
        "$group": "origen,destino,a_o,n_mero_de_mes,sigla_empresa",
        "$limit": "50000",
    }
    r = httpx.get(URL, params=parametros, timeout=60)
    r.raise_for_status()
    df = pd.DataFrame(r.json())
    if df.empty:
        return pd.DataFrame(columns=COLUMNAS)
    df = df.rename(columns={"a_o": "anio", "n_mero_de_mes": "mes", "total": "pasajeros"})
    df["aerolinea"] = df["sigla_empresa"].map(MARCAS).fillna(df["nombre"].str.strip().str.title())
    for columna in ("anio", "mes", "pasajeros"):
        df[columna] = pd.to_numeric(df[columna]).round().astype(int)
    df = df.groupby(LLAVE, as_index=False)["pasajeros"].sum()
    df = df[df["pasajeros"] > 0]
    return df[COLUMNAS].sort_values(LLAVE).reset_index(drop=True)


def exportar(df: pd.DataFrame, tablas: Path = TABLAS) -> int:
    tablas.mkdir(parents=True, exist_ok=True)
    df[COLUMNAS].sort_values(LLAVE).to_csv(tablas / "demanda.csv", index=False)
    return len(df)


def leer(tablas: Path = TABLAS) -> pd.DataFrame:
    """La tabla versionada. Si no existe, devuelve una tabla vacía."""
    if not (tablas / "demanda.csv").exists():
        return pd.DataFrame(columns=COLUMNAS)
    return pd.read_csv(tablas / "demanda.csv")[COLUMNAS]


def temporada(indice: float | None) -> str | None:
    """Alta si el mes mueve al menos 5 % más pasajeros que el mes promedio de la ruta; baja si mueve 5 % menos."""
    if indice is None:
        return None
    if indice >= ALTA:
        return "alta"
    if indice <= BAJA:
        return "baja"
    return "media"


def _marca(indice_mes: int) -> str:
    return f"{(indice_mes - 1) // 12}-{(indice_mes - 1) % 12 + 1:02d}"


def resumen(ruta: pd.DataFrame, ultimo: tuple[int, int], mes_vuelo: int | None = None) -> dict:
    """Temporada por mes y aerolíneas de una ruta.

    `ruta` trae las filas de una sola ruta y `ultimo` es el último (año, mes) publicado en toda la tabla.
    La temporada sale solo de los años en que la ruta tuvo pasajeros los 12 meses: cada mes se compara con
    el promedio de su propio año, para que el crecimiento de la ruta no se confunda con la temporada.
    Las aerolíneas son las que llevaron pasajeros en los últimos 12 meses publicados.
    """
    mensual = ruta.groupby(["anio", "mes"])["pasajeros"].sum().unstack("mes").reindex(columns=range(1, 13))
    completos = mensual.dropna()
    completos = completos[(completos > 0).all(axis=1)]
    meses, indice_vuelo = [], None
    if not completos.empty:
        indices = completos.div(completos.mean(axis=1), axis=0).mean(axis=0)
        promedio = completos.mean(axis=0)
        meses = [{"mes": m, "pasajeros": round(float(promedio[m])), "indice": round(float(indices[m]), 3),
                  "temporada": temporada(round(float(indices[m]), 3))} for m in range(1, 13)]
        if mes_vuelo is not None:
            indice_vuelo = meses[mes_vuelo - 1]["indice"]

    fin = ultimo[0] * 12 + ultimo[1]
    reciente = ruta[(ruta["anio"] * 12 + ruta["mes"]).between(fin - 11, fin)]
    por_aerolinea = reciente.groupby("aerolinea")["pasajeros"].sum().sort_values(ascending=False)
    total = int(por_aerolinea.sum())
    aerolineas = [{"aerolinea": nombre, "pasajeros": int(p), "participacion": round(int(p) / total, 3)}
                  for nombre, p in por_aerolinea.items() if p > 0]
    return {
        "hasta": f"{ultimo[0]}-{ultimo[1]:02d}",
        "anios_base": [int(a) for a in completos.index],
        "mes_vuelo": mes_vuelo,
        "indice": indice_vuelo,
        "temporada": temporada(indice_vuelo),
        "meses": meses,
        "aerolineas": aerolineas,
        "competidoras": sum(a["participacion"] >= COMPITE for a in aerolineas),
        "pasajeros_ultimo_anio": total,
        "periodo_aerolineas": [_marca(fin - 11), _marca(fin)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trae la demanda por ruta desde datos.gov.co")
    parser.add_argument("--desde", type=int, default=DESDE, help="Año inicial (por omisión, 2023)")
    tabla = descargar(parser.parse_args().desde)
    if tabla.empty:
        raise SystemExit("La fuente no devolvió filas: no se toca la tabla versionada.")
    print({"filas": exportar(tabla), "rutas": tabla.groupby(["origen", "destino"]).ngroups,
           "hasta": f"{tabla['anio'].max()}-{tabla[tabla['anio'] == tabla['anio'].max()]['mes'].max():02d}"})
