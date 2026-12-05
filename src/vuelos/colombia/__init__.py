"""Rutas de la empresa: Colombia → Estados Unidos, con datos del buscador en vivo."""

ORIGENES = {"MDE": "Medellín", "BOG": "Bogotá", "CLO": "Cali", "CTG": "Cartagena"}
DESTINOS = {"MIA": "Miami", "FLL": "Fort Lauderdale", "MCO": "Orlando", "JFK": "Nueva York"}
RUTAS = [(o, d) for o in ORIGENES for d in DESTINOS]
