"""Data e ora "di casa" (fuso orario configurato, di default Europe/Rome).

Tutto il codice che ha bisogno di "oggi" passa da qui: così il server può stare in UTC
(come nei container Docker) senza sbagliare giorno a cavallo della mezzanotte.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import impostazioni


def fuso() -> ZoneInfo:
    return ZoneInfo(impostazioni.fuso_orario)


def adesso() -> datetime:
    return datetime.now(fuso())


def oggi() -> date:
    return adesso().date()
