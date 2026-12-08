"""Catalogo iniziale delle specie (app/dati/catalogo_specie.json).

Il catalogo è di sola lettura: quando scegli una specie del catalogo ne viene creata
una copia nella tabella `specie`, che poi puoi correggere liberamente.
Così l'app funziona anche senza AI per le piante più comuni.
"""

import json
import unicodedata
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import CARTELLA_PROGETTO
from app.modelli import Specie

FILE_CATALOGO = CARTELLA_PROGETTO / "app" / "dati" / "catalogo_specie.json"

# Campi del catalogo che corrispondono a colonne della tabella specie
CAMPI_SCHEDA = (
    "nome_comune", "nome_scientifico", "luce", "luce_note", "acqua_estate_giorni",
    "acqua_inverno_giorni", "acqua_note", "umidita", "umidita_note", "temperatura_minima",
    "concime_giorni", "concime_stagioni", "concime_note", "rinvaso_mesi", "rinvaso_note",
    "controllo_giorni", "tossica_animali", "tossicita_note", "ciclo_vita", "eventi_speciali",
)


@lru_cache
def catalogo() -> list[dict]:
    with open(FILE_CATALOGO, encoding="utf-8") as file:
        return json.load(file)


def voce_catalogo(chiave: str) -> dict | None:
    return next((v for v in catalogo() if v["chiave"] == chiave), None)


def normalizza(testo: str) -> str:
    """Minuscolo e senza accenti: "Spatifillo" e "spatifìllo" si trovano allo stesso modo."""
    testo = unicodedata.normalize("NFKD", testo.lower())
    return "".join(c for c in testo if not unicodedata.combining(c)).strip()


def cerca_nel_catalogo(testo: str, limite: int = 10) -> list[dict]:
    """Cerca per nome comune, scientifico o nomi alternativi. Prima chi inizia col testo."""
    cercato = normalizza(testo)
    if not cercato:
        return []
    inizia, contiene = [], []
    for voce in catalogo():
        nomi = [voce["nome_comune"], voce["nome_scientifico"] or "", *voce.get("altri_nomi", [])]
        nomi = [normalizza(n) for n in nomi]
        if any(n.startswith(cercato) for n in nomi):
            inizia.append(voce)
        elif any(cercato in n for n in nomi):
            contiene.append(voce)
    return (inizia + contiene)[:limite]


def specie_da_catalogo(db: Session, chiave: str) -> Specie | None:
    """Restituisce la specie già creata da questa voce del catalogo, o la crea ora."""
    esistente = db.scalars(select(Specie).where(Specie.chiave_catalogo == chiave)).first()
    if esistente:
        return esistente
    voce = voce_catalogo(chiave)
    if voce is None:
        return None
    specie = Specie(origine="catalogo", chiave_catalogo=chiave, **{c: voce.get(c) for c in CAMPI_SCHEDA})
    db.add(specie)
    db.commit()
    return specie
