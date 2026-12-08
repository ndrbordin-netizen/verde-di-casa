"""Invio delle notifiche Web Push (standard VAPID) con pywebpush.

Le chiavi VAPID stanno nelle variabili d'ambiente (vedi scripts/genera_vapid.py).
Il contenuto della notifica è cifrato per il singolo dispositivo: il servizio push
(Apple, Google, Mozilla) non può leggerlo.
"""

from __future__ import annotations

import json
import logging

import requests
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.modelli import IscrizionePush, adesso_utc

log = logging.getLogger(__name__)

# Per quanto tempo il servizio push tiene il messaggio se il telefono è spento
DURATA_MESSAGGIO_SECONDI = 12 * 3600
# Dopo troppi errori di fila (non "scaduta") l'iscrizione viene comunque eliminata
MAX_ERRORI_CONSECUTIVI = 10


def _invia_uno(iscrizione: IscrizionePush, contenuto: dict) -> str:
    """Invia a un dispositivo. Restituisce "ok", "scaduta" o "errore"."""
    try:
        webpush(
            subscription_info={"endpoint": iscrizione.endpoint,
                               "keys": {"p256dh": iscrizione.p256dh, "auth": iscrizione.auth}},
            data=json.dumps(contenuto, ensure_ascii=False),
            vapid_private_key=impostazioni.vapid_private_key,
            # Dizionario nuovo ogni volta: pywebpush lo modifica (aggiunge aud ed exp)
            vapid_claims={"sub": impostazioni.vapid_subject},
            ttl=DURATA_MESSAGGIO_SECONDI,
            timeout=15,
        )
        return "ok"
    except WebPushException as e:
        stato = e.response.status_code if e.response is not None else None
        if stato in (404, 410):  # il browser ha revocato l'iscrizione
            return "scaduta"
        log.warning("Push non inviata (%s): %s", stato, e)
        return "errore"
    except (requests.RequestException, ValueError) as e:
        log.warning("Push non inviata: %s", e)
        return "errore"


def invia_a_tutti(db: Session, titolo: str, testo: str, url: str = "/#/oggi", tag: str = "promemoria",
                  solo_endpoint: str | None = None) -> dict:
    """Invia la stessa notifica a tutti i dispositivi iscritti (o a uno solo).

    Restituisce {"ok": n, "errore": n, "eliminate": n}.
    """
    contenuto = {"titolo": titolo, "testo": testo, "url": url, "tag": tag}
    query = select(IscrizionePush)
    if solo_endpoint:
        query = query.where(IscrizionePush.endpoint == solo_endpoint)
    conteggio = {"ok": 0, "errore": 0, "eliminate": 0}
    for iscrizione in db.scalars(query).all():
        esito = _invia_uno(iscrizione, contenuto)
        if esito == "ok":
            iscrizione.ultimo_invio = adesso_utc()
            iscrizione.errori_consecutivi = 0
            conteggio["ok"] += 1
        else:
            iscrizione.errori_consecutivi += 1
            if esito == "scaduta" or iscrizione.errori_consecutivi >= MAX_ERRORI_CONSECUTIVI:
                db.delete(iscrizione)
                conteggio["eliminate"] += 1
            if esito == "errore":
                conteggio["errore"] += 1
    db.commit()
    return conteggio
