"""Schemi Pydantic delle API: validano i dati in ingresso e definiscono quelli in uscita."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.cure.calendario import leggi_mese_giorno

# Valori ammessi per i campi a scelta
Esposizione = Literal["N", "S", "E", "O"]
Distanza = Literal["vicino", "medio", "lontano"]
Umidita = Literal["secca", "normale", "umida"]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Casa ---

class CasaIn(Schema):
    citta: str | None = Field(default=None, max_length=120)
    latitudine: float | None = Field(default=None, ge=-90, le=90)
    longitudine: float | None = Field(default=None, ge=-180, le=180)
    riscaldamento_inizio: str = "10-15"
    riscaldamento_fine: str = "04-15"

    @field_validator("riscaldamento_inizio", "riscaldamento_fine")
    @classmethod
    def controlla_data(cls, valore: str) -> str:
        mese, giorno = leggi_mese_giorno(valore)  # solleva ValueError se non valida
        return f"{mese:02d}-{giorno:02d}"


class CasaOut(CasaIn):
    riscaldamento_acceso_oggi: bool = False


# --- Stanze ---

class StanzaIn(Schema):
    nome: str = Field(min_length=1, max_length=80)
    esposizione: Esposizione
    distanza_finestra: Distanza = "medio"
    termosifone_vicino: bool = False
    umidita: Umidita = "normale"
    note: str | None = None

    @field_validator("nome")
    @classmethod
    def pulisci_nome(cls, valore: str) -> str:
        valore = valore.strip()
        if not valore:
            raise ValueError("Il nome non può essere vuoto")
        return valore


class StanzaOut(StanzaIn):
    id: int
    creata_il: datetime
    numero_piante: int = 0
