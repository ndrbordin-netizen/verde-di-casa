"""API del diario fotografico: le foto di una pianta nel tempo, con data e nota."""

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.piante import pianta_o_404
from app.auth import richiede_login
from app.db import get_db
from app.modelli import FotoDiario, Pianta
from app.schemi import FotoDiarioModifica, FotoDiarioOut, PiantaOut
from app.servizi import foto as servizio_foto
from app.servizi import tempo

router = APIRouter(prefix="/api", tags=["diario"], dependencies=[Depends(richiede_login)])

DATA_MINIMA = date(1990, 1, 1)


def controlla_data(giorno: date) -> date:
    if giorno > tempo.oggi():
        raise HTTPException(422, "La data non può essere nel futuro")
    if giorno < DATA_MINIMA:
        raise HTTPException(422, "Data troppo lontana nel passato")
    return giorno


def data_predefinita(contenuto: bytes) -> date:
    """Giorno dello scatto dai dati EXIF (se plausibile), altrimenti oggi."""
    giorno = servizio_foto.data_scatto(contenuto)
    oggi = tempo.oggi()
    return giorno if giorno and giorno <= oggi else oggi


def aggiungi_al_diario(db: Session, pianta: Pianta, nome_foto: str, giorno: date, nota: str | None = None) -> FotoDiario:
    voce = FotoDiario(pianta_id=pianta.id, foto=nome_foto, data=giorno, nota=nota)
    db.add(voce)
    return voce


def voce_o_404(db: Session, voce_id: int) -> FotoDiario:
    voce = db.get(FotoDiario, voce_id)
    if voce is None:
        raise HTTPException(404, "Foto del diario non trovata")
    return voce


@router.get("/piante/{pianta_id}/diario", response_model=list[FotoDiarioOut])
def elenco_diario(pianta_id: int, db: Session = Depends(get_db)):
    """Le foto della pianta, dalla più recente."""
    pianta_o_404(db, pianta_id)
    return db.scalars(
        select(FotoDiario)
        .where(FotoDiario.pianta_id == pianta_id)
        .order_by(FotoDiario.data.desc(), FotoDiario.id.desc())
    ).all()


@router.post("/piante/{pianta_id}/diario", response_model=FotoDiarioOut, status_code=201)
async def aggiungi_foto(
    pianta_id: int,
    file: UploadFile = File(...),
    data: date | None = Form(default=None),
    nota: str | None = Form(default=None, max_length=2000),
    db: Session = Depends(get_db),
):
    pianta = pianta_o_404(db, pianta_id)
    contenuto = await file.read()
    giorno = controlla_data(data) if data else data_predefinita(contenuto)
    try:
        nome = servizio_foto.salva_foto(contenuto)
    except servizio_foto.ErroreFoto as errore:
        raise HTTPException(422, str(errore)) from errore
    voce = aggiungi_al_diario(db, pianta, nome, giorno, (nota or "").strip() or None)
    # La prima foto in assoluto diventa anche la foto principale della pianta
    if not pianta.foto:
        pianta.foto = servizio_foto.copia_foto(nome)
    db.commit()
    db.refresh(voce)
    return voce


@router.put("/diario/{voce_id}", response_model=FotoDiarioOut)
def modifica_foto(voce_id: int, dati: FotoDiarioModifica, db: Session = Depends(get_db)):
    voce = voce_o_404(db, voce_id)
    voce.data = controlla_data(dati.data)
    voce.nota = (dati.nota or "").strip() or None
    db.commit()
    db.refresh(voce)
    return voce


@router.delete("/diario/{voce_id}", status_code=204)
def elimina_foto(voce_id: int, db: Session = Depends(get_db)):
    voce = voce_o_404(db, voce_id)
    nome = voce.foto
    db.delete(voce)
    db.commit()
    servizio_foto.elimina_foto(nome)


@router.post("/diario/{voce_id}/principale", response_model=PiantaOut)
def usa_come_principale(voce_id: int, db: Session = Depends(get_db)):
    """Usa una foto del diario come foto principale della pianta (ne fa una copia)."""
    voce = voce_o_404(db, voce_id)
    copia = servizio_foto.copia_foto(voce.foto)
    if copia is None:
        raise HTTPException(404, "File della foto non trovato")
    pianta = voce.pianta
    vecchia = pianta.foto
    pianta.foto = copia
    db.commit()
    db.refresh(pianta)
    servizio_foto.elimina_foto(vecchia)
    return pianta
