"""Rutas y constantes del proyecto. Todo valor de entorno tiene un valor por omisión."""

import os
from pathlib import Path

RAIZ = Path(os.environ.get("VUELOS_RAIZ", Path(__file__).resolve().parents[2]))
CRUDO = RAIZ / "datalake" / "raw" / "Clean_Dataset.csv"
PROCESADO = RAIZ / "datalake" / "processed"
MODELOS = RAIZ / "models"
FIGURAS = RAIZ / "reports" / "figuras"

HUELLA_CRUDO = "480a7bfcbd380b7ae13a7ab5f13f7e175b5574338a037d7be54b32a8665c3e84"
SEMILLA = 7
PLIEGUES = 5
FRACCION_PRUEBA = 0.2
MONEDA = "INR"

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{PROCESADO / 'local.db'}")
