"""API della diagnosi AI su richiesta.

1. POST /api/piante/{id}/diagnosi con foto e/o descrizione → l'AI risponde con la diagnosi,
   oppure con al massimo 3 domande (stato_richiesta = "domande").
2. POST /api/diagnosi/{id}/risposte → con le risposte arriva la diagnosi.
Le diagnosi restano nello storico della pianta.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import diagnosi as servizio_diagnosi
from app.ai.client import ErroreAI
from app.api.diario import aggiungi_al_diario
from app.api.piante import pianta_o_404
from app.auth import richiede_login
from app.db import get_db
from app.modelli import Diagnosi
from app.schemi import DiagnosiOut, RisposteDiagnosi
from app.servizi import foto as servizio_foto
from app.servizi import tempo

router = APIRouter(prefix="/api", tags=["diagnosi"], dependencies=[Depends(richiede_login)])


def diagnosi_o_404(db: Session, diagnosi_id: int) -> Diagnosi:
    diagnosi = db.get(Diagnosi, diagnosi_id)
    if diagnosi is None:
        raise HTTPException(404, "Diagnosi non trovata")
    return diagnosi


@router.get("/piante/{pianta_id}/diagnosi", response_model=list[DiagnosiOut])
def elenco_diagnosi(pianta_id: int, db: Session = Depends(get_db)):
    pianta_o_404(db, pianta_id)
    return db.scalars(
        select(Diagnosi).where(Diagnosi.pianta_id == pianta_id).order_by(Diagnosi.creata_il.desc(), Diagnosi.id.desc())
    ).all()


@router.post("/piante/{pianta_id}/diagnosi", response_model=DiagnosiOut, status_code=201)
def nuova_diagnosi(
    pianta_id: int,
    file: UploadFile | None = File(default=None),
    descrizione: str | None = Form(default=None, max_length=3000),
    aggiungi_al_diario_: bool = Form(default=True, alias="aggiungi_al_diario"),
    db: Session = Depends(get_db),
):
    pianta = pianta_o_404(db, pianta_id)
    descrizione = (descrizione or "").strip() or None
    contenuto = file.file.read(servizio_foto.DIMENSIONE_MASSIMA_UPLOAD + 1) if file and file.filename else b""
    if not contenuto and not descrizione:
        raise HTTPException(422, "Serve almeno una foto o una descrizione del problema")

    nome_foto = None
    if contenuto:
        try:
            nome_foto = servizio_foto.salva_foto(contenuto)
        except servizio_foto.ErroreFoto as errore:
            raise HTTPException(422, str(errore)) from errore

    # Non ancora nella sessione: ci entra solo se l'AI risponde (vedi app/ai/diagnosi.py)
    diagnosi = Diagnosi(pianta_id=pianta.id, foto=nome_foto, descrizione=descrizione, domande=[], risposte=[])
    oggi = tempo.oggi()
    try:
        servizio_diagnosi.chiedi(db, pianta, diagnosi, oggi)
    except ErroreAI as errore:
        db.rollback()
        servizio_foto.elimina_foto(nome_foto)
        raise HTTPException(503, errore.messaggio) from errore

    db.add(diagnosi)
    if nome_foto and aggiungi_al_diario_:
        copia = servizio_foto.copia_foto(nome_foto)
        if copia:
            aggiungi_al_diario(db, pianta, copia, oggi, "Foto per la diagnosi" + (f": {descrizione[:200]}" if descrizione else ""))
    db.commit()
    db.refresh(diagnosi)
    return diagnosi


@router.post("/diagnosi/{diagnosi_id}/risposte", response_model=DiagnosiOut)
def rispondi(diagnosi_id: int, dati: RisposteDiagnosi, db: Session = Depends(get_db)):
    diagnosi = diagnosi_o_404(db, diagnosi_id)
    if diagnosi.stato_richiesta != "domande":
        raise HTTPException(409, "Questa diagnosi è già completa")
    try:
        servizio_diagnosi.rispondi(db, diagnosi, dati.risposte, tempo.oggi())
    except ErroreAI as errore:
        # Le risposte restano salvate: si può riprovare senza riscriverle
        db.commit()
        raise HTTPException(503, errore.messaggio) from errore
    db.commit()
    db.refresh(diagnosi)
    return diagnosi


@router.get("/diagnosi/{diagnosi_id}", response_model=DiagnosiOut)
def mostra(diagnosi_id: int, db: Session = Depends(get_db)):
    return diagnosi_o_404(db, diagnosi_id)


@router.post("/diagnosi/{diagnosi_id}/ricontrollata", response_model=DiagnosiOut)
def segna_ricontrollata(diagnosi_id: int, db: Session = Depends(get_db)):
    diagnosi = diagnosi_o_404(db, diagnosi_id)
    diagnosi.ricontrollata = True
    db.commit()
    db.refresh(diagnosi)
    return diagnosi


@router.delete("/diagnosi/{diagnosi_id}", status_code=204)
def elimina(diagnosi_id: int, db: Session = Depends(get_db)):
    diagnosi = diagnosi_o_404(db, diagnosi_id)
    nome = diagnosi.foto
    db.delete(diagnosi)
    db.commit()
    servizio_foto.elimina_foto(nome)
