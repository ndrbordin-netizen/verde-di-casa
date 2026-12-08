"""API delle funzioni AI: identificazione da foto, scheda da nome, stato e costi.

Gli endpoint sono funzioni normali (non async): FastAPI le esegue in un thread a parte,
così l'attesa della risposta dell'AI non blocca il resto dell'app.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import identifica
from app.ai.client import ErroreAI, riepilogo_mese
from app.auth import richiede_login
from app.config import impostazioni
from app.db import get_db
from app.schemi import SpecieIn
from app.servizi import foto as servizio_foto

router = APIRouter(prefix="/api/ai", tags=["ai"], dependencies=[Depends(richiede_login)])


class Corrispondenza(BaseModel):
    tipo: str  # salvata | catalogo
    specie_id: int | None = None
    chiave: str | None = None
    nome_comune: str
    nome_scientifico: str | None = None


class PropostaAI(BaseModel):
    """Proposta dell'AI, da far confermare o correggere alla persona."""

    riconosciuta: bool
    confidenza: str  # alta | media | bassa
    motivo_incertezza: str | None = None
    consigli_foto: str | None = None
    alternative: list[str] = []
    scheda: SpecieIn | None = None
    # La stessa specie già tra le schede salvate o nel catalogo (da preferire)
    corrispondenza: Corrispondenza | None = None


class RichiestaScheda(BaseModel):
    nome: str = Field(min_length=2, max_length=160)


def _errore_http(e: ErroreAI) -> HTTPException:
    # 503 = "servizio non disponibile": il frontend mostra il messaggio e l'app resta usabile
    return HTTPException(status_code=503, detail=e.messaggio)


@router.get("/stato")
def stato(db: Session = Depends(get_db)):
    """Per la pagina Impostazioni: AI attiva o no, chiamate e costo stimato del mese."""
    return {
        "configurata": impostazioni.ai_configurata,
        "modello": impostazioni.anthropic_model or None,
        "prezzo_input_mtok": impostazioni.ai_prezzo_input_mtok,
        "prezzo_output_mtok": impostazioni.ai_prezzo_output_mtok,
        "cambio_usd_eur": impostazioni.cambio_usd_eur,
        "mese": riepilogo_mese(db),
    }


@router.post("/identifica", response_model=PropostaAI)
def identifica_foto(
    file: UploadFile = File(...),
    nota: str | None = Form(default=None, max_length=500),
    db: Session = Depends(get_db),
):
    contenuto = file.file.read(servizio_foto.DIMENSIONE_MASSIMA_UPLOAD + 1)
    try:
        return identifica.identifica_da_foto(db, contenuto, nota)
    except servizio_foto.ErroreFoto as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ErroreAI as e:
        raise _errore_http(e) from e


@router.post("/scheda", response_model=PropostaAI)
def scheda_da_nome(dati: RichiestaScheda, db: Session = Depends(get_db)):
    try:
        return identifica.scheda_da_nome(db, dati.nome)
    except ErroreAI as e:
        raise _errore_http(e) from e
