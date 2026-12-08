"""API delle schede specie: ricerca (catalogo + salvate), creazione, correzione."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import richiede_login
from app.db import get_db
from app.modelli import Specie
from app.schemi import RisultatoRicercaSpecie, SpecieCrea, SpecieIn, SpecieOut
from app.servizi import catalogo

router = APIRouter(prefix="/api/specie", tags=["specie"], dependencies=[Depends(richiede_login)])


class SceltaCatalogo(BaseModel):
    chiave: str


def specie_o_404(db: Session, specie_id: int) -> Specie:
    specie = db.get(Specie, specie_id)
    if specie is None:
        raise HTTPException(404, "Specie non trovata")
    return specie


@router.get("", response_model=list[SpecieOut])
def elenco_specie(db: Session = Depends(get_db)):
    return db.scalars(select(Specie).order_by(Specie.nome_comune)).all()


@router.get("/cerca", response_model=list[RisultatoRicercaSpecie])
def cerca_specie(q: str = Query(min_length=1, max_length=80), db: Session = Depends(get_db)):
    """Prima le specie già salvate (comprese quelle dell'AI), poi quelle del catalogo."""
    cercato = catalogo.normalizza(q)
    risultati: list[RisultatoRicercaSpecie] = []
    chiavi_salvate: set[str] = set()

    for s in db.scalars(select(Specie).order_by(Specie.nome_comune)).all():
        if s.chiave_catalogo:
            chiavi_salvate.add(s.chiave_catalogo)
        nomi = [catalogo.normalizza(s.nome_comune), catalogo.normalizza(s.nome_scientifico or "")]
        if any(cercato in n for n in nomi):
            risultati.append(RisultatoRicercaSpecie(
                tipo="salvata", specie_id=s.id, chiave=s.chiave_catalogo,
                nome_comune=s.nome_comune, nome_scientifico=s.nome_scientifico,
            ))

    for voce in catalogo.cerca_nel_catalogo(q):
        if voce["chiave"] in chiavi_salvate:
            continue  # già presente tra le salvate (magari corretta da te): non duplicarla
        risultati.append(RisultatoRicercaSpecie(
            tipo="catalogo", chiave=voce["chiave"],
            nome_comune=voce["nome_comune"], nome_scientifico=voce["nome_scientifico"],
        ))
    return risultati[:15]


@router.post("/da-catalogo", response_model=SpecieOut)
def crea_da_catalogo(scelta: SceltaCatalogo, db: Session = Depends(get_db)):
    specie = catalogo.specie_da_catalogo(db, scelta.chiave)
    if specie is None:
        raise HTTPException(404, "Specie non presente nel catalogo")
    return specie


@router.post("", response_model=SpecieOut, status_code=201)
def crea_specie(dati: SpecieCrea, db: Session = Depends(get_db)):
    specie = Specie(**dati.model_dump())
    db.add(specie)
    db.commit()
    return specie


@router.get("/{specie_id}", response_model=SpecieOut)
def mostra_specie(specie_id: int, db: Session = Depends(get_db)):
    return specie_o_404(db, specie_id)


@router.put("/{specie_id}", response_model=SpecieOut)
def aggiorna_specie(specie_id: int, dati: SpecieIn, db: Session = Depends(get_db)):
    specie = specie_o_404(db, specie_id)
    for campo, valore in dati.model_dump().items():
        setattr(specie, campo, valore)
    db.commit()
    return specie


@router.delete("/{specie_id}", status_code=204)
def elimina_specie(specie_id: int, db: Session = Depends(get_db)):
    specie = specie_o_404(db, specie_id)
    if specie.piante:
        raise HTTPException(409, "La specie è usata da almeno una pianta")
    db.delete(specie)
    db.commit()
