"""Genera el PDF de un documento de reports/ con Chrome o Chromium sin interfaz.

Uso: python reports/generar_pdf.py [articulo|presentacion]   (por omisión, los dos)
"""

import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CANDIDATOS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome"),
    shutil.which("chromium"),
    shutil.which("chromium-browser"),
]


def generar(nombre: str) -> None:
    navegador = next((c for c in CANDIDATOS if c and Path(c).exists()), None)
    if navegador is None:
        sys.exit(f"No se encontró Chrome ni Chromium: abre reports/{nombre}.html e imprime a PDF.")
    salida = AQUI / f"{nombre}.pdf"
    subprocess.run(
        [
            navegador,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={salida}",
            (AQUI / f"{nombre}.html").as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    print(f"Escrito {salida}")


if __name__ == "__main__":
    for documento in sys.argv[1:] or ["articulo", "presentacion"]:
        generar(documento)
