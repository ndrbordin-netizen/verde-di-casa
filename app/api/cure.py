"""API delle cure: pagina "Oggi", cure di una pianta, tasto "Fatto" e storico."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.piante import pianta_o_404
from app.auth import richiede_login
from app.cure import luce, pianificatore
from app.cure.calendario import stagione
from app.cure.motore import Intervallo, TipoAttivita
from app.db import get_db
from app.modelli import Attivita
from app.servizi import luce_foto
from app.servizi.foto import ErroreFoto
from app.servizi.tempo import oggi as oggi_locale

router = APIRouter(prefix="/api", tags=["cure"], dependencies=[Depends(richiede_login)])

GIORNI_PROSSIMI = 3  # la pagina Oggi mostra anche cosa arriva nei prossimi giorni


class AttivitaIn(BaseModel):
    tipo: TipoAttivita
    data: date | None = None  # vuota = oggi
    note: str | None = Field(default=None, max_length=1000)


def _intervallo_json(i: Intervallo | None) -> dict | None:
    if i is None:
        return None
    return {
        "giorni_base": i.giorni_base,
        "giorni": i.giorni,
        "nota_base": i.nota_base,
        "correzioni": [{"fattore": c.fattore, "percentuale": c.percentuale, "motivo": c.motivo} for c in i.correzioni],
        "sospeso": i.sospeso,
        "motivo_sospensione": i.motivo_sospensione,
        "limitato": i.limitato,
    }


def _scadenza_json(s: pianificatore.Scadenza, con_pianta: bool = True) -> dict:
    dati = {
        "tipo": s.tipo.value,
        "data": s.data.isoformat() if s.data else None,
        "ultima": s.ultima.isoformat() if s.ultima else None,
        "stato": s.stato,
        "giorni_ritardo": s.giorni_ritardo,
        "intervallo": _intervallo_json(s.intervallo),
    }
    if s.tipo is TipoAttivita.ANNAFFIATURA:
        q = s.quantita
        dati["quantita"] = {"ml": q.ml, "testo": q.testo, "metodo": q.metodo} if q else None
    if con_pianta:
        p = s.pianta
        dati["pianta"] = {"id": p.id, "nome": p.nome, "foto": p.foto,
                          "stanza": p.stanza.nome if p.stanza else None}
    return dati


def _ricontrollo_json(r: pianificatore.Ricontrollo) -> dict:
    d = r.diagnosi
    p = d.pianta
    risultato = d.risultato or {}
    return {
        "diagnosi_id": d.id,
        "data": r.data.isoformat(),
        "stato": r.stato,
        "giorni_ritardo": r.giorni_ritardo,
        "stato_pianta": d.stato,
        "cosa": risultato.get("cosa_ricontrollare"),
        "riepilogo": risultato.get("riepilogo"),
        "pianta": {"id": p.id, "nome": p.nome, "foto": p.foto, "stanza": p.stanza.nome if p.stanza else None},
    }


def _clima_json(ctx) -> dict:
    """Stagione in corso e clima di casa usato per i calcoli."""
    return {"stagione": stagione(ctx.giorno).value, "temperatura": ctx.temperatura_casa, "umidita": ctx.umidita_casa}


def _fatte_il(db: Session, giorno: date) -> int:
    """Quante cure diverse (pianta + tipo) sono state registrate in quel giorno."""
    righe = db.execute(select(Attivita.pianta_id, Attivita.tipo).where(Attivita.data == giorno).distinct()).all()
    return len(righe)


@router.get("/oggi")
def pagina_oggi(db: Session = Depends(get_db)):
    oggi = oggi_locale()
    scadenze = pianificatore.scadenze_casa(db, oggi, giorni_avanti=GIORNI_PROSSIMI)
    ctx = pianificatore.contesto(db, oggi)  # usa la cache del meteo: nessuna chiamata in più
    return {
        "data": oggi.isoformat(),
        "clima": _clima_json(ctx),
        "meteo_disponibile": ctx.previsioni is not None,
        "in_ritardo": [_scadenza_json(s) for s in scadenze if s.stato == "in_ritardo"],
        "oggi": [_scadenza_json(s) for s in scadenze if s.stato == "oggi"],
        "prossimi": [_scadenza_json(s) for s in scadenze if s.stato == "prossima"],
        # Cure già segnate come fatte oggi: servono all'anello di avanzamento della pagina
        "fatte_oggi": _fatte_il(db, oggi),
        # Ricontrolli suggeriti dalle diagnosi AI (scaduti, di oggi e dei prossimi giorni)
        "ricontrolli": [_ricontrollo_json(r) for r in pianificatore.ricontrolli_casa(db, oggi, GIORNI_PROSSIMI)],
    }


@router.get("/piante/{pianta_id}/cure")
def cure_della_pianta(pianta_id: int, db: Session = Depends(get_db)):
    pianta = pianta_o_404(db, pianta_id)
    oggi = oggi_locale()
    ctx = pianificatore.contesto(db, oggi)
    cure = pianificatore.cure_pianta(db, pianta, ctx)
    return {
        "data": oggi.isoformat(),
        "attiva": pianta.attiva,
        "clima": _clima_json(ctx),
        "meteo_disponibile": ctx.previsioni is not None,
        "scadenze": [_scadenza_json(s, con_pianta=False) for s in cure.scadenze],
        "consigli": cure.consigli,
        "luce": luce_json(cure.luce, pianta),
    }


def luce_json(v, pianta) -> dict:
    """Valutazione della luce nel punto della pianta, per la scheda."""
    return {
        "ricevuta": v.ricevuta,
        "voluta": v.voluta,
        "origine": v.origine,
        "esito": v.esito,
        "messaggio": v.messaggio,
        "lux": v.lux,
        "misurata_il": pianta.luce_misurata_il.isoformat() if pianta.luce_misurata_il else None,
        "stima": (luce.stima_da_posizione(pianta.stanza.esposizione, pianificatore.distanza_pianta(pianta) or "medio",
                                          pianta.schermatura or "nessuna") if pianta.stanza else None),
    }


@router.post("/piante/{pianta_id}/luce")
async def misura_luce(pianta_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Misura la luce da una foto di un foglio bianco messo al posto della pianta.
    La foto non viene salvata."""
    pianta = pianta_o_404(db, pianta_id)
    try:
        misura = luce_foto.misura(await file.read())
    except ErroreFoto as errore:
        raise HTTPException(422, str(errore)) from errore
    oggi = oggi_locale()
    pianta.lux_misurati = round(misura.lux)
    pianta.luce_misurata_il = oggi
    db.commit()
    valutazione = pianificatore.valuta_luce(pianta, oggi)
    return {**luce_json(valutazione, pianta), "avvisi": misura.avvisi}


@router.delete("/piante/{pianta_id}/luce")
def cancella_misura_luce(pianta_id: int, db: Session = Depends(get_db)):
    """Torna alla stima dalla posizione."""
    pianta = pianta_o_404(db, pianta_id)
    pianta.lux_misurati = None
    pianta.luce_misurata_il = None
    db.commit()
    return luce_json(pianificatore.valuta_luce(pianta, oggi_locale()), pianta)


@router.get("/piante/{pianta_id}/attivita")
def storico(pianta_id: int, limite: int = 100, db: Session = Depends(get_db)):
    pianta_o_404(db, pianta_id)
    righe = db.scalars(
        select(Attivita).where(Attivita.pianta_id == pianta_id)
        .order_by(Attivita.data.desc(), Attivita.id.desc()).limit(min(limite, 500))
    ).all()
    return [{"id": a.id, "tipo": a.tipo, "data": a.data.isoformat(), "note": a.note} for a in righe]


@router.post("/piante/{pianta_id}/attivita", status_code=201)
def registra_attivita(pianta_id: int, dati: AttivitaIn, db: Session = Depends(get_db)):
    """Tasto "Fatto": registra l'attività (oggi, o nella data indicata)."""
    pianta_o_404(db, pianta_id)
    oggi = oggi_locale()
    giorno = dati.data or oggi
    if giorno > oggi:
        raise HTTPException(422, "Non si può registrare un'attività nel futuro")
    if giorno < oggi - timedelta(days=365):
        raise HTTPException(422, "Data troppo lontana nel passato")
    # Stessa attività nello stesso giorno (es. "Fatto" premuto due volte): niente doppioni
    attivita = db.scalars(select(Attivita).where(
        Attivita.pianta_id == pianta_id, Attivita.tipo == dati.tipo.value, Attivita.data == giorno
    )).first()
    if attivita is None:
        attivita = Attivita(pianta_id=pianta_id, tipo=dati.tipo.value, data=giorno, note=dati.note)
        db.add(attivita)
        db.commit()
    return {"id": attivita.id, "tipo": attivita.tipo, "data": attivita.data.isoformat(), "note": attivita.note}


@router.delete("/attivita/{attivita_id}", status_code=204)
def annulla_attivita(attivita_id: int, db: Session = Depends(get_db)):
    """Annulla un "Fatto" premuto per sbaglio."""
    attivita = db.get(Attivita, attivita_id)
    if attivita is None:
        raise HTTPException(404, "Attività non trovata")
    db.delete(attivita)
    db.commit()
