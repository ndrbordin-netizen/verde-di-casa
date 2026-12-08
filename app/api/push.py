"""API delle notifiche push: iscrizione dei dispositivi, prova, stato e cron di riserva."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import richiede_login
from app.config import impostazioni
from app.db import get_db
from app.modelli import InvioPromemoria, IscrizionePush
from app.servizi import promemoria, push, tempo

router = APIRouter(prefix="/api/push", tags=["push"], dependencies=[Depends(richiede_login)])
router_cron = APIRouter(prefix="/api/cron", tags=["cron"])


class ChiaviIscrizione(BaseModel):
    p256dh: str = Field(min_length=10, max_length=200)
    auth: str = Field(min_length=4, max_length=100)


class IscrizioneIn(BaseModel):
    """Il JSON di PushSubscription.toJSON() del browser, più un nome per il dispositivo."""

    endpoint: str = Field(min_length=10, max_length=1000, pattern=r"^https://")
    keys: ChiaviIscrizione
    dispositivo: str | None = Field(default=None, max_length=120)


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=1000)


def _non_configurato() -> HTTPException:
    return HTTPException(503, "Notifiche non configurate sul server: mancano le chiavi VAPID (vedi README).")


@router.get("/stato")
def stato(db: Session = Depends(get_db)):
    iscrizioni = db.scalars(select(IscrizionePush).order_by(IscrizionePush.creata_il)).all()
    ultimo = db.scalars(select(InvioPromemoria).order_by(InvioPromemoria.giorno.desc()).limit(1)).first()
    return {
        "configurato": impostazioni.push_configurato,
        "chiave_pubblica": impostazioni.vapid_public_key if impostazioni.push_configurato else None,
        "ora_promemoria": impostazioni.ora_promemoria,
        "dispositivi": [
            {"id": i.id, "endpoint": i.endpoint, "dispositivo": i.dispositivo,
             "creata_il": i.creata_il, "ultimo_invio": i.ultimo_invio}
            for i in iscrizioni
        ],
        "ultimo_promemoria": None if ultimo is None else {
            "giorno": ultimo.giorno, "esito": ultimo.esito, "testo": ultimo.testo,
            "dispositivi_ok": ultimo.dispositivi_ok,
        },
    }


@router.post("/iscrizione", status_code=201)
def iscrivi(dati: IscrizioneIn, db: Session = Depends(get_db)):
    if not impostazioni.push_configurato:
        raise _non_configurato()
    # Lo stesso endpoint può tornare con chiavi nuove: aggiorniamo invece di duplicare
    iscrizione = db.scalar(select(IscrizionePush).where(IscrizionePush.endpoint == dati.endpoint))
    if iscrizione is None:
        iscrizione = IscrizionePush(endpoint=dati.endpoint)
        db.add(iscrizione)
    iscrizione.p256dh = dati.keys.p256dh
    iscrizione.auth = dati.keys.auth
    iscrizione.dispositivo = dati.dispositivo
    iscrizione.errori_consecutivi = 0
    db.commit()
    return {"id": iscrizione.id}


@router.delete("/iscrizione", status_code=204)
def disiscrivi(dati: EndpointIn, db: Session = Depends(get_db)):
    iscrizione = db.scalar(select(IscrizionePush).where(IscrizionePush.endpoint == dati.endpoint))
    if iscrizione is not None:
        db.delete(iscrizione)
        db.commit()


@router.delete("/iscrizione/{iscrizione_id}", status_code=204)
def rimuovi_dispositivo(iscrizione_id: int, db: Session = Depends(get_db)):
    iscrizione = db.get(IscrizionePush, iscrizione_id)
    if iscrizione is None:
        raise HTTPException(404, "Dispositivo non trovato")
    db.delete(iscrizione)
    db.commit()


@router.post("/prova")
def prova(dati: EndpointIn | None = None, db: Session = Depends(get_db)):
    """Notifica di prova: a questo dispositivo se indicato, altrimenti a tutti."""
    if not impostazioni.push_configurato:
        raise _non_configurato()
    if not db.scalar(select(func.count(IscrizionePush.id))):
        raise HTTPException(409, "Nessun dispositivo iscritto: attiva prima le notifiche.")
    messaggio = promemoria.componi_messaggio(db, tempo.oggi())
    testo = messaggio[1] if messaggio else "Oggi nessuna cura in programma. Le notifiche funzionano!"
    conteggio = push.invia_a_tutti(db, "🌿 Notifica di prova", testo, tag="prova",
                                   solo_endpoint=dati.endpoint if dati else None)
    if not conteggio["ok"]:
        raise HTTPException(502, "Il servizio di notifiche non ha accettato il messaggio. "
                                 "Prova a disattivare e riattivare le notifiche su questo dispositivo.")
    return conteggio


@router_cron.post("/promemoria")
@router_cron.get("/promemoria")
def cron_promemoria(
    db: Session = Depends(get_db),
    x_cron_token: str | None = Header(default=None),
    token: str | None = Query(default=None),
):
    """Per un cron esterno di riserva (es. cron-job.org) alle 8:00 ora italiana.

    Disattivato se CRON_TOKEN è vuoto. Il token va nell'header X-Cron-Token
    oppure nel parametro ?token=. Non invia mai due volte nello stesso giorno.
    """
    atteso = impostazioni.cron_token
    ricevuto = x_cron_token or token or ""
    if not atteso:
        raise HTTPException(404, "Non disponibile")
    if not hmac.compare_digest(ricevuto.encode(), atteso.encode()):
        raise HTTPException(403, "Token non valido")
    return promemoria.invia_promemoria(db, origine="cron")
