# Datos de origen

## `Clean_Dataset.csv`
- **Qué es:** 300 153 opciones de vuelo nacional en India publicadas en el sitio de reservas Ease My Trip. Se recogieron durante 50 días, del 11 de febrero al 31 de marzo de 2022, entre las seis ciudades con más tráfico (Delhi, Mumbai, Bangalore, Kolkata, Hyderabad y Chennai).
- **Autor y fuente:** Shubham Bathwal, *Flight Price Prediction*, Kaggle: <https://www.kaggle.com/datasets/shubhambathwal/flight-price-prediction>.
- **Licencia:** [CC0 1.0, dominio público](https://creativecommons.org/publicdomain/zero/1.0/).
- **Copia usada:** el mismo archivo publicado en <https://github.com/MahishaG/Flight-Price-Prediction> (sin la columna de índice de la versión de Kaggle). Descargado el 4 de diciembre de 2026.
- **Huella SHA-256:** `480a7bfcbd380b7ae13a7ab5f13f7e175b5574338a037d7be54b32a8665c3e84` (22,9 MB). La prueba `tests/test_datos.py` la comprueba.

| Columna original | Columna en el proyecto | Significado |
|---|---|---|
| `airline` | `aerolinea` | Aerolínea (6) |
| `flight` | `vuelo` | Código del vuelo; se usa para agrupar en la validación |
| `source_city` | `origen` | Ciudad de salida (6) |
| `departure_time` | `salida` | Franja horaria de salida (6) |
| `stops` | `escalas` | 0, 1 o 2 o más |
| `arrival_time` | `llegada` | Franja horaria de llegada (6) |
| `destination_city` | `destino` | Ciudad de llegada (6) |
| `class` | `clase` | Económica o ejecutiva |
| `duration` | `duracion_h` | Duración total en horas |
| `days_left` | `dias_anticipacion` | Días entre la consulta y el vuelo (1 a 49) |
| `price` | `precio` | Precio del tiquete en rupias indias (INR); variable objetivo |

Cada fila es una opción vista en una consulta: el mismo vuelo aparece varias veces con distinta anticipación.
