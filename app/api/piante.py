"""API delle piante e della loro foto principale, più la lettura protetta delle foto."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import richiede_login
from app.db import get_db
from app.modelli import Pianta, Specie, Stanza
from app.schemi import PiantaIn, PiantaOut
from app.servizi import foto as servizio_foto

router = APIRouter(prefix="/api", tags=["piante"], dependencies=[Depends(richiede_login)])


def pianta_o_404(db: Session, pianta_id: int) -> Pianta:
    pianta = db.get(Pianta, pianta_id)
    if pianta is None:
        raise HTTPException(404, "Pianta non trovata")
    return pianta


def _controlla_collegamenti(db: Session, dati: PiantaIn) -> None:
    if db.get(Specie, dati.specie_id) is None:
        raise HTTPException(422, "Specie non trovata")
    if dati.stanza_id is not None and db.get(Stanza, dati.stanza_id) is None:
        raise HTTPException(422, "Stanza non trovata")


@router.get("/piante", response_model=list[PiantaOut])
def elenco_piante(tutte: bool = False, db: Session = Depends(get_db)):
    """Le piante attive; con ?tutte=true anche quelle non più in casa."""
    query = select(Pianta).order_by(Pianta.nome)
    if not tutte:
        query = query.where(Pianta.attiva.is_(True))
    return db.scalars(query).all()


@router.post("/piante", response_model=PiantaOut, status_code=201)
def crea_pianta(dati: PiantaIn, db: Session = Depends(get_db)):
    _controlla_collegamenti(db, dati)
    pianta = Pianta(**dati.model_dump())
    db.add(pianta)
    db.commit()
    db.refresh(pianta)
    return pianta


@router.get("/piante/{pianta_id}", response_model=PiantaOut)
def mostra_pianta(pianta_id: int, db: Session = Depends(get_db)):
    return pianta_o_404(db, pianta_id)


@router.put("/piante/{pianta_id}", response_model=PiantaOut)
def aggiorna_pianta(pianta_id: int, dati: PiantaIn, db: Session = Depends(get_db)):
    pianta = pianta_o_404(db, pianta_id)
    _controlla_collegamenti(db, dati)
    for campo, valore in dati.model_dump().items():
        setattr(pianta, campo, valore)
    db.commit()
    db.refresh(pianta)
    return pianta


@router.delete("/piante/{pianta_id}", status_code=204)
def elimina_pianta(pianta_id: int, db: Session = Depends(get_db)):
    pianta = pianta_o_404(db, pianta_id)
    # Foto principale, del diario e delle diagnosi: i file vanno eliminati dopo il commit
    nomi_foto = [pianta.foto, *(v.foto for v in pianta.diario), *(d.foto for d in pianta.diagnosi)]
    db.delete(pianta)
    db.commit()
    for nome in nomi_foto:
        servizio_foto.elimina_foto(nome)


# --- Foto principale ---

@router.post("/piante/{pianta_id}/foto", response_model=PiantaOut)
async def carica_foto(pianta_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    pianta = pianta_o_404(db, pianta_id)
    contenuto = await file.read()
    try:
        nome = servizio_foto.salva_foto(contenuto)
    except servizio_foto.ErroreFoto as errore:
        raise HTTPException(422, str(errore)) from errore
    vecchia = pianta.foto
    pianta.foto = nome
    # Ogni nuova foto principale entra anche nel diario (come copia indipendente)
    copia = servizio_foto.copia_foto(nome)
    if copia:
        from app.api.diario import aggiungi_al_diario, data_predefinita  # evita import circolare

        aggiungi_al_diario(db, pianta, copia, data_predefinita(contenuto))
    db.commit()
    db.refresh(pianta)
    servizio_foto.elimina_foto(vecchia)
    return pianta


@router.delete("/piante/{pianta_id}/foto", response_model=PiantaOut)
def rimuovi_foto(pianta_id: int, db: Session = Depends(get_db)):
    pianta = pianta_o_404(db, pianta_id)
    vecchia = pianta.foto
    pianta.foto = None
    db.commit()
    db.refresh(pianta)
    servizio_foto.elimina_foto(vecchia)
    return pianta


@router.get("/foto/{nome}", include_in_schema=False)
def leggi_foto(nome: str):
    """Restituisce una foto (o la sua miniatura, "<nome>_mini.jpg") solo a chi è loggato."""
    percorso = servizio_foto.percorso_foto(nome)
    if percorso is None:
        raise HTTPException(404, "Foto non trovata")
    # Il nome è unico e non cambia mai: il browser può tenerla in cache a lungo
    return FileResponse(percorso, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})
