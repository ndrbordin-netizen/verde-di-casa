"""API del profilo casa, delle stanze e del meteo."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import richiede_login
from app.cure.calendario import stagione
from app.db import get_db
from app.modelli import Casa, Stanza
from app.schemi import CasaIn, CasaOut, GuidaIn, StanzaIn, StanzaOut
from app.servizi import meteo
from app.servizi.tempo import oggi

router = APIRouter(prefix="/api", tags=["casa"], dependencies=[Depends(richiede_login)])


def leggi_casa(db: Session) -> Casa:
    """Restituisce il profilo della casa, creandolo con i valori predefiniti se manca."""
    casa = db.get(Casa, 1)
    if casa is None:
        casa = Casa(id=1)
        db.add(casa)
        db.commit()
    return casa


def _casa_out(casa: Casa, giorno: date) -> CasaOut:
    dati = {campo: getattr(casa, campo) for campo in CasaIn.model_fields}
    return CasaOut(**dati, stagione_attuale=stagione(giorno).value, guida_completata=casa.guida_completata)


# --- Casa ---

@router.get("/casa", response_model=CasaOut)
def mostra_casa(db: Session = Depends(get_db)):
    return _casa_out(leggi_casa(db), oggi())


@router.put("/casa", response_model=CasaOut)
def aggiorna_casa(dati: CasaIn, db: Session = Depends(get_db)):
    casa = leggi_casa(db)
    for campo, valore in dati.model_dump().items():
        setattr(casa, campo, valore)
    db.commit()
    return _casa_out(casa, oggi())


@router.put("/casa/guida", response_model=CasaOut)
def segna_guida(dati: GuidaIn, db: Session = Depends(get_db)):
    """Guida iniziale completata o saltata (False = farla ricomparire)."""
    casa = leggi_casa(db)
    casa.guida_completata = dati.completata
    db.commit()
    return _casa_out(casa, oggi())


@router.get("/casa/cerca-citta")
def cerca_citta(q: str = Query(min_length=2, max_length=80)):
    try:
        return meteo.cerca_citta(q)
    except meteo.ErroreMeteo as errore:
        raise HTTPException(503, str(errore)) from errore


# --- Meteo ---

@router.get("/meteo")
def mostra_meteo(db: Session = Depends(get_db)):
    casa = leggi_casa(db)
    if casa.latitudine is None or casa.longitudine is None:
        return {"disponibile": False, "motivo": "Imposta la città nel profilo casa"}
    previsioni = meteo.previsioni(db, casa.latitudine, casa.longitudine)
    if previsioni is None:
        return {"disponibile": False, "motivo": "Meteo non raggiungibile in questo momento"}
    return {"disponibile": True, **previsioni.per_api()}


# --- Stanze ---

def _stanza_o_404(db: Session, stanza_id: int) -> Stanza:
    stanza = db.get(Stanza, stanza_id)
    if stanza is None:
        raise HTTPException(404, "Stanza non trovata")
    return stanza


@router.get("/stanze", response_model=list[StanzaOut])
def elenco_stanze(db: Session = Depends(get_db)):
    return db.scalars(select(Stanza).order_by(Stanza.nome)).all()


@router.post("/stanze", response_model=StanzaOut, status_code=201)
def crea_stanza(dati: StanzaIn, db: Session = Depends(get_db)):
    stanza = Stanza(**dati.model_dump())
    db.add(stanza)
    db.commit()
    return stanza


@router.put("/stanze/{stanza_id}", response_model=StanzaOut)
def aggiorna_stanza(stanza_id: int, dati: StanzaIn, db: Session = Depends(get_db)):
    stanza = _stanza_o_404(db, stanza_id)
    for campo, valore in dati.model_dump().items():
        setattr(stanza, campo, valore)
    db.commit()
    return stanza


@router.delete("/stanze/{stanza_id}", status_code=204)
def elimina_stanza(stanza_id: int, db: Session = Depends(get_db)):
    stanza = _stanza_o_404(db, stanza_id)
    db.delete(stanza)
    db.commit()
