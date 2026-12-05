"""Genera reports/articulo.pdf desde reports/articulo.html con Chrome o Chromium sin interfaz."""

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


def main() -> None:
    navegador = next((c for c in CANDIDATOS if c and Path(c).exists()), None)
    if navegador is None:
        sys.exit("No se encontró Chrome ni Chromium: abre reports/articulo.html e imprime a PDF.")
    salida = AQUI / "articulo.pdf"
    subprocess.run(
        [
            navegador,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={salida}",
            (AQUI / "articulo.html").as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    print(f"Escrito {salida}")


if __name__ == "__main__":
    main()
