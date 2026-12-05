FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src VUELOS_RAIZ=/app
WORKDIR /app
COPY services/etl/requirements.txt .
RUN pip install -r requirements.txt
RUN useradd --create-home --uid 1000 app && mkdir -p datalake/processed && chown app:app datalake/processed
COPY --chown=app:app src/ src/
COPY --chown=app:app datalake/raw/ datalake/raw/
COPY --chown=app:app models/ficha.json models/precio_esperado.parquet models/
USER app
CMD ["python", "-m", "vuelos.etl"]
