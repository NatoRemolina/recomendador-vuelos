from sqlalchemy import create_engine, func, select

from vuelos import db, etl


def test_carga_idempotente(tmp_path, catalogo):
    m = create_engine(f"sqlite:///{tmp_path / 'x.db'}")
    df = catalogo.assign(precio_esperado=catalogo["precio"] * 1.1, descuento=-0.1)
    assert etl.cargar(m, df) == "cargado"
    assert etl.cargar(m, df) == "igual"
    with m.connect() as conn:
        assert conn.execute(select(func.count()).select_from(db.vuelos)).scalar_one() == len(df)
    assert etl.cargar(m, df.assign(precio_esperado=df["precio"] * 1.2)) == "cargado"


def test_ficha_se_registra_una_vez(tmp_path, dir_modelos):
    m = create_engine(f"sqlite:///{tmp_path / 'y.db'}")
    assert etl.registrar_ficha(m, dir_modelos) == "registrada"
    assert etl.registrar_ficha(m, dir_modelos) == "igual"
    assert etl.registrar_ficha(m, tmp_path) == "sin ficha"


def test_preparar_une_el_precio_esperado(dir_modelos):
    df = etl.preparar(dir_modelos=dir_modelos, salida=None)
    assert len(df) == 300153
    con_estimacion = df.dropna(subset=["precio_esperado"])
    assert len(con_estimacion) > 0
    fila = con_estimacion.iloc[0]
    assert abs(fila["descuento"] - (1 - fila["precio"] / fila["precio_esperado"])) < 1e-3


def test_el_etl_no_necesita_las_librerias_del_modelo():
    """La imagen del ETL no instala scikit-learn ni xgboost: importar el ETL no debe arrastrarlas."""
    import subprocess
    import sys

    codigo = "import sys, vuelos.etl; print(sorted(m for m in ('sklearn', 'xgboost') if m in sys.modules))"
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True)
    assert salida.stdout.strip() == "[]"
