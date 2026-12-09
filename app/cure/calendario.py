"""Stagioni: funzioni pure, senza database.

Usate dal motore delle cure e dalle API (per mostrare la stagione in corso e il clima di casa).
"""

from datetime import date
from enum import Enum


class Stagione(str, Enum):
    PRIMAVERA = "primavera"
    ESTATE = "estate"
    AUTUNNO = "autunno"
    INVERNO = "inverno"


def stagione(giorno: date) -> Stagione:
    """Stagione "botanica" semplificata per l'emisfero nord, a mesi interi.

    Per le piante d'appartamento conta il ciclo di luce e di crescita più del calendario
    astronomico: marzo-maggio ripresa vegetativa, giugno-agosto crescita piena,
    settembre-novembre rallentamento, dicembre-febbraio riposo.
    """
    mese = giorno.month
    if mese in (3, 4, 5):
        return Stagione.PRIMAVERA
    if mese in (6, 7, 8):
        return Stagione.ESTATE
    if mese in (9, 10, 11):
        return Stagione.AUTUNNO
    return Stagione.INVERNO


# Clima tipico di una casa italiana, usato finché la persona non inserisce i suoi valori:
# (temperatura media in °C, umidità relativa in %)
CLIMA_PREDEFINITO: dict[Stagione, tuple[float, int]] = {
    Stagione.INVERNO: (20.0, 40),
    Stagione.PRIMAVERA: (21.0, 50),
    Stagione.ESTATE: (26.0, 55),
    Stagione.AUTUNNO: (20.0, 50),
}
