PY := .venv/bin/python
export PYTHONPATH := src

.PHONY: entorno probar entrenar etl cuadernos articulo arriba abajo colombia-recolectar colombia-entrenar colombia-demanda colombia-tablas

entorno:  ## Crea .venv con Python 3.12 e instala lo necesario para desarrollar y entrenar
	python3.12 -m venv .venv && $(PY) -m pip install -q --upgrade pip && $(PY) -m pip install -q -r requirements-dev.txt

probar:  ## Linter y pruebas
	$(PY) -m ruff check . && $(PY) -m pytest

entrenar:  ## Reentrena y regenera models/ y reports/figuras (unos 3 minutos)
	$(PY) -m vuelos.entrenar --intentos 20

etl:  ## Carga el catálogo en la base de DATABASE_URL (por omisión, SQLite local)
	$(PY) -m vuelos.etl

cuadernos:  ## Ejecuta los cuadernos de principio a fin con el entorno del proyecto
	$(PY) -m ipykernel install --sys-prefix --name vuelos --display-name "Python (vuelos)" > /dev/null
	cd notebooks && PATH="$(CURDIR)/.venv/bin:$$PATH" jupyter nbconvert --to notebook --execute --inplace \
		--ExecutePreprocessor.kernel_name=vuelos --ExecutePreprocessor.timeout=600 *.ipynb

articulo:  ## Genera reports/articulo.pdf y reports/presentacion.pdf (requiere Chrome o Chromium)
	$(PY) reports/generar_pdf.py

arriba:  ## Levanta todo el sistema y espera a que esté sano
	docker compose up --build -d --wait

abajo:  ## Apaga el sistema (conserva los datos de la base)
	docker compose down

colombia-recolectar:  ## Busca en vivo las 16 rutas Colombia → EE. UU. para FECHA=AAAA-MM-DD (requiere SERPAPI_KEY)
	$(PY) -m vuelos.colombia.recolectar --fecha $(FECHA)

colombia-tablas:  ## Regenera las tablas versionadas de datalake/raw/colombia-eeuu/ con lo que haya recogido el buscador
	$(PY) -m vuelos.colombia.datos

colombia-entrenar:  ## Recalibra el modelo de Colombia con las tablas versionadas (antes, make colombia-tablas)
	$(PY) -m vuelos.colombia.entrenar

colombia-demanda:  ## Actualiza los pasajeros por ruta y aerolínea desde datos.gov.co (Aeronáutica Civil, sin clave)
	$(PY) -m vuelos.colombia.demanda
