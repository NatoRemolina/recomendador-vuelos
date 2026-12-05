# Vuelos Colombia → Estados Unidos

Tablas derivadas de búsquedas hechas el 5 de diciembre de 2026 en Google Flights a través de SerpApi: solo ida, clase económica, un adulto, precios en dólares (USD).

- **Rutas:** Medellín (MDE), Bogotá (BOG), Cali (CLO) y Cartagena (CTG) hacia Miami (MIA), Fort Lauderdale (FLL), Orlando (MCO) y Nueva York (JFK): 16 rutas.
- **Fechas de vuelo:** 12 y 26 de diciembre de 2026, 19 y 20 de enero y 18 de febrero de 2027 (7, 21, 45, 46 y 75 días de anticipación).
- **Qué se versiona:** solo estas tablas. Las respuestas completas del buscador, sus enlaces de reserva y la clave del servicio no están en el repositorio.
- **Cómo se regeneran:** `make colombia-recolectar FECHA=AAAA-MM-DD` (requiere la clave del buscador) y luego `make colombia-tablas`.

| Archivo | Filas | Contenido |
|---|---|---|
| `opciones.csv` | 633 | Una fila por opción de vuelo: ruta, fecha de vuelo y de consulta, aerolínea, números de vuelo, franja de salida y de llegada, escalas, aeropuertos de conexión, duración, días de anticipación y precio |
| `historial.csv` | 3 982 | Precio más bajo de cada ruta y fecha de vuelo, día a día, durante unos 60 días antes de la consulta |
| `resumen.csv` | 65 | Por consulta: precio más bajo, nivel (`low`, `typical` o `high`: bajo, típico o alto) y rango típico de la ruta |
| `demanda.csv` | 3 131 | Pasajeros por ruta, año, mes y aerolínea, de enero de 2023 a septiembre de 2026. Otra fuente y otra licencia: ver abajo |

**Límite que hay que tener presente:** son cinco fechas de vuelo, así que la anticipación y la temporada están mezcladas. El 26 de diciembre es temporada alta y cuesta más por la fecha, no solo por faltar 21 días.

## Pasajeros por ruta y aerolínea (`demanda.csv`)

No viene del buscador. Es una tabla derivada de *Transporte Aéreo Comercial – Tráfico Origen-Destino (Colombia)*, de la Unidad Administrativa Especial de Aeronáutica Civil, publicada en [Datos Abiertos Colombia](https://www.datos.gov.co/Transporte/Transporte-A-reo-Comercial-Tr-fico-Origen-Destino-/gb6w-ynu4) con licencia [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.es). Esta tabla se comparte con la misma licencia.

- **Qué se cambió frente a la fuente:** solo las 16 rutas, solo vuelos regulares con pasajeros, desde 2023; se sumó por ruta, mes y aerolínea, y la sigla de cada empresa se pasó a su nombre comercial (las filiales de Avianca van como Avianca y las dos razones sociales de LATAM, como LATAM).
- **Qué cuenta:** los pasajeros que cada aerolínea reportó entre ese origen y ese destino. Aparecen aerolíneas sin vuelo directo en la ruta, como Copa, que conecta en Panamá: la cifra incluye a quienes conectan con la misma aerolínea.
- **Para qué se usa:** la temporada de cada mes (pasajeros del mes frente al promedio de su año, en los años completos) y las aerolíneas que compiten (al menos 5 % de los pasajeros de los últimos 12 meses). No trae precios.
- **Cómo se actualiza:** `make colombia-demanda`. No requiere clave. La fuente se publica cada trimestre.
