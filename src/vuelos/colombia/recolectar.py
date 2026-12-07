"""Recolector del buscador en vivo para las rutas Colombia → Estados Unidos.

Una búsqueda de solo ida por ruta y fecha en Google Flights (vía SerpApi). Cada respuesta trae las opciones
de hoy y el historial de unos 60 días del precio más bajo de la ruta. Las respuestas se guardan crudas en
datalake/raw/colombia/, que no se versiona: son datos de Google Flights.

La clave se lee de la variable SERPAPI_KEY y nunca se escribe ni se imprime.

Uso: python -m vuelos.colombia.recolectar --fecha 2027-01-20 [--rutas MDE-MIA,BOG-JFK] [--tope 16]
"""

import argparse
import json
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from vuelos.colombia import RUTAS
from vuelos.config import RAIZ

CARPETA = RAIZ / "datalake" / "raw" / "colombia"
URL = "https://serpapi.com/search.json"

# La clave va en la dirección de cada búsqueda y httpx escribe esa dirección completa en sus registros de nivel
# INFO. Por eso sus registros solo salen desde WARNING en cualquier programa que use este módulo.
for _nombre in ("httpx", "httpcore"):
    logging.getLogger(_nombre).setLevel(logging.WARNING)


def archivo(origen: str, destino: str, fecha: str, consultado: str) -> Path:
    return CARPETA / f"{origen}_{destino}_{fecha}_{consultado}.json"


def escribir(destino: Path, datos: dict) -> None:
    """Escribe el JSON en un temporal y lo renombra: nunca queda un archivo a medio escribir."""
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False))
    os.replace(temporal, destino)


def buscar(origen: str, destino: str, fecha: str, clave: str) -> dict:
    parametros = {
        "engine": "google_flights",
        "departure_id": origen,
        "arrival_id": destino,
        "outbound_date": fecha,
        "type": "2",
        "travel_class": "1",
        "adults": "1",
        "currency": "USD",
        "hl": "en",
        "gl": "co",
        "api_key": clave,
    }
    r = httpx.get(URL, params=parametros, timeout=60)
    if r.is_error:
        # El error de httpx lleva la dirección con la clave: se reemplaza por uno que solo dice el código.
        raise RuntimeError(f"el buscador respondió {r.status_code}")
    datos = r.json()
    if "error" in datos:
        raise RuntimeError(datos["error"])
    datos.pop("search_parameters", None)
    datos.get("search_metadata", {}).pop("json_endpoint", None)
    return datos


def main(fecha: str, rutas: list[tuple[str, str]], tope: int) -> None:
    clave = os.environ.get("SERPAPI_KEY")
    if not clave:
        raise SystemExit("Falta SERPAPI_KEY en el entorno: la búsqueda en vivo está apagada.")
    CARPETA.mkdir(parents=True, exist_ok=True)
    hoy = datetime.now(UTC).strftime("%Y-%m-%d")
    hechas = 0
    for origen, destino in rutas:
        destino_archivo = archivo(origen, destino, fecha, hoy)
        if destino_archivo.exists():
            print(f"{origen}→{destino}: ya consultada hoy, se omite")
            continue
        if hechas >= tope:
            print(f"Tope de {tope} búsquedas alcanzado")
            break
        try:
            datos = buscar(origen, destino, fecha, clave)
        except (httpx.HTTPError, RuntimeError) as error:
            print(f"{origen}→{destino}: falló ({type(error).__name__}: {str(error)[:80]})")
            continue
        datos["_recolector"] = {"origen": origen, "destino": destino, "fecha": fecha, "consultado": hoy}
        escribir(destino_archivo, datos)
        opciones = len(datos.get("best_flights", [])) + len(datos.get("other_flights", []))
        historial = len(datos.get("price_insights", {}).get("price_history", []))
        print(f"{origen}→{destino}: {opciones} opciones, {historial} días de historial")
        hechas += 1
        time.sleep(1)
    print(f"Búsquedas hechas: {hechas}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recolecta opciones de vuelo Colombia → Estados Unidos")
    parser.add_argument("--fecha", required=True, help="Fecha de salida AAAA-MM-DD")
    parser.add_argument("--rutas", default="", help="Rutas ORIGEN-DESTINO separadas por coma (por omisión, las 16)")
    parser.add_argument("--tope", type=int, default=16)
    argumentos = parser.parse_args()
    elegidas = [tuple(r.split("-")) for r in argumentos.rutas.split(",") if r] or RUTAS
    main(argumentos.fecha, elegidas, argumentos.tope)
