# Vuelos Colombia → Estados Unidos

Tablas derivadas de búsquedas hechas el 5 de diciembre de 2026 en Google Flights a través de SerpApi: solo ida, clase económica, un adulto, precios en dólares (USD).

- **Rutas:** Medellín (MDE), Bogotá (BOG), Cali (CLO) y Cartagena (CTG) hacia Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO) y Nueva York (JFK): 16 rutas.
- **Fechas de vuelo:** 12 y 26 de diciembre de 2026, 19 y 20 de enero y 18 de febrero de 2027 (7, 21, 45, 46 y 75 días de anticipación).
- **Qué se versiona:** solo estas tablas. Las respuestas completas del buscador, sus enlaces de reserva y la clave del servicio no están en el repositorio.
- **Cómo se regeneran:** `make colombia-recolectar FECHA=AAAA-MM-DD` (requiere la clave del buscador) y luego `python -m vuelos.colombia.datos`.

| Archivo | Filas | Contenido |
|---|---|---|
| `opciones.csv` | 633 | Una fila por opción de vuelo: ruta, fecha de vuelo y de consulta, aerolínea, números de vuelo, franja de salida y de llegada, escalas, aeropuertos de conexión, duración, días de anticipación y precio |
| `historial.csv` | 3 982 | Precio más bajo de cada ruta y fecha de vuelo, día a día, durante unos 60 días antes de la consulta |
| `resumen.csv` | 65 | Por consulta: precio más bajo, nivel (bajo, típico o alto) y rango típico de la ruta |

**Límite que hay que tener presente:** son cinco fechas de vuelo, así que la anticipación y la temporada están mezcladas. El 26 de diciembre es temporada alta y cuesta más por la fecha, no solo por faltar 21 días.
