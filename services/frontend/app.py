"""Interfaz: precio justo de un vuelo, ofertas y tablero. Solo habla con la API."""

import os

import altair as alt
import httpx
import pandas as pd
import streamlit as st

API = os.environ.get("API_URL", "http://localhost:8000")
AZUL, GRIS = "#1A73E8", "#9AA0A6"
AEROLINEAS = ["Vistara", "Air India", "Indigo", "GO FIRST", "AirAsia", "SpiceJet"]
CIUDADES = ["Delhi", "Mumbai", "Bangalore", "Kolkata", "Hyderabad", "Chennai"]
FRANJAS = ["madrugada", "mañana", "tarde", "atardecer", "noche", "trasnoche"]
CLASES = {"Económica": "economica", "Ejecutiva": "ejecutiva"}
ESCALAS = {"Directo": 0, "1 escala": 1, "2 o más": 2}
NOMBRES_METODO = {
    "linea_base": "Línea base",
    "lineal": "Ridge",
    "bosque": "Random Forest",
    "xgboost": "XGBoost",
    "xgboost_optuna": "XGBoost + Optuna",
}

st.set_page_config(page_title="Precio justo de vuelos", page_icon="✈️", layout="wide")


def pedir(metodo: str, ruta: str, **kwargs):
    try:
        r = httpx.request(metodo, f"{API}{ruta}", timeout=30, **kwargs)
    except httpx.HTTPError:
        st.error("No se pudo conectar con la API. Revisa que el servicio `api` esté arriba.")
        st.stop()
    if r.status_code >= 400:
        detalle = r.json().get("detail") if r.headers.get("content-type", "").startswith("application/json") else r.text
        st.warning(f"La API respondió {r.status_code}: {detalle}")
        return None
    return r.json()


@st.cache_data(ttl=30)
def resumen():
    return pedir("GET", "/datos/resumen")


@st.cache_data(ttl=30)
def metricas():
    return pedir("GET", "/metricas")


@st.cache_data(ttl=30)
def recomendaciones(clase: str):
    return pedir("GET", "/recomendaciones/resumen", params={"clase": clase, "top": 10})


def porcentaje(valor: float) -> str:
    return f"{valor:.1%}".replace(".", ",")


def rupias(valor) -> str:
    return f"₹ {valor:,.0f}".replace(",", ".")


st.title("Precio justo de vuelos")
st.caption(
    "Estima cuánto debería costar un vuelo, señala las ofertas y aconseja cuándo comprar. "
    "Foco: rutas de Colombia a Estados Unidos, con precios reales en dólares. "
    "El método se validó antes con 300 153 vuelos de India (Ease My Trip, 2022, licencia CC0, en rupias)."
)
salud = pedir("GET", "/health")
if salud and not salud["modelo"]:
    st.warning("La API no tiene modelo cargado: ejecuta `make entrenar` y reinicia la API.")

colombia_tab, precio_tab, ofertas_tab, tablero_tab = st.tabs(
    ["Colombia → EE. UU.", "Precio justo (India)", "Ofertas (India)", "Tablero del método"]
)

with precio_tab:
    with st.form("precio"):
        c1, c2, c3 = st.columns(3)
        origen = c1.selectbox("Origen", CIUDADES, index=0)
        destino = c2.selectbox("Destino", CIUDADES, index=1)
        aerolinea = c3.selectbox("Aerolínea", AEROLINEAS)
        c4, c5, c6 = st.columns(3)
        clase = c4.radio("Clase", list(CLASES), horizontal=True)
        escalas = c5.radio("Escalas", list(ESCALAS), horizontal=True)
        duracion = c6.number_input("Duración total (horas)", min_value=0.5, max_value=50.0, value=2.25, step=0.25)
        c7, c8, c9 = st.columns(3)
        salida = c7.selectbox("Sale en la", FRANJAS, index=1)
        llegada = c8.selectbox("Llega en la", FRANJAS, index=2)
        dias = c9.slider("Días de anticipación", 1, 49, 15)
        enviar = st.form_submit_button("Estimar precio", type="primary")
    if enviar:
        if origen == destino:
            st.error("El origen y el destino deben ser distintos.")
        else:
            perfil = {
                "aerolinea": aerolinea, "origen": origen, "destino": destino, "salida": salida,
                "llegada": llegada, "escalas": ESCALAS[escalas], "clase": CLASES[clase], "duracion_h": duracion,
            }
            p = pedir("POST", "/predict", json={**perfil, "dias_anticipacion": dias})
            curva = pedir("POST", "/predict/curva", json={**perfil, "dias_actuales": dias})
            if p and curva:
                a, b = st.columns([1, 2])
                a.metric("Precio esperado", rupias(p["precio_esperado"]))
                a.write(f"Rango probable (80 %): **{rupias(p['intervalo_80'][0])}** a "
                        f"**{rupias(p['intervalo_80'][1])}**")
                a.info(curva["consejo"])
                a.caption(f"Modelo {p['version_modelo']} · predicción #{p['prediccion_id']}")
                puntos = pd.DataFrame(curva["puntos"])
                linea = alt.Chart(puntos).mark_line(color=AZUL, strokeWidth=2).encode(
                    x=alt.X("dias_anticipacion:Q", title="Días de anticipación", scale=alt.Scale(reverse=True)),
                    y=alt.Y("precio_esperado:Q", title="Precio esperado (INR)"),
                    tooltip=["dias_anticipacion", "precio_esperado"],
                )
                hoy = alt.Chart(pd.DataFrame({"d": [dias]})).mark_rule(color=GRIS, strokeDash=[4, 4]).encode(x="d:Q")
                b.altair_chart((linea + hoy).properties(height=300, title="Si compras más cerca de la fecha"),
                               use_container_width=True)

with ofertas_tab:
    with st.form("ofertas"):
        c1, c2, c3, c4 = st.columns(4)
        o_origen = c1.selectbox("Origen", CIUDADES, index=0, key="o_origen")
        o_destino = c2.selectbox("Destino", CIUDADES, index=1, key="o_destino")
        o_clase = c3.radio("Clase", list(CLASES), horizontal=True, key="o_clase")
        o_dias = c4.slider("Días de anticipación", 1, 49, 15, key="o_dias")
        buscar = st.form_submit_button("Buscar ofertas", type="primary")
    if buscar:
        if o_origen == o_destino:
            st.error("El origen y el destino deben ser distintos.")
        else:
            r = pedir("POST", "/recomendar", json={"origen": o_origen, "destino": o_destino,
                                                   "clase": CLASES[o_clase], "dias_anticipacion": o_dias, "top": 10})
            if r:
                if r["aviso"]:
                    st.info(r["aviso"])
                mostradas = len(r["opciones"])
                cuales = "esta es la más barata" if mostradas == 1 else f"estas son las {mostradas} más baratas"
                st.write(f"**{r['total_opciones']}** opciones en el catálogo; {cuales} "
                         "frente a lo que el modelo espera para un vuelo con sus características.")
                tabla = pd.DataFrame(r["opciones"])
                if not tabla.empty:
                    tabla["descuento"] = (tabla["descuento"] * 100).round(1)
                    vista = tabla[["posicion", "aerolinea", "vuelo", "salida", "llegada", "escalas", "duracion_h",
                                   "precio", "precio_esperado", "descuento", "etiqueta"]]
                    st.dataframe(vista.rename(columns={
                        "posicion": "#", "aerolinea": "Aerolínea", "vuelo": "Vuelo", "salida": "Sale",
                        "llegada": "Llega", "escalas": "Escalas", "duracion_h": "Horas", "precio": "Precio",
                        "precio_esperado": "Esperado", "descuento": "Descuento %", "etiqueta": "Etiqueta"}),
                        hide_index=True, use_container_width=True)
                    tabla["opcion"] = tabla["posicion"].astype(str) + ". " + tabla["vuelo"]
                    largo = tabla.melt(id_vars=["opcion"], value_vars=["precio", "precio_esperado"],
                                       var_name="tipo", value_name="inr")
                    largo["tipo"] = largo["tipo"].map({"precio": "Precio", "precio_esperado": "Esperado"})
                    grafica = alt.Chart(largo).mark_bar().encode(
                        y=alt.Y("opcion:N", sort=None, title=None),
                        x=alt.X("inr:Q", title="INR"),
                        yOffset="tipo:N",
                        color=alt.Color("tipo:N", scale=alt.Scale(domain=["Precio", "Esperado"], range=[AZUL, GRIS]),
                                        title=None),
                        tooltip=["opcion", "tipo", "inr"],
                    ).properties(height=40 * len(tabla) + 40)
                    st.altair_chart(grafica, use_container_width=True)
                st.caption("El precio esperado de cada opción viene de un modelo que nunca vio ese vuelo.")

ORIGENES_CO = {"MDE": "Medellín", "BOG": "Bogotá", "CLO": "Cali", "CTG": "Cartagena"}
DESTINOS_US = {"MIA": "Miami", "FLL": "Fort Lauderdale", "MCO": "Orlando", "JFK": "Nueva York"}
NIVELES = {"low": "bajo", "typical": "típico", "high": "alto"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
MESES_CORTOS = [m[:3] for m in MESES]


def vacio(valor) -> bool:
    """La API manda null; pandas lo vuelve NaN. Las dos cosas son «sin dato»."""
    return valor is None or bool(pd.isna(valor))


def dolares(valor) -> str:
    return "—" if vacio(valor) else f"US$ {valor:,.0f}".replace(",", ".")


def tabla_modelo_colombia(ficha: dict) -> pd.DataFrame:
    """Una fila por método con su error, su intervalo y su reducción frente a la línea base, como en el README."""
    filas = []
    for nombre, r in ficha["metodos"].items():
        mae, bajo, alto = r["mae_ic95"]
        red = r.get("reduccion_vs_base_ic95")
        filas.append({
            "Método": NOMBRES_METODO.get(nombre, nombre),
            "Error medio (US$)": f"{mae:.0f} [{bajo:.0f}; {alto:.0f}]",
            "MAPE": f"{r['fuera_de_pliegue']['mape']:.1f} %".replace(".", ","),
            "Reducción frente a la línea base": (f"{red[0]:.0%} [{red[1] * 100:.0f}; {red[2] * 100:.0f}]"
                                                 .replace("%", " %") if red else "—"),
            "Servido": "Sí" if nombre == ficha["modelo_servido"] else "",
        })
    return pd.DataFrame(filas)


def grafico_modelo_colombia(ficha: dict):
    filas = [{"Método": NOMBRES_METODO.get(n, n), "grupo": "Línea base" if n == "linea_base" else "Modelo",
              "MAE": r["mae_ic95"][0], "bajo": r["mae_ic95"][1], "alto": r["mae_ic95"][2]}
             for n, r in ficha["metodos"].items()]
    datos = pd.DataFrame(filas)
    eje = "Error absoluto medio en validación cruzada (US$), con IC 95 %"
    barras = alt.Chart(datos).mark_bar().encode(
        y=alt.Y("Método:N", sort=None, title=None),
        x=alt.X("MAE:Q", title=eje),
        color=alt.Color("grupo:N", scale=alt.Scale(domain=["Línea base", "Modelo"], range=[GRIS, AZUL]),
                        title=None),
    )
    bigotes = alt.Chart(datos).mark_errorbar().encode(y=alt.Y("Método:N", sort=None), x=alt.X("bajo:Q", title=eje),
                                                      x2="alto:Q")
    return (barras + bigotes).properties(height=200)


with colombia_tab:
    st.markdown("Rutas de la empresa desde **Medellín, Bogotá, Cali y Cartagena** hacia **Miami, Fort Lauderdale, "
                "Orlando y Nueva York**, con precios reales del buscador de vuelos en dólares, "
                "solo ida y clase económica.")
    inicio_co = pedir("GET", "/colombia/rutas") or {}
    fechas_co = inicio_co.get("fechas", [])
    fecha_co = None
    if fechas_co:
        fecha_co = st.selectbox("Fecha de vuelo", fechas_co, index=fechas_co.index(inicio_co["fecha_vuelo"]),
                                key="co_fecha", format_func=lambda f: pd.Timestamp(f).strftime("%d/%m/%Y"))
    rutas_co = pedir("GET", "/colombia/rutas", params={"fecha_vuelo": fecha_co} if fecha_co else None)
    modelo_co = pedir("GET", "/colombia/modelo")
    if rutas_co and not any(r["opciones"] for r in rutas_co["rutas"]):
        st.info("Todavía no hay datos de estas rutas. Se recogen con `make colombia-recolectar FECHA=AAAA-MM-DD` "
                "(requiere la clave del buscador) o con la búsqueda en vivo de abajo.")
    elif rutas_co:
        mapa = pd.DataFrame(rutas_co["rutas"])
        mapa["ruta"] = mapa["origen_nombre"] + " → " + mapa["destino_nombre"]
        base = alt.Chart(mapa).encode(
            x=alt.X("destino_nombre:N", title=None, sort=list(DESTINOS_US.values()),
                    axis=alt.Axis(labelAngle=0, orient="top")),
            y=alt.Y("origen_nombre:N", title=None, sort=list(ORIGENES_CO.values())),
        )
        celdas = base.mark_rect().encode(
            color=alt.Color("precio_mas_bajo:Q", title="US$", scale=alt.Scale(scheme="blues"),
                            legend=alt.Legend(format="$,.0f")),
            tooltip=[alt.Tooltip("ruta:N", title="Ruta"),
                     alt.Tooltip("precio_mas_bajo:Q", title="Más bajo (US$)", format=",.0f"),
                     alt.Tooltip("tipico_min:Q", title="Típico desde (US$)", format=",.0f"),
                     alt.Tooltip("tipico_max:Q", title="Típico hasta (US$)", format=",.0f"),
                     alt.Tooltip("opciones:Q", title="Opciones"),
                     alt.Tooltip("consultado:N", title="Consultado")],
        )
        texto = base.transform_filter("isValid(datum.precio_mas_bajo)").mark_text(fontSize=13).encode(
            text=alt.Text("precio_mas_bajo:Q", format="$,.0f"),
            color=alt.condition("datum.precio_mas_bajo > 450", alt.value("white"), alt.value("#1d1d1f")),
        )
        st.altair_chart((celdas + texto).properties(height=220, title="Precio más bajo por ruta para esa fecha (US$)"),
                        use_container_width=True)

        c1, c2 = st.columns(2)
        origen_co = c1.selectbox("Origen", list(ORIGENES_CO), format_func=ORIGENES_CO.get, key="co_origen")
        destino_co = c2.selectbox("Destino", list(DESTINOS_US), format_func=DESTINOS_US.get, key="co_destino")
        fila = mapa[(mapa["origen"] == origen_co) & (mapa["destino"] == destino_co)].iloc[0]
        fecha_txt = pd.Timestamp(rutas_co["fecha_vuelo"]).strftime("%d/%m/%Y")
        con_datos = bool(fila["opciones"])
        con_rango = not vacio(fila["tipico_min"]) and not vacio(fila["tipico_max"])
        if con_datos:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Más bajo en la consulta", dolares(fila["precio_mas_bajo"]))
            m2.metric("Rango típico (US$)", f"{fila['tipico_min']:.0f}–{fila['tipico_max']:.0f}" if con_rango else "—")
            m3.metric("Nivel de precio", NIVELES.get(fila["nivel"], "—"))
            m4.metric("Consultado", "—" if vacio(fila["consultado"]) else fila["consultado"])
            st.caption(f"Vuelo del {fecha_txt}, solo ida, clase económica.")
        else:
            con_precio = mapa[mapa["opciones"] > 0]["ruta"].tolist()
            st.info(f"No hay datos de {fila['ruta']} para el vuelo del {fecha_txt}. "
                    + (f"Esa fecha solo tiene {', '.join(con_precio)}; elige otra fecha para ver esta ruta."
                       if con_precio else "Elige otra fecha."))

        dem = pedir("GET", "/colombia/demanda", params={"origen": origen_co, "destino": destino_co,
                                                        "fecha_vuelo": rutas_co["fecha_vuelo"]})
        if dem and dem["disponible"]:
            st.markdown("**Temporada y competencia de la ruta**")
            d1, d2, d3 = st.columns(3)
            if dem["temporada"]:
                d1.metric(f"Temporada en {MESES[dem['mes_vuelo'] - 1]}", dem["temporada"].capitalize(),
                          f"{dem['indice'] - 1:+.0%} pasajeros frente al mes promedio", delta_color="off")
            else:
                d1.metric("Temporada", "—", "Sin un año completo de datos", delta_color="off")
            d2.metric("Aerolíneas que compiten", dem["competidoras"])
            d3.metric("Pasajeros al mes", f"{dem['pasajeros_ultimo_anio'] / 12:,.0f}".replace(",", "."))
            g1, g2 = st.columns([3, 2])
            if dem["meses"]:
                meses_df = pd.DataFrame(dem["meses"])
                meses_df["nombre"] = [MESES_CORTOS[m - 1] for m in meses_df["mes"]]
                meses_df["variacion"] = meses_df["indice"] - 1
                meses_df["grupo"] = ["Mes del vuelo" if m == dem["mes_vuelo"] else "Otros meses"
                                     for m in meses_df["mes"]]
                barras_d = alt.Chart(meses_df).mark_bar().encode(
                    x=alt.X("nombre:N", sort=MESES_CORTOS, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("variacion:Q", title="Frente al mes promedio", axis=alt.Axis(format=".0%")),
                    color=alt.Color("grupo:N", legend=None,
                                    scale=alt.Scale(domain=["Mes del vuelo", "Otros meses"], range=[AZUL, GRIS])),
                    tooltip=[alt.Tooltip("nombre:N", title="Mes"),
                             alt.Tooltip("pasajeros:Q", title="Pasajeros (promedio)", format=",.0f"),
                             alt.Tooltip("variacion:Q", title="Frente al mes promedio", format="+.0%"),
                             alt.Tooltip("temporada:N", title="Temporada")],
                )
                titulo_d = "Temporada de la ruta (en azul, el mes del vuelo)"
                g1.altair_chart(barras_d.properties(height=250, title=titulo_d), use_container_width=True)
            aero_df = pd.DataFrame([a for a in dem["aerolineas"] if a["participacion"] >= 0.01])
            if not aero_df.empty:
                barras_a = alt.Chart(aero_df).mark_bar(color=AZUL).encode(
                    y=alt.Y("aerolinea:N", sort="-x", title=None),
                    x=alt.X("participacion:Q", title="Parte de los pasajeros", axis=alt.Axis(format=".0%")),
                    tooltip=[alt.Tooltip("aerolinea:N", title="Aerolínea"),
                             alt.Tooltip("pasajeros:Q", title="Pasajeros en 12 meses", format=",.0f"),
                             alt.Tooltip("participacion:Q", title="Parte", format=".1%")],
                )
                g2.altair_chart(barras_a.properties(height=250, title="Quién lleva a los pasajeros"),
                                use_container_width=True)
            anio_d, mes_d = dem["hasta"].split("-")
            anios_d = [str(a) for a in dem["anios_base"]]
            base_d = (f"en {' y '.join(filter(None, [', '.join(anios_d[:-1]), anios_d[-1]]))}" if anios_d
                      else "cuando haya un año completo")
            st.caption(
                f"Pasajeros de vuelos regulares reportados a la Aeronáutica Civil, hasta {MESES[int(mes_d) - 1]} de "
                f"{anio_d}. La temporada compara cada mes con el promedio de su año {base_d}: «alta» es 5 % o más "
                "por encima y «baja», 5 % o más por debajo. Compiten las aerolíneas con al menos 5 % de los "
                "pasajeros de los últimos 12 meses, también las que los llevan con conexión propia. Son pasajeros, "
                "no precios: ayudan a leer el precio, y el modelo todavía no los usa. "
                f"Fuente: [{dem['fuente']['nombre']}]({dem['fuente']['url']}), {dem['fuente']['licencia']}.")

        params_ruta = {"origen": origen_co, "destino": destino_co, "fecha_vuelo": rutas_co["fecha_vuelo"]}
        hist = pedir("GET", "/colombia/historial", params=params_ruta) if con_datos else None
        if hist and hist["puntos"]:
            puntos = pd.DataFrame(hist["puntos"])
            linea = alt.Chart(puntos).mark_line(color=AZUL, strokeWidth=2).encode(
                x=alt.X("dias_anticipacion:Q", title="Días antes del vuelo", scale=alt.Scale(reverse=True)),
                y=alt.Y("precio_minimo:Q", title="Precio más bajo (US$)", scale=alt.Scale(zero=False)),
                tooltip=["dia", "dias_anticipacion", "precio_minimo"],
            )
            grafico = linea
            if con_rango:
                banda = alt.Chart(pd.DataFrame({"a": [fila["tipico_min"]], "b": [fila["tipico_max"]]})).mark_rect(
                    color=GRIS, opacity=0.15).encode(y="a:Q", y2="b:Q")
                grafico = banda + linea
            st.altair_chart(grafico.properties(height=260, title="Cómo se movió el precio de esta ruta"),
                            use_container_width=True)
            st.caption("Historial del buscador: el precio más bajo de la ruta para esa fecha de vuelo, día a día."
                       + (" La franja gris es el rango típico." if con_rango else ""))

        ops = pedir("GET", "/colombia/opciones", params={**params_ruta, "top": 20}) if con_datos else None
        if ops and ops["opciones"]:
            tabla_co = pd.DataFrame(ops["opciones"])
            tabla_co["descuento"] = (tabla_co["descuento"] * 100).round(1)
            if tabla_co["precio_esperado"].notna().any():
                orden_co = "ordenadas por cuánto más baratas son de lo esperado para vuelos parecidos."
            else:
                orden_co = "ordenadas por precio: el modelo todavía no las ha estimado."
            st.markdown(f"**{ops['total']} opciones** de la última consulta, {orden_co}")
            st.dataframe(tabla_co[["posicion", "aerolinea", "vuelo", "conexiones", "salida", "llegada", "escalas",
                                   "duracion_h", "precio", "precio_esperado", "descuento", "etiqueta"]].rename(columns={
                "posicion": "#", "aerolinea": "Aerolínea", "vuelo": "Vuelos", "conexiones": "Conexión",
                "salida": "Sale", "llegada": "Llega", "escalas": "Escalas", "duracion_h": "Horas",
                "precio": "US$", "precio_esperado": "Esperado", "descuento": "Descuento %", "etiqueta": "Etiqueta"}),
                hide_index=True, use_container_width=True)

    if modelo_co and modelo_co["disponible"]:
        ficha_co = modelo_co["ficha"]
        st.subheader("¿Cuánto debería costar?")
        with st.form("precio_colombia"):
            p1, p2, p3, p4 = st.columns(4)
            pc_origen = p1.selectbox("Origen", list(ORIGENES_CO), format_func=ORIGENES_CO.get, key="pc_origen")
            pc_destino = p2.selectbox("Destino", list(DESTINOS_US), format_func=DESTINOS_US.get, key="pc_destino")
            aerolineas_co = ficha_co.get("aerolineas", ["Avianca"])
            pc_aerolinea = p3.selectbox(
                "Aerolínea", aerolineas_co, key="pc_aerolinea",
                index=aerolineas_co.index("Avianca") if "Avianca" in aerolineas_co else 0)
            pc_escalas = p4.radio("Escalas", list(ESCALAS), horizontal=True, key="pc_escalas")
            p5, p6, p7, p8 = st.columns(4)
            pc_salida = p5.selectbox("Sale en la", FRANJAS, index=1, key="pc_salida")
            pc_llegada = p6.selectbox("Llega en la", FRANJAS, index=2, key="pc_llegada")
            pc_duracion = p7.number_input("Duración total (horas)", min_value=1.0, max_value=60.0, value=4.0,
                                          step=0.25, key="pc_duracion")
            pc_dias = p8.slider("Días de anticipación", 7, 75, 30, key="pc_dias",
                                help="Los datos van de 7 a 75 días antes del vuelo: fuera de ese rango el modelo "
                                     "no tiene evidencia.")
            estimar_co = st.form_submit_button("Estimar precio en dólares", type="primary")
        if estimar_co:
            pred = pedir("POST", "/colombia/predict", json={
                "origen": pc_origen, "destino": pc_destino, "aerolinea": pc_aerolinea, "salida": pc_salida,
                "llegada": pc_llegada, "escalas": ESCALAS[pc_escalas], "duracion_h": pc_duracion,
                "dias_anticipacion": pc_dias})
            if pred:
                r1, r2 = st.columns([1, 2])
                r1.metric("Precio esperado", dolares(pred["precio_esperado"]))
                r2.write(f"Rango probable (80 %): **{dolares(pred['intervalo_80'][0])}** a "
                         f"**{dolares(pred['intervalo_80'][1])}**.")
                r2.caption(f"Modelo {pred['version_modelo']} ({NOMBRES_METODO.get(pred['modelo'], pred['modelo'])}) · "
                           f"predicción #{pred['prediccion_id']}")

        st.subheader("Modelo de estas rutas")
        st.altair_chart(grafico_modelo_colombia(ficha_co), use_container_width=True)
        base_mae = ficha_co["metodos"]["linea_base"]["mae_ic95"][0]
        mejor_co = ficha_co["metodos"][ficha_co["mejor"]]
        red = mejor_co.get("reduccion_vs_base_ic95", [0, 0, 0])
        st.caption(
            f"{ficha_co['datos']['opciones']} opciones de {ficha_co['datos']['rutas']} rutas y "
            f"{len(ficha_co['datos']['fechas_de_vuelo'])} fechas de vuelo. Validación cruzada de 5 pliegues agrupada "
            f"por tramos compartidos. La línea base se equivoca {base_mae:.0f} US$ y el mejor modelo "
            f"{mejor_co['mae_ic95'][0]:.0f} US$: {red[0]:.0%} menos (IC 95 %: {red[1]:.0%} a {red[2]:.0%}). "
            + ("Se sirve el modelo. " if ficha_co["supera_linea_base"] else
               "Todavía no la supera con claridad, así que se sirve la línea base. ")
            + "Con pocas fechas, la anticipación y la temporada están mezcladas: "
            "cada búsqueda nueva ayuda a separarlas."
        )

    st.subheader("Búsqueda en vivo")
    if rutas_co and not rutas_co["en_vivo"]:
        st.info("La búsqueda en vivo está apagada en este equipo: requiere la clave del buscador (`SERPAPI_KEY`) "
                "al levantar el sistema. El resto de la pestaña funciona con los datos ya recogidos.")
    else:
        with st.form("en_vivo"):
            e1, e2, e3 = st.columns(3)
            v_origen = e1.selectbox("Origen", list(ORIGENES_CO), format_func=ORIGENES_CO.get, key="v_origen")
            v_destino = e2.selectbox("Destino", list(DESTINOS_US), format_func=DESTINOS_US.get, key="v_destino")
            v_fecha = e3.date_input("Fecha de salida", value=pd.Timestamp.today().normalize() + pd.Timedelta(days=45))
            lanzar = st.form_submit_button("Buscar ahora", type="primary")
        if rutas_co:
            st.caption(f"Cada búsqueda consulta el buscador real, gasta una del cupo y queda guardada para "
                       f"recalibrar el modelo. Tope: {rutas_co['tope_dia']} por día.")
        if lanzar:
            with st.spinner("Consultando el buscador…"):
                vivo = pedir("POST", "/colombia/en-vivo", json={"origen": v_origen, "destino": v_destino,
                                                               "fecha": v_fecha.isoformat()})
            if vivo:
                st.success(f"{len(vivo['opciones'])} opciones · más bajo {dolares(vivo['precio_mas_bajo'])} · nivel "
                           f"{NIVELES.get(vivo['nivel'], '—')} · {vivo['nuevas_para_calibrar']} opciones nuevas "
                           f"guardadas para recalibrar · quedan {vivo['busquedas_restantes_hoy']} búsquedas hoy.")
                vivo_df = pd.DataFrame(vivo["opciones"])
                vivo_df["descuento"] = (vivo_df["descuento"] * 100).round(1)
                st.dataframe(vivo_df[["posicion", "aerolinea", "vuelo", "escalas", "duracion_h", "precio",
                                      "precio_esperado", "descuento", "etiqueta"]], hide_index=True,
                             use_container_width=True)

with tablero_tab:
    tablero_co = pedir("GET", "/colombia/modelo")
    if tablero_co and tablero_co["disponible"]:
        ficha_t = tablero_co["ficha"]
        st.subheader("Modelo de Colombia → EE. UU.")
        st.write(f"Servido: **{NOMBRES_METODO.get(ficha_t['modelo_servido'], ficha_t['modelo_servido'])}** · "
                 f"versión `{ficha_t['version']}` · entrenado el {ficha_t['entrenado'][:10]} con "
                 f"{ficha_t['datos']['opciones']} opciones de {ficha_t['datos']['rutas']} rutas. "
                 f"Validación: {ficha_t['validacion']}.")
        st.dataframe(tabla_modelo_colombia(ficha_t), hide_index=True, use_container_width=True)
        st.altair_chart(grafico_modelo_colombia(ficha_t), use_container_width=True)
        st.caption("Error absoluto medio en validación cruzada; entre corchetes, el intervalo del 95 % al remuestrear "
                   "grupos de vuelos. MAPE: error porcentual medio. Se sirve el método con menor error solo si su "
                   "reducción frente a la línea base tiene un intervalo por encima de cero; si no, la línea base.")

    st.subheader("Recomendaciones (India)")
    t_clase = st.radio("Clase", list(CLASES), horizontal=True, key="t_clase")
    rec = recomendaciones(CLASES[t_clase])
    if rec and rec["opciones"] == 0:
        st.info("Todavía no hay catálogo en la base: el servicio `etl` no ha terminado de cargarlo.")
    elif rec:
        rutas = pd.DataFrame(rec["por_ruta"])
        rutas["ruta"] = rutas["origen"] + " → " + rutas["destino"]
        sobre = rutas.dropna(subset=["sobreprecio_comprar_tarde"])
        top_ruta = rutas.sort_values("pct_ofertas", ascending=False).iloc[0]
        c1, c2, c3 = st.columns(3)
        c1.metric("Opciones que son oferta", porcentaje(rec["ofertas"] / rec["opciones"]),
                  help=f"Cuestan al menos {rec['umbral_oferta']:.0%} menos de lo que el modelo espera")
        c2.metric("Ruta con más ofertas", top_ruta["ruta"])
        c2.caption(f"{porcentaje(top_ruta['pct_ofertas'])} de sus opciones son oferta")
        if not sobre.empty:
            c3.metric("Comprar con 1 a 3 días cuesta", f"{sobre['sobreprecio_comprar_tarde'].median():.2f} veces más"
                      .replace(".", ","))
            c3.caption("que con 15 días o más (mediana de las rutas)")

        def calor(campo: str, titulo: str, esquema: str, formato: str, umbral: float):
            base = alt.Chart(rutas).encode(x=alt.X("destino:N", title="Destino"), y=alt.Y("origen:N", title="Origen"))
            celdas = base.mark_rect().encode(
                color=alt.Color(f"{campo}:Q", title=None, scale=alt.Scale(scheme=esquema),
                                legend=alt.Legend(format=formato)),
                tooltip=["ruta", "opciones", alt.Tooltip(f"{campo}:Q", format=formato)],
            )
            texto = base.mark_text(fontSize=11).encode(
                text=alt.Text(f"{campo}:Q", format=formato),
                color=alt.condition(f"datum.{campo} > {umbral}", alt.value("white"), alt.value("#1d1d1f")),
            )
            return (celdas + texto).properties(height=300, title=titulo)

        g1, g2 = st.columns(2)
        g1.altair_chart(calor("pct_ofertas", "Dónde hay más ofertas (% de opciones)", "blues", ".0%", 0.3),
                        use_container_width=True)
        if not sobre.empty:
            g2.altair_chart(
                calor("sobreprecio_comprar_tarde", "Cuántas veces más cuesta comprar con 1–3 días", "oranges",
                      ".1f", 2.8),
                use_container_width=True,
            )
        st.markdown("**Mayores ofertas del catálogo**: lo que más baja frente a lo esperado para vuelos parecidos.")
        mejores = pd.DataFrame(rec["mejores_ofertas"])
        if not mejores.empty:
            mejores["descuento"] = (mejores["descuento"] * 100).round(1)
            st.dataframe(mejores.drop(columns=["id"]).rename(columns={
                "ruta": "Ruta", "dias_anticipacion": "Días antes", "aerolinea": "Aerolínea", "vuelo": "Vuelo",
                "escalas": "Escalas", "duracion_h": "Horas", "precio": "Precio", "precio_esperado": "Esperado",
                "descuento": "Descuento %"}), hide_index=True, use_container_width=True)
        st.markdown("**Últimas recomendaciones pedidas**")
        if rec["ultimas"]:
            ultimas = pd.DataFrame(rec["ultimas"]).drop(columns=["id"])
            ultimas["creado"] = pd.to_datetime(ultimas["creado"], format="ISO8601").dt.strftime("%Y-%m-%d %H:%M")
            st.dataframe(ultimas.rename(columns={
                "creado": "Cuándo (UTC)", "ruta": "Ruta", "clase": "Clase", "dias_pedidos": "Días pedidos",
                "dias_usados": "Días usados", "opciones": "Opciones", "primera": "Primera recomendada"}),
                hide_index=True, use_container_width=True)
        else:
            st.info("Todavía nadie ha pedido ofertas: usa la pestaña Ofertas.")
        st.caption("El precio esperado de cada opción sale de un modelo que nunca vio ese vuelo (fuera de pliegue).")
    st.divider()
    res, met = resumen(), metricas()
    if res:
        st.subheader("Datos (India)")
        c1, c2, c3 = st.columns(3)
        c1.metric("Opciones de vuelo", f"{res['filas']:,}".replace(",", "."))
        c2.metric("Vuelos distintos", res["vuelos"])
        c3.metric("Ofertas (≥ 15 % bajo lo esperado)", f"{res['ofertas']:,}".replace(",", "."))
        if res["filas"] == 0:
            st.info("La base está vacía: el servicio `etl` todavía no ha cargado el catálogo.")
        else:
            anticipacion = pd.DataFrame(res["por_anticipacion"])
            anticipacion["clase"] = anticipacion["clase"].map({"economica": "Económica", "ejecutiva": "Ejecutiva"})
            g1 = alt.Chart(anticipacion).mark_line(color=AZUL).encode(
                x=alt.X("dias_anticipacion:Q", title="Días de anticipación"),
                y=alt.Y("precio_medio:Q", title="Precio medio (INR)"),
                facet=alt.Facet("clase:N", title=None, columns=2),
                tooltip=["clase", "dias_anticipacion", alt.Tooltip("precio_medio:Q", format=",.0f")],
            ).resolve_scale(y="independent").properties(height=220, width=380)
            st.altair_chart(g1)
            aerolineas = pd.DataFrame(res["por_aerolinea"])
            aerolineas = aerolineas[aerolineas["clase"] == "economica"]
            g2 = alt.Chart(aerolineas).mark_bar(color=AZUL).encode(
                x=alt.X("precio_medio:Q", title="Precio medio en clase económica (INR)"),
                y=alt.Y("aerolinea:N", sort="-x", title=None),
                tooltip=["aerolinea", alt.Tooltip("precio_medio:Q", format=",.0f"), "n"],
            ).properties(height=220)
            st.altair_chart(g2, use_container_width=True)
    if met and met.get("modelo") and "metodos" in met["modelo"]:
        ficha = met["modelo"]
        st.subheader("Modelo de India (validación del método)")
        st.write(f"Servido: **{ficha['titulo_servido']}** · versión `{ficha['version']}` · entrenado el "
                 f"{ficha['entrenado'][:10]}. {ficha['validacion']}.")
        filas = []
        for nombre, r in ficha["metodos"].items():
            mae, bajo, alto = r["prueba"]["mae_ic95"]
            filas.append({"Método": NOMBRES_METODO.get(nombre, nombre), "grupo": "Línea base" if nombre ==
                          "linea_base" else "Modelo", "MAE": mae, "bajo": bajo, "alto": alto,
                          "MAPE %": r["prueba"]["mape"], "R²": r["prueba"]["r2"],
                          "MAE CV": r["cv"]["mae"][0]})
        tabla = pd.DataFrame(filas)
        barras = alt.Chart(tabla).mark_bar().encode(
            y=alt.Y("Método:N", sort=None, title=None),
            x=alt.X("MAE:Q", title="Error absoluto medio en la prueba (INR)"),
            color=alt.Color("grupo:N", scale=alt.Scale(domain=["Línea base", "Modelo"], range=[GRIS, AZUL]),
                            title=None),
        )
        bigotes = alt.Chart(tabla).mark_errorbar().encode(
            y=alt.Y("Método:N", sort=None),
            x=alt.X("bajo:Q", title="Error absoluto medio en la prueba (INR)"),
            x2="alto:Q",
        )
        st.altair_chart((barras + bigotes).properties(height=220), use_container_width=True)
        st.dataframe(tabla.drop(columns=["grupo"]).round(3), hide_index=True, use_container_width=True)
        h = ficha["hipotesis"]
        red = h["h1"]["reduccion_ic95"]
        eco = h["h2"]["razon_mediana_por_clase"]["economica"]
        c1, c2 = st.columns(2)
        c1.success(f"**H1 · {'se sostiene' if h['h1']['se_sostiene'] else 'no se sostiene'}.** "
                   f"{h['h1']['enunciado']}: {red[0]:.0%} menos error (IC 95 %: {red[1]:.0%} a {red[2]:.0%}).")
        c2.success(f"**H2 · {'se sostiene' if h['h2']['se_sostiene'] else 'no se sostiene'}.** "
                   f"{h['h2']['enunciado']}: en económica cuesta {eco['mediana']:.2f} veces más "
                   f"(IC 95 %: {eco['ic95'][0]:.2f} a {eco['ic95'][1]:.2f}; {eco['vuelos']} vuelos).")
        c3, c4 = st.columns(2)
        shap = pd.DataFrame({"rasgo": list(ficha["shap_medio"]), "valor": list(ficha["shap_medio"].values())})
        c3.altair_chart(alt.Chart(shap).mark_bar(color=AZUL).encode(
            x=alt.X("valor:Q", title="|SHAP| medio (log-precio)"),
            y=alt.Y("rasgo:N", sort="-x", title=None, axis=alt.Axis(labelOverlap=False)),
        ).properties(height=240, title="Qué pesa en el precio"), use_container_width=True)
        curva = pd.DataFrame(ficha["curva_aprendizaje"])
        c4.altair_chart(alt.Chart(curva).mark_line(point=True, color=AZUL).encode(
            x=alt.X("filas:Q", scale=alt.Scale(type="log"), title="Filas de entrenamiento"),
            y=alt.Y("mae:Q", title="MAE en la prueba (INR)", scale=alt.Scale(zero=False)),
        ).properties(height=240, title="Curva de aprendizaje"), use_container_width=True)
    if met:
        st.subheader("Uso de la API")
        uso = met["predicciones"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Predicciones registradas", uso["total"])
        c2.metric("Tiempo mediano", f"{uso['ms_p50']:.0f} ms" if uso["ms_p50"] is not None else "—")
        c3.metric("Percentil 95", f"{uso['ms_p95']:.0f} ms" if uso["ms_p95"] is not None else "—")
        if uso["ultimas"]:
            ultimas = pd.DataFrame(uso["ultimas"])[["id", "creado", "tipo", "version_modelo", "ms", "resultado"]]
            ultimas["resultado"] = ultimas["resultado"].astype(str).str.slice(0, 90)
            st.dataframe(ultimas, hide_index=True, use_container_width=True)
        else:
            st.info("Todavía no hay predicciones: usa las pestañas Precio justo u Ofertas.")
