"""Cupo diario de búsquedas en vivo: se reserva antes de pagar la búsqueda, en un solo paso atómico.

Una fila por día con las búsquedas ya reservadas. La reserva es un UPDATE condicionado (`usadas < tope`), así que
dos peticiones simultáneas no pueden pasar las dos del tope: PostgreSQL vuelve a evaluar la condición sobre la
fila bloqueada y SQLite serializa las escrituras. Cuenta toda búsqueda pagada, también la que falla o no trae
opciones.
"""

from datetime import date

from sqlalchemy import Engine, insert, update
from sqlalchemy.exc import IntegrityError

from vuelos import db


def reservar(motor: Engine, dia: date, tope: int) -> int | None:
    """Reserva una búsqueda del día y devuelve cuántas van con ella; None si el tope ya se alcanzó."""
    t = db.cupo_en_vivo
    try:
        with motor.begin() as conn:
            conn.execute(insert(t).values(dia=dia, usadas=0))
    except IntegrityError:
        pass  # la fila del día ya existe
    with motor.begin() as conn:
        return conn.execute(
            update(t).where(t.c.dia == dia, t.c.usadas < tope).values(usadas=t.c.usadas + 1).returning(t.c.usadas)
        ).scalar_one_or_none()
