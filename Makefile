PY := .venv/bin/python
export PYTHONPATH := src

.PHONY: entorno probar entrenar etl cuadernos articulo arriba abajo

entorno:  ## Crea .venv con Python 3.12 e instala lo necesario para desarrollar y entrenar
	python3.12 -m venv .venv && $(PY) -m pip install -q --upgrade pip && $(PY) -m pip install -q -r requirements-dev.txt

probar:  ## Linter y pruebas
	$(PY) -m ruff check . && $(PY) -m pytest

entrenar:  ## Reentrena y regenera models/ y reports/figuras (unos 3 minutos)
	$(PY) -m vuelos.entrenar --intentos 20

etl:  ## Carga el catálogo en la base de DATABASE_URL (por omisión, SQLite local)
	$(PY) -m vuelos.etl

cuadernos:  ## Ejecuta los cuadernos de principio a fin
	cd notebooks && ../$(PY) -m jupyter nbconvert --to notebook --execute --inplace *.ipynb

articulo:  ## Genera reports/articulo.pdf desde reports/articulo.html (requiere Chrome o Chromium)
	$(PY) reports/generar_pdf.py

arriba:  ## Levanta todo el sistema y espera a que esté sano
	docker compose up --build -d --wait

abajo:  ## Apaga el sistema (conserva los datos de la base)
	docker compose down
