"""Identificazione da foto e scheda di cura proposta dall'AI.

L'AI propone, la persona conferma o corregge: nulla viene salvato da qui.
Lo schema chiesto al modello è "largo" (senza limiti numerici rigidi) così una risposta
un po' fuori misura non fa fallire tutto: i valori vengono poi riportati nei limiti
ammessi da `a_specie_in`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import prompt
from app.ai.client import blocco_immagine, chiama_strutturato
from app.modelli import Specie
from app.schemi import EventoSpeciale, SpecieIn
from app.servizi.catalogo import catalogo, normalizza
from app.servizi.foto import jpeg_per_ai

# --- Schemi della risposta del modello ---


class EventoAI(BaseModel):
    titolo: str
    descrizione: str


class SchedaAI(BaseModel):
    nome_comune: str = Field(description="Nome comune più usato in Italia")
    nome_scientifico: str | None = Field(description="Nome botanico, es. Epipremnum aureum")
    luce: Literal["diretta", "intensa", "media", "bassa"]
    luce_note: str | None
    acqua_estate_giorni: int
    acqua_inverno_giorni: int
    acqua_note: str | None
    umidita: Literal["bassa", "media", "alta"]
    umidita_note: str | None
    temperatura_minima: float | None
    concime_giorni: int | None
    concime_stagioni: list[Literal["primavera", "estate", "autunno", "inverno"]]
    concime_note: str | None
    rinvaso_mesi: int | None
    rinvaso_note: str | None
    controllo_giorni: int
    tossica_animali: bool | None
    tossicita_note: str | None
    ciclo_vita: str | None
    eventi_speciali: list[EventoAI]


class RispostaAI(BaseModel):
    riconosciuta: bool
    confidenza: Literal["alta", "media", "bassa"]
    motivo_incertezza: str | None = Field(description="Perché non è sicura, oppure null")
    consigli_foto: str | None = Field(description="Che foto servirebbe per essere sicuri, oppure null")
    alternative: list[str] = Field(description="Al massimo 3 altre specie plausibili")
    scheda: SchedaAI | None


# --- Conversione nei limiti dell'app ---


def _limita(valore: int | float | None, minimo, massimo, vuoto_ammesso: bool = True):
    if valore is None:
        return None if vuoto_ammesso else minimo
    return max(minimo, min(massimo, valore))


def _testo(valore: str | None, lunghezza: int | None = None) -> str | None:
    if valore is None:
        return None
    valore = valore.strip()
    if not valore:
        return None
    return valore[:lunghezza] if lunghezza else valore


def a_specie_in(scheda: SchedaAI) -> SpecieIn:
    """Porta la scheda dell'AI dentro i limiti dello schema SpecieIn."""
    estate = _limita(scheda.acqua_estate_giorni, 1, 90, False)
    inverno = _limita(scheda.acqua_inverno_giorni, 1, 120, False)
    return SpecieIn(
        nome_comune=(_testo(scheda.nome_comune, 120) or "Pianta senza nome"),
        nome_scientifico=_testo(scheda.nome_scientifico, 160),
        luce=scheda.luce,
        luce_note=_testo(scheda.luce_note),
        acqua_estate_giorni=estate,
        acqua_inverno_giorni=inverno,
        acqua_note=_testo(scheda.acqua_note),
        umidita=scheda.umidita,
        umidita_note=_testo(scheda.umidita_note),
        temperatura_minima=_limita(scheda.temperatura_minima, -20, 30),
        concime_giorni=_limita(scheda.concime_giorni, 7, 365),
        # Senza doppioni e nell'ordine naturale delle stagioni
        concime_stagioni=[s for s in ("primavera", "estate", "autunno", "inverno") if s in scheda.concime_stagioni],
        concime_note=_testo(scheda.concime_note),
        rinvaso_mesi=_limita(scheda.rinvaso_mesi, 6, 120),
        rinvaso_note=_testo(scheda.rinvaso_note),
        controllo_giorni=_limita(scheda.controllo_giorni, 3, 90, False),
        tossica_animali=scheda.tossica_animali,
        tossicita_note=_testo(scheda.tossicita_note),
        ciclo_vita=_testo(scheda.ciclo_vita),
        eventi_speciali=[
            EventoSpeciale(titolo=e.titolo.strip()[:120], descrizione=e.descrizione.strip()[:2000])
            for e in scheda.eventi_speciali[:6]
            if e.titolo.strip()
        ],
    )


# --- Specie già note ---


def _genere_specie(nome_scientifico: str | None) -> str:
    """"Epipremnum aureum 'Marble Queen'" → "epipremnum aureum" (prime due parole)."""
    if not nome_scientifico:
        return ""
    return " ".join(normalizza(nome_scientifico).replace("×", "x").split()[:2])


def corrispondenza(db: Session, scheda: SpecieIn) -> dict | None:
    """Se la specie riconosciuta è già tra le schede salvate o nel catalogo, la segnala:
    meglio riusare una scheda già verificata che crearne un doppione."""
    chiave = _genere_specie(scheda.nome_scientifico)
    nome = normalizza(scheda.nome_comune)
    for s in db.scalars(select(Specie)):
        if (chiave and _genere_specie(s.nome_scientifico) == chiave) or normalizza(s.nome_comune) == nome:
            return {"tipo": "salvata", "specie_id": s.id, "chiave": None,
                    "nome_comune": s.nome_comune, "nome_scientifico": s.nome_scientifico}
    for voce in catalogo():
        if (chiave and _genere_specie(voce["nome_scientifico"]) == chiave) or normalizza(voce["nome_comune"]) == nome:
            return {"tipo": "catalogo", "specie_id": None, "chiave": voce["chiave"],
                    "nome_comune": voce["nome_comune"], "nome_scientifico": voce["nome_scientifico"]}
    return None


def _risultato(db: Session, risposta: RispostaAI) -> dict:
    scheda = a_specie_in(risposta.scheda) if risposta.riconosciuta and risposta.scheda else None
    return {
        "riconosciuta": scheda is not None,
        "confidenza": risposta.confidenza if scheda else "bassa",
        "motivo_incertezza": _testo(risposta.motivo_incertezza),
        "consigli_foto": _testo(risposta.consigli_foto),
        "alternative": [a.strip() for a in risposta.alternative if a.strip()][:3],
        "scheda": scheda,
        "corrispondenza": corrispondenza(db, scheda) if scheda else None,
    }


# --- Funzioni usate dalle API ---


def identifica_da_foto(db: Session, foto: bytes, nota: str | None = None) -> dict:
    """Riconosce la pianta in una foto (qualsiasi formato accettato dall'app)."""
    jpeg = jpeg_per_ai(foto)
    risposta = chiama_strutturato(
        db,
        funzione="identifica",
        sistema=prompt.SISTEMA_SCHEDE,
        contenuto=[blocco_immagine(jpeg), {"type": "text", "text": prompt.istruzioni_identifica(nota)}],
        schema=RispostaAI,
    )
    return _risultato(db, risposta)


def scheda_da_nome(db: Session, nome: str) -> dict:
    """Scheda di cura di una specie a partire dal nome (quando non è nel catalogo)."""
    risposta = chiama_strutturato(
        db,
        funzione="scheda",
        sistema=prompt.SISTEMA_SCHEDE,
        contenuto=[{"type": "text", "text": prompt.istruzioni_scheda(nome)}],
        schema=RispostaAI,
    )
    return _risultato(db, risposta)
