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
    "Estima cuánto debería costar un vuelo nacional en India, aconseja cuándo comprar y señala las ofertas. "
    "Datos: 300 153 opciones de Ease My Trip (feb–mar 2022, licencia CC0). Precios en rupias (INR)."
)
salud = pedir("GET", "/health")
if salud and not salud["modelo"]:
    st.warning("La API no tiene modelo cargado: ejecuta `make entrenar` y reinicia la API.")

precio_tab, ofertas_tab, tablero_tab = st.tabs(["Precio justo", "Ofertas", "Tablero"])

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
                st.write(f"**{r['total_opciones']}** opciones en el catálogo; estas son las 10 más baratas "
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

with tablero_tab:
    st.subheader("Recomendaciones")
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
        st.subheader("Datos")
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
        st.subheader("Modelo")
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
