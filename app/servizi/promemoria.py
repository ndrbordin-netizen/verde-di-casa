"""Promemoria giornaliero: alle 8:00 (ora italiana) una notifica se ci sono cure da fare.

Può partire da tre strade, tutte protette dallo stesso controllo "già inviato oggi":
- lo scheduler interno (APScheduler), se SCHEDULER_ATTIVO=true;
- il recupero all'avvio, se il server si accende dopo le 8 senza aver ancora inviato;
- l'endpoint /api/cron/promemoria, per un cron esterno di riserva (protetto da CRON_TOKEN).
"""

from __future__ import annotations

import logging
from datetime import date, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.cure import pianificatore
from app.cure.motore import TipoAttivita
from app.db import SessionLocale
from app.modelli import InvioPromemoria, IscrizionePush
from app.servizi import push, tempo

log = logging.getLogger(__name__)

# Verbi all'imperativo per il testo della notifica
AZIONI = {
    TipoAttivita.ANNAFFIATURA: "Annaffia",
    TipoAttivita.CONCIMAZIONE: "Concima",
    TipoAttivita.CONTROLLO: "Controlla",
    TipoAttivita.RINVASO: "Rinvasa",
}
LUNGHEZZA_MASSIMA = 230
# Il recupero all'avvio vale solo nelle ore subito dopo l'orario del promemoria
ORE_RECUPERO = 4


def componi_messaggio(db: Session, oggi: date) -> tuple[str, str, int] | None:
    """Titolo, testo e numero di attività del promemoria di oggi; None se non c'è niente da fare."""
    scadenze = [s for s in pianificatore.scadenze_casa(db, oggi) if s.stato in ("in_ritardo", "oggi")]
    ricontrolli = [r for r in pianificatore.ricontrolli_casa(db, oggi) if r.stato in ("in_ritardo", "oggi")]
    totale = len(scadenze) + len(ricontrolli)
    if totale == 0:
        return None

    # "Annaffia: Pothos, Monstera · Concima: Ficus · Ricontrolla: Calathea"
    gruppi: dict[str, list[str]] = {}
    for s in scadenze:
        gruppi.setdefault(AZIONI[s.tipo], []).append(s.pianta.nome)
    for r in ricontrolli:
        gruppi.setdefault("Ricontrolla", []).append(r.diagnosi.pianta.nome)
    testo = " · ".join(f"{azione}: {', '.join(nomi)}" for azione, nomi in gruppi.items())
    if len(testo) > LUNGHEZZA_MASSIMA:
        testo = testo[: LUNGHEZZA_MASSIMA - 1].rstrip(" ,·") + "…"

    in_ritardo = sum(1 for s in scadenze if s.stato == "in_ritardo") + sum(1 for r in ricontrolli if r.stato == "in_ritardo")
    titolo = f"🌿 {totale} {'cura' if totale == 1 else 'cure'} per oggi"
    if in_ritardo:
        titolo += f" ({in_ritardo} in ritardo)"
    return titolo, testo, totale


def invia_promemoria(db: Session, oggi: date | None = None, origine: str = "scheduler") -> dict:
    """Invia il promemoria del giorno, al massimo una volta. Restituisce un riepilogo."""
    oggi = oggi or tempo.oggi()
    if not impostazioni.push_configurato:
        return {"esito": "push_non_configurato"}
    if not db.scalar(select(func.count(IscrizionePush.id))):
        # Nessun dispositivo: non "consumiamo" il giorno, così chi si iscrive dopo lo riceve
        return {"esito": "nessun_dispositivo"}

    # Prenota il giorno: se la riga esiste già, qualcun altro ha già inviato (o sta inviando)
    registro = InvioPromemoria(giorno=oggi, esito="in_corso", origine=origine)
    db.add(registro)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"esito": "gia_inviato"}

    try:
        messaggio = componi_messaggio(db, oggi)
        if messaggio is None:
            registro.esito = "niente"
        else:
            titolo, testo, totale = messaggio
            conteggio = push.invia_a_tutti(db, titolo, testo)
            registro.testo = f"{titolo}\n{testo}"
            registro.attivita = totale
            registro.dispositivi_ok = conteggio["ok"]
            registro.dispositivi_errore = conteggio["errore"]
            registro.esito = "inviato" if conteggio["ok"] else "errore"
    except Exception:
        log.exception("Errore durante il promemoria")
        db.rollback()
        registro.esito = "errore"
    db.commit()
    log.info("Promemoria del %s: %s", oggi, registro.esito)
    return {"esito": registro.esito, "attivita": registro.attivita,
            "dispositivi_ok": registro.dispositivi_ok, "dispositivi_errore": registro.dispositivi_errore}


def _lavoro(origine: str) -> None:
    """Eseguito dallo scheduler in un thread: usa una sessione del database tutta sua."""
    try:
        with SessionLocale() as db:
            invia_promemoria(db, origine=origine)
    except Exception:  # lo scheduler non deve mai fermarsi per un errore
        log.exception("Promemoria non riuscito")


def serve_recupero(adesso: datetime) -> bool:
    """True se il server si avvia poco dopo l'orario del promemoria (es. dopo un deploy alle 8:10)."""
    return impostazioni.ora_promemoria <= adesso.hour < impostazioni.ora_promemoria + ORE_RECUPERO


_scheduler: BackgroundScheduler | None = None


def avvia_scheduler() -> BackgroundScheduler:
    """Avvia lo scheduler interno: promemoria ogni giorno all'ora impostata (ora italiana)."""
    global _scheduler
    scheduler = BackgroundScheduler(timezone=tempo.fuso())
    scheduler.add_job(
        _lavoro, CronTrigger(hour=impostazioni.ora_promemoria, minute=0, timezone=tempo.fuso()),
        args=["scheduler"], id="promemoria", coalesce=True, misfire_grace_time=3600, replace_existing=True,
    )
    if serve_recupero(tempo.adesso()):
        scheduler.add_job(_lavoro, args=["recupero"], id="recupero")  # una volta, subito
    scheduler.start()
    _scheduler = scheduler
    log.info("Scheduler dei promemoria attivo (ore %d:00, %s)", impostazioni.ora_promemoria, impostazioni.fuso_orario)
    return scheduler


def ferma_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
