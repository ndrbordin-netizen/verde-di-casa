"""Stagioni e periodo di riscaldamento: funzioni pure, senza database.

Usate dal motore delle cure e dalle API (per mostrare "riscaldamento acceso").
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


def leggi_mese_giorno(testo: str) -> tuple[int, int]:
    """Converte "MM-GG" in (mese, giorno), con controllo di validità."""
    try:
        mese_str, giorno_str = testo.split("-")
        mese, giorno = int(mese_str), int(giorno_str)
        date(2024, mese, giorno)  # 2024 è bisestile: accetta anche il 29 febbraio
    except (ValueError, AttributeError) as errore:
        raise ValueError(f"Data non valida: {testo!r} (formato atteso MM-GG)") from errore
    return mese, giorno


def riscaldamento_acceso(giorno: date, inizio: str = "10-15", fine: str = "04-15") -> bool:
    """True se `giorno` cade nel periodo di riscaldamento (estremi inclusi).

    Il periodo di solito scavalca il capodanno (es. 15 ottobre - 15 aprile): in quel caso
    è acceso se il giorno è dopo l'inizio OPPURE prima della fine.
    """
    attuale = (giorno.month, giorno.day)
    da = leggi_mese_giorno(inizio)
    a = leggi_mese_giorno(fine)
    if da <= a:
        # Periodo dentro lo stesso anno solare (es. "01-10" → "03-31")
        return da <= attuale <= a
    return attuale >= da or attuale <= a
