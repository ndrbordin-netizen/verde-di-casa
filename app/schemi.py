"""Schemi Pydantic delle API: validano i dati in ingresso e definiscono quelli in uscita."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Valori ammessi per i campi a scelta
Esposizione = Literal["N", "S", "E", "O"]
Distanza = Literal["vicino", "medio", "lontano"]
Umidita = Literal["secca", "normale", "umida"]
Schermatura = Literal["nessuna", "tenda", "ostacolo"]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Casa ---

class CasaIn(Schema):
    citta: str | None = Field(default=None, max_length=120)
    latitudine: float | None = Field(default=None, ge=-90, le=90)
    longitudine: float | None = Field(default=None, ge=-180, le=180)
    # Clima della casa per stagione: temperatura media (°C) e umidità relativa (%)
    temperatura_inverno: float = Field(default=20.0, ge=0, le=40)
    umidita_inverno: int = Field(default=40, ge=5, le=100)
    temperatura_primavera: float = Field(default=21.0, ge=0, le=40)
    umidita_primavera: int = Field(default=50, ge=5, le=100)
    temperatura_estate: float = Field(default=26.0, ge=0, le=40)
    umidita_estate: int = Field(default=55, ge=5, le=100)
    temperatura_autunno: float = Field(default=20.0, ge=0, le=40)
    umidita_autunno: int = Field(default=50, ge=5, le=100)


class CasaOut(CasaIn):
    stagione_attuale: str  # inverno | primavera | estate | autunno
    guida_completata: bool = False


class GuidaIn(Schema):
    completata: bool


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


# --- Specie ---

Luce = Literal["diretta", "intensa", "media", "bassa"]
UmiditaSpecie = Literal["bassa", "media", "alta"]
NomeStagione = Literal["primavera", "estate", "autunno", "inverno"]


class EventoSpeciale(Schema):
    titolo: str = Field(min_length=1, max_length=120)
    descrizione: str = Field(default="", max_length=2000)


class SpecieIn(Schema):
    """Scheda di cura. I valori predefiniti sono quelli di una pianta verde "media"."""

    nome_comune: str = Field(min_length=1, max_length=120)
    nome_scientifico: str | None = Field(default=None, max_length=160)
    luce: Luce = "media"
    luce_note: str | None = None
    acqua_estate_giorni: int = Field(default=7, ge=1, le=90)
    acqua_inverno_giorni: int = Field(default=14, ge=1, le=120)
    acqua_note: str | None = None
    umidita: UmiditaSpecie = "media"
    umidita_note: str | None = None
    temperatura_minima: float | None = Field(default=12, ge=-20, le=30)
    concime_giorni: int | None = Field(default=21, ge=7, le=365)
    concime_stagioni: list[NomeStagione] = ["primavera", "estate"]
    concime_note: str | None = None
    rinvaso_mesi: int | None = Field(default=24, ge=6, le=120)
    rinvaso_note: str | None = None
    controllo_giorni: int = Field(default=14, ge=3, le=90)
    tossica_animali: bool | None = None
    tossicita_note: str | None = None
    ciclo_vita: str | None = None
    eventi_speciali: list[EventoSpeciale] = []


class SpecieCrea(SpecieIn):
    # "ai" quando la scheda è stata proposta dall'AI e confermata
    origine: Literal["manuale", "ai"] = "manuale"


class SpecieOut(SpecieIn):
    id: int
    origine: str
    chiave_catalogo: str | None = None
    numero_piante: int = 0


class RisultatoRicercaSpecie(BaseModel):
    tipo: Literal["salvata", "catalogo"]
    specie_id: int | None = None
    chiave: str | None = None
    nome_comune: str
    nome_scientifico: str | None = None


# --- Piante ---

class PiantaIn(Schema):
    nome: str = Field(min_length=1, max_length=80)
    specie_id: int
    stanza_id: int | None = None
    data_acquisto: date | None = None
    vaso_cm: int | None = Field(default=None, ge=1, le=300)
    terriccio: str | None = Field(default=None, max_length=120)
    note: str | None = None
    attiva: bool = True
    distanza_finestra: Distanza | None = None   # None = come la stanza
    schermatura: Schermatura = "nessuna"

    @field_validator("nome")
    @classmethod
    def pulisci_nome(cls, valore: str) -> str:
        valore = valore.strip()
        if not valore:
            raise ValueError("Il nome non può essere vuoto")
        return valore


class SpecieBreve(Schema):
    id: int
    nome_comune: str
    nome_scientifico: str | None = None
    tossica_animali: bool | None = None


class StanzaBreve(Schema):
    id: int
    nome: str
    esposizione: str
    distanza_finestra: str


class PiantaOut(PiantaIn):
    id: int
    foto: str | None = None
    lux_misurati: int | None = None
    luce_misurata_il: date | None = None
    creata_il: datetime
    specie: SpecieBreve
    stanza: StanzaBreve | None = None


# --- Diario fotografico ---

class FotoDiarioModifica(Schema):
    data: date
    nota: str | None = Field(default=None, max_length=2000)


class FotoDiarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pianta_id: int
    foto: str
    data: date
    nota: str | None = None


# --- Diagnosi AI ---

class DiagnosiOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pianta_id: int
    foto: str | None = None
    descrizione: str | None = None
    domande: list[str] = []
    risposte: list[str] = []
    stato_richiesta: str
    stato: str | None = None
    risultato: dict | None = None
    ricontrollo_il: date | None = None
    ricontrollata: bool = False
    creata_il: datetime
    completata_il: datetime | None = None


class RisposteDiagnosi(BaseModel):
    risposte: list[str] = Field(max_length=3)
