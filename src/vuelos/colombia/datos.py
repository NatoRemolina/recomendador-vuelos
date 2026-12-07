"""Lee las respuestas del buscador en vivo y las lleva al mismo esquema del catálogo principal."""

import hashlib
import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from vuelos.colombia import DESTINOS, ORIGENES
from vuelos.config import RAIZ

registro = logging.getLogger("vuelos.colombia")

CARPETA = RAIZ / "datalake" / "raw" / "colombia"          # respuestas crudas del buscador: solo en el equipo local
TABLAS = RAIZ / "datalake" / "raw" / "colombia-eeuu"      # tablas derivadas, versionadas
COLUMNAS = [
    "id", "consultado", "fecha_vuelo", "origen", "destino", "aerolinea", "vuelo", "salida", "llegada",
    "escalas", "conexiones", "clase", "duracion_h", "dias_anticipacion", "precio",
]


FRANJAS = ["madrugada", "mañana", "tarde", "atardecer", "noche", "trasnoche"]


def franja(hora: int) -> str:
    """Las mismas franjas del catálogo principal: madrugada 4–8, mañana 8–12, tarde 12–16, atardecer 16–20,
    noche 20–24 y trasnoche 0–4."""
    if 4 <= hora < 8:
        return "madrugada"
    if 8 <= hora < 12:
        return "mañana"
    if 12 <= hora < 16:
        return "tarde"
    if 16 <= hora < 20:
        return "atardecer"
    if 20 <= hora < 24:
        return "noche"
    return "trasnoche"


def opciones_de(respuesta: dict, origen: str, destino: str, fecha_vuelo: str, consultado: str) -> list[dict]:
    """Una fila por opción de la respuesta. Las que no traen precio o tramos se descartan."""
    filas, vistos = [], set()
    vuelo_dia = date.fromisoformat(fecha_vuelo)
    for opcion in respuesta.get("best_flights", []) + respuesta.get("other_flights", []):
        tramos = opcion.get("flights") or []
        if not tramos or not opcion.get("price") or not opcion.get("total_duration"):
            continue
        sale = datetime.strptime(tramos[0]["departure_airport"]["time"], "%Y-%m-%d %H:%M")
        llega = datetime.strptime(tramos[-1]["arrival_airport"]["time"], "%Y-%m-%d %H:%M")
        aerolineas = list(dict.fromkeys(t.get("airline", "?") for t in tramos))
        vuelo = " · ".join(t.get("flight_number", "?") for t in tramos)
        identificador = hashlib.sha1(f"{consultado}|{fecha_vuelo}|{vuelo}|{opcion['price']}".encode()).hexdigest()[:16]
        if identificador in vistos:  # la misma opción repetida dentro de una respuesta cuenta una vez
            continue
        vistos.add(identificador)
        filas.append(
            {
                "id": identificador,
                "consultado": consultado,
                "fecha_vuelo": fecha_vuelo,
                "origen": origen,
                "destino": destino,
                "aerolinea": aerolineas[0] if len(aerolineas) == 1 else "Varias",
                "vuelo": vuelo,
                "salida": franja(sale.hour),
                "llegada": franja(llega.hour),
                "escalas": min(len(opcion.get("layovers") or []), 2),
                "conexiones": " · ".join(c.get("id", "?") for c in opcion.get("layovers") or []),
                "clase": "economica",
                "duracion_h": round(opcion["total_duration"] / 60, 2),
                "dias_anticipacion": (vuelo_dia - date.fromisoformat(consultado)).days,
                "precio": int(opcion["price"]),
            }
        )
    return filas


def historial_de(respuesta: dict, origen: str, destino: str, fecha_vuelo: str) -> list[dict]:
    """El precio más bajo de la ruta en cada día anterior, según el buscador."""
    vuelo_dia = date.fromisoformat(fecha_vuelo)
    filas = []
    for marca, precio in respuesta.get("price_insights", {}).get("price_history", []):
        dia = datetime.fromtimestamp(marca, UTC).date()
        filas.append(
            {
                "origen": origen,
                "destino": destino,
                "fecha_vuelo": fecha_vuelo,
                "dia": dia.isoformat(),
                "dias_anticipacion": (vuelo_dia - dia).days,
                "precio_minimo": int(precio),
            }
        )
    return filas


def leer(carpeta: Path = CARPETA) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Devuelve (opciones, historial, resumen por ruta) de todas las respuestas guardadas."""
    opciones, historial, resumen = [], [], []
    for archivo in sorted(carpeta.glob("*.json")):
        try:
            respuesta = json.loads(archivo.read_text())
            meta = respuesta.get("_recolector", {})
            origen, destino = meta.get("origen"), meta.get("destino")
            if origen not in ORIGENES or destino not in DESTINOS:
                continue
            nuevas_opciones = opciones_de(respuesta, origen, destino, meta["fecha"], meta["consultado"])
            nuevo_historial = historial_de(respuesta, origen, destino, meta["fecha"])
            insights = respuesta.get("price_insights") or {}
            rango = insights.get("typical_price_range") or [None, None]
            fila_resumen = {
                "origen": origen,
                "destino": destino,
                "fecha_vuelo": meta["fecha"],
                "consultado": meta["consultado"],
                "precio_mas_bajo": insights.get("lowest_price"),
                "nivel": insights.get("price_level"),
                "tipico_min": rango[0],
                "tipico_max": rango[1],
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            # Un archivo a medio escribir o ajeno no debe impedir que arranque el sistema.
            registro.warning("Se omite %s: no se pudo leer (%s)", archivo.name, type(error).__name__)
            continue
        opciones += nuevas_opciones
        historial += nuevo_historial
        resumen.append(fila_resumen)
    df = pd.DataFrame(opciones, columns=COLUMNAS).drop_duplicates(subset=["id"]).reset_index(drop=True)
    hist = pd.DataFrame(historial).drop_duplicates(subset=["origen", "destino", "fecha_vuelo", "dia"])
    return df, hist.reset_index(drop=True), pd.DataFrame(resumen)


def leer_tablas(tablas: Path = TABLAS) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Las tablas derivadas que se versionan. Si no existen, devuelve tablas vacías."""
    if not (tablas / "opciones.csv").exists():
        return pd.DataFrame(columns=COLUMNAS), pd.DataFrame(), pd.DataFrame()
    opciones = pd.read_csv(tablas / "opciones.csv", dtype={"id": str, "conexiones": str}, keep_default_na=False)
    historial = pd.read_csv(tablas / "historial.csv")
    resumen = pd.read_csv(tablas / "resumen.csv")
    return opciones[COLUMNAS], historial, resumen


def cargar(carpeta: Path = CARPETA, tablas: Path = TABLAS) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Todo lo conocido: las tablas versionadas más las respuestas crudas que haya en el equipo, sin repetir."""
    op_t, hist_t, res_t = leer_tablas(tablas)
    vacio = (pd.DataFrame(columns=COLUMNAS), pd.DataFrame(), pd.DataFrame())
    op_c, hist_c, res_c = leer(carpeta) if carpeta.exists() else vacio

    def unir(a: pd.DataFrame, b: pd.DataFrame, llave: list[str]) -> pd.DataFrame:
        partes = [x for x in (a, b) if not x.empty]
        if not partes:
            return a
        return pd.concat(partes, ignore_index=True).drop_duplicates(subset=llave, keep="last").reset_index(drop=True)

    return (
        unir(op_t, op_c, ["id"]),
        unir(hist_t, hist_c, ["origen", "destino", "fecha_vuelo", "dia"]),
        unir(res_t, res_c, ["origen", "destino", "fecha_vuelo", "consultado"]),
    )


def exportar(carpeta: Path = CARPETA, tablas: Path = TABLAS) -> dict:
    """Escribe las tablas derivadas (sin respuestas crudas, enlaces ni claves) para versionarlas."""
    opciones, historial, resumen = cargar(carpeta, tablas)
    tablas.mkdir(parents=True, exist_ok=True)
    opciones.sort_values(["consultado", "fecha_vuelo", "origen", "destino", "precio", "id"]).to_csv(
        tablas / "opciones.csv", index=False)
    historial.sort_values(["origen", "destino", "fecha_vuelo", "dia"]).to_csv(tablas / "historial.csv", index=False)
    resumen.sort_values(["origen", "destino", "fecha_vuelo", "consultado"]).to_csv(tablas / "resumen.csv", index=False)
    return {"opciones": len(opciones), "historial": len(historial), "resumen": len(resumen)}


if __name__ == "__main__":
    print(exportar())
