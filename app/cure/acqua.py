"""Quanta acqua dare a ogni annaffiatura.

Il calcolo è volutamente semplice e prudente:
1. volume di terra nel vaso, ricavato dal diametro (vaso alto più o meno quanto è largo
   e un po' più stretto sul fondo);
2. una parte di quel volume, che dipende da quanto beve la specie: chi vuole acqua spesso
   (ogni settimana d'estate) ne riceve di più, le succulente molto meno;
3. meno acqua in inverno e nelle stagioni di passaggio, quando la pianta cresce poco.

Il risultato è arrotondato a 50 ml ed è un'indicazione: conta di più il metodo
(versare piano finché esce un po' d'acqua dai fori, poi svuotare il sottovaso).

Modulo PURO, come il motore delle cure.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.cure.calendario import Stagione, stagione
from app.cure.motore import DatiSpecie

# Volume di terra in litri ≈ FORMA_VASO · diametro³ (diametro in cm, risultato /1000)
FORMA_VASO = 0.65
# Parte del volume di terra da bagnare, per tipo di pianta (giorni tra le annaffiature in estate)
PARTE_ASSETATE = 0.25        # fino a 7 giorni: pothos, felci, calathea...
PARTE_NORMALI = 0.20         # da 8 a 13 giorni
PARTE_SUCCULENTE = 0.12      # da 14 giorni in su: succulente, cactus, zamioculcas, sansevieria
GIORNI_ASSETATE = 7
GIORNI_SUCCULENTE = 14
FATTORE_STAGIONE = {
    Stagione.ESTATE: 1.00,
    Stagione.PRIMAVERA: 0.85,
    Stagione.AUTUNNO: 0.85,
    Stagione.INVERNO: 0.70,
}
ARROTONDAMENTO_ML = 50
BICCHIERE_ML = 200

METODO_NORMALE = ("Versa piano su tutta la terra finché un filo d'acqua esce dai fori; "
                  "dopo 15 minuti svuota il sottovaso.")
METODO_SUCCULENTE = ("Annaffia solo quando la terra è asciutta in tutto il vaso. Versa piano e dopo "
                     "15 minuti svuota il sottovaso: le radici non devono restare nell'acqua.")


@dataclass
class QuantitaAcqua:
    ml: int
    testo: str      # es. "circa 450 ml (2 bicchieri)"
    metodo: str


def succulenta(specie: DatiSpecie) -> bool:
    return specie.acqua_estate_giorni >= GIORNI_SUCCULENTE


def litri_di_terra(vaso_cm: int) -> float:
    return FORMA_VASO * vaso_cm ** 3 / 1000


def _bicchieri(ml: int) -> str:
    mezzi = max(1, round(ml / BICCHIERE_ML * 2))
    interi, mezzo = divmod(mezzi, 2)
    if interi == 0:
        return "mezzo bicchiere"
    testo = "1 bicchiere" if interi == 1 else f"{interi} bicchieri"
    return testo + (" e mezzo" if mezzo else "")


def testo_quantita(ml: int) -> str:
    if ml >= 1000:
        litri = f"{ml / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"circa {litri} {'litro' if litri == '1' else 'litri'}"
    return f"circa {ml} ml ({_bicchieri(ml)})"


def quantita_acqua(specie: DatiSpecie, vaso_cm: int | None, giorno: date) -> QuantitaAcqua | None:
    """None se il diametro del vaso non è indicato."""
    if not vaso_cm:
        return None
    if succulenta(specie):
        parte = PARTE_SUCCULENTE
    elif specie.acqua_estate_giorni <= GIORNI_ASSETATE:
        parte = PARTE_ASSETATE
    else:
        parte = PARTE_NORMALI
    ml_esatti = litri_di_terra(vaso_cm) * 1000 * parte * FATTORE_STAGIONE[stagione(giorno)]
    ml = max(ARROTONDAMENTO_ML, round(ml_esatti / ARROTONDAMENTO_ML) * ARROTONDAMENTO_ML)
    return QuantitaAcqua(ml, testo_quantita(ml), METODO_SUCCULENTE if succulenta(specie) else METODO_NORMALE)
