"""Meteo da Open-Meteo (gratuito, senza chiave).

- Geocoding: dal nome della città alle coordinate.
- Previsioni giornaliere a 7 giorni: temperatura massima e minima, umidità media.
- Cache nel database per 3 ore. Se Open-Meteo non risponde si usa la cache anche se
  vecchia (fino a 2 giorni); senza cache le previsioni sono None e il motore delle
  cure lavora senza la correzione meteo.
"""

import logging
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.modelli import CacheMeteo

log = logging.getLogger(__name__)

URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
URL_PREVISIONI = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDI = 6.0
# Dopo un errore di Open-Meteo aspetta un po' prima di riprovare: altrimenti, con il
# servizio giù, ogni pagina resterebbe ferma fino al timeout.
PAUSA_DOPO_ERRORE_SECONDI = 15 * 60
# None = nessun errore recente. (Non 0.0: time.monotonic() parte da zero all'avvio della
# macchina, e nei primi 15 minuti dopo un riavvio il meteo sarebbe stato considerato "in pausa".)
_ultimo_errore: float | None = None
VALIDITA_CACHE = timedelta(hours=3)
VALIDITA_MASSIMA_CACHE = timedelta(days=2)


@dataclass
class GiornoMeteo:
    data: date
    t_max: float | None
    t_min: float | None
    umidita: float | None  # umidità relativa media, in %


@dataclass
class Previsioni:
    giorni: list[GiornoMeteo]
    scaricate_il: datetime
    da_cache_vecchia: bool = False  # True se Open-Meteo non rispondeva

    def per_api(self) -> dict:
        return {
            "giorni": [{**asdict(g), "data": g.data.isoformat()} for g in self.giorni],
            "scaricate_il": self.scaricate_il.isoformat(),
            "da_cache_vecchia": self.da_cache_vecchia,
        }


class ErroreMeteo(Exception):
    """Open-Meteo non raggiungibile o risposta non valida."""


def cerca_citta(nome: str) -> list[dict]:
    """Restituisce fino a 5 località corrispondenti al nome, con coordinate."""
    try:
        risposta = httpx.get(
            URL_GEOCODING,
            params={"name": nome, "count": 5, "language": "it", "format": "json"},
            timeout=TIMEOUT_SECONDI,
        )
        risposta.raise_for_status()
        risultati = risposta.json().get("results") or []
    except (httpx.HTTPError, ValueError) as errore:
        raise ErroreMeteo("Ricerca della città non disponibile in questo momento") from errore

    return [
        {
            "nome": r.get("name"),
            # Es. "Lombardia, Italia": aiuta a distinguere città omonime
            "zona": ", ".join(x for x in (r.get("admin1"), r.get("country")) if x),
            "latitudine": r.get("latitude"),
            "longitudine": r.get("longitude"),
        }
        for r in risultati
        if r.get("latitude") is not None and r.get("longitude") is not None
    ]


def _scarica_previsioni(lat: float, lon: float) -> dict:
    risposta = httpx.get(
        URL_PREVISIONI,
        params={
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean",
            "timezone": impostazioni.fuso_orario,
            "forecast_days": 7,
        },
        timeout=TIMEOUT_SECONDI,
    )
    risposta.raise_for_status()
    dati = risposta.json()
    if "daily" not in dati or "time" not in dati["daily"]:
        raise ValueError("Risposta di Open-Meteo senza dati giornalieri")
    return dati["daily"]


def _converti(giornaliero: dict) -> list[GiornoMeteo]:
    """Da colonne parallele di Open-Meteo a una lista di giorni."""
    def valore(chiave: str, i: int):
        colonna = giornaliero.get(chiave) or []
        return colonna[i] if i < len(colonna) else None

    return [
        GiornoMeteo(
            data=date.fromisoformat(giorno),
            t_max=valore("temperature_2m_max", i),
            t_min=valore("temperature_2m_min", i),
            umidita=valore("relative_humidity_2m_mean", i),
        )
        for i, giorno in enumerate(giornaliero["time"])
    ]


def _con_fuso(momento: datetime) -> datetime:
    # SQLite restituisce le date senza fuso: le consideriamo UTC
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def previsioni(db: Session, lat: float | None, lon: float | None) -> Previsioni | None:
    """Previsioni per le coordinate della casa, usando la cache quando possibile."""
    if lat is None or lon is None:
        return None

    adesso = datetime.now(timezone.utc)
    cache = db.scalars(select(CacheMeteo).where(CacheMeteo.id == 1)).first()
    cache_valida = (
        cache is not None
        and abs(cache.latitudine - lat) < 0.01
        and abs(cache.longitudine - lon) < 0.01
    )

    if cache_valida and adesso - _con_fuso(cache.scaricato_il) < VALIDITA_CACHE:
        return Previsioni(_converti(cache.dati), _con_fuso(cache.scaricato_il))

    def ripiego() -> Previsioni | None:
        if cache_valida and adesso - _con_fuso(cache.scaricato_il) < VALIDITA_MASSIMA_CACHE:
            return Previsioni(_converti(cache.dati), _con_fuso(cache.scaricato_il), da_cache_vecchia=True)
        return None

    global _ultimo_errore
    if _ultimo_errore is not None and time.monotonic() - _ultimo_errore < PAUSA_DOPO_ERRORE_SECONDI:
        return ripiego()

    try:
        giornaliero = _scarica_previsioni(lat, lon)
        giorni = _converti(giornaliero)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as errore:
        log.warning("Open-Meteo non disponibile: %s", errore)
        _ultimo_errore = time.monotonic()
        return ripiego()

    if cache is None:
        cache = CacheMeteo(id=1, latitudine=lat, longitudine=lon, dati=giornaliero)
        db.add(cache)
    cache.latitudine, cache.longitudine, cache.dati, cache.scaricato_il = lat, lon, giornaliero, adesso
    db.commit()
    return Previsioni(giorni, adesso)
