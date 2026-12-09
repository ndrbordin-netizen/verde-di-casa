"""Valutazione della luce nel punto in cui sta la pianta.

Due modi, il secondo prevale sul primo:
1. STIMA dalla posizione: esposizione della finestra, distanza della pianta dalla finestra
   e cosa c'è davanti (tenda, palazzo, balcone, alberi).
2. MISURA con una foto: ci si mette al posto della pianta, verso mezzogiorno, e si
   fotografa un foglio bianco appoggiato dove sta la pianta, in modo che riempia la foto.
   Dai dati di scatto salvati dal telefono (tempo, diaframma, ISO) si ricava quanta luce
   arriva sul foglio, in lux. Non è uno strumento di precisione, ma distingue bene
   poca, media e molta luce.

Come per il motore delle cure: modulo PURO, niente database né rete.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Livelli di luce, dal più scuro al più luminoso (stessi nomi della scheda della specie)
LIVELLI = ["bassa", "media", "intensa", "diretta"]
NOMI_LIVELLI = {
    "bassa": "poca luce",
    "media": "luce media",
    "intensa": "luce intensa",
    "diretta": "sole diretto",
}

# Lux misurati sul foglio verso mezzogiorno: soglie tra un livello e l'altro
LUX_MEDIA = 1000
LUX_INTENSA = 5000
LUX_DIRETTA = 20000

# Stima dalla posizione: livello per esposizione della finestra e distanza della pianta.
# A sud entra il sole per gran parte del giorno; a est e ovest per metà giornata;
# a nord mai, solo luce riflessa dal cielo.
STIMA_POSIZIONE = {
    "S": {"vicino": "diretta", "medio": "intensa", "lontano": "media"},
    "E": {"vicino": "intensa", "medio": "media", "lontano": "bassa"},
    "O": {"vicino": "intensa", "medio": "media", "lontano": "bassa"},
    "N": {"vicino": "media", "medio": "bassa", "lontano": "bassa"},
}
# Cosa c'è davanti alla finestra: ogni schermatura toglie un livello
SCHERMATURE = {
    "nessuna": "niente davanti",
    "tenda": "tenda chiara davanti",
    "ostacolo": "palazzo, balcone o alberi davanti",
}

# Foto del foglio bianco: costanti per passare dai dati di scatto ai lux
COSTANTE_ESPOSIMETRO = 12.5      # costante di taratura degli esposimetri (K)
RIFLESSIONE_FOGLIO = 0.85        # un foglio da stampante riflette circa l'85 % della luce
GRIGIO_MEDIO = 0.18              # luminosità a cui l'esposimetro porta la scena
LIMITI_CORREZIONE = (0.25, 4.0)  # correzione massima per foto più chiare o più scure del grigio
ORE_BUONE = (10, 16)             # fuori da queste ore la luce è più bassa del solito


def livello_da_lux(lux: float) -> str:
    if lux >= LUX_DIRETTA:
        return "diretta"
    if lux >= LUX_INTENSA:
        return "intensa"
    if lux >= LUX_MEDIA:
        return "media"
    return "bassa"


def stima_da_posizione(esposizione: str, distanza: str, schermatura: str = "nessuna") -> str:
    livello = STIMA_POSIZIONE.get(esposizione, STIMA_POSIZIONE["E"]).get(distanza, "media")
    if schermatura in ("tenda", "ostacolo"):
        livello = LIVELLI[max(0, LIVELLI.index(livello) - 1)]
    return livello


def lux_da_scatto(tempo_s: float, diaframma: float, iso: float, luminosita: float | None = None) -> float:
    """Luce che arriva su un foglio bianco fotografato, in lux.

    - tempo_s, diaframma, iso: dati di scatto della foto (EXIF)
    - luminosita: luminosità media del centro della foto, lineare da 0 a 1 (None = non nota).
      Il telefono cerca di rendere la scena "grigio medio"; se il foglio è venuto più
      chiaro o più scuro se ne tiene conto.
    """
    if tempo_s <= 0 or diaframma <= 0 or iso <= 0:
        raise ValueError("dati di scatto non validi")
    ev100 = math.log2(diaframma ** 2 / tempo_s) - math.log2(iso / 100)
    luminanza = (2 ** ev100) * COSTANTE_ESPOSIMETRO / 100          # cd/m² della scena
    if luminosita is not None and luminosita > 0:
        minimo, massimo = LIMITI_CORREZIONE
        luminanza *= min(max(luminosita / GRIGIO_MEDIO, minimo), massimo)
    # Superficie opaca: lux = π · luminanza / riflessione
    return math.pi * luminanza / RIFLESSIONE_FOGLIO


@dataclass
class ValutazioneLuce:
    ricevuta: str | None          # livello nel punto della pianta (None = non si sa)
    voluta: str                   # livello che vuole la specie
    origine: str                  # "misura" | "stima" | "nessuna"
    esito: str                    # "giusta" | "poca" | "troppa" | "sconosciuta"
    messaggio: str
    lux: int | None = None


def _messaggio_poca(voluta: str, ricevuta: str, esposizione: str | None) -> str:
    salto = LIVELLI.index(voluta) - LIVELLI.index(ricevuta)
    if salto >= 2:
        testo = (f"Qui riceve {NOMI_LIVELLI[ricevuta]}, ma vuole {NOMI_LIVELLI[voluta]}: troppo poca. "
                 "Crescerà poco, con foglie piccole e steli lunghi.")
    else:
        testo = (f"Qui riceve {NOMI_LIVELLI[ricevuta]}, ma preferisce {NOMI_LIVELLI[voluta]}: "
                 "un po' poca, crescerà più lentamente.")
    if esposizione == "N":
        return testo + " Se puoi, spostala in una stanza esposta a sud, est o ovest."
    return testo + " Se puoi, avvicinala alla finestra."


def valuta(
    voluta: str,
    esposizione: str | None,
    distanza: str | None,
    schermatura: str = "nessuna",
    lux_misurati: float | None = None,
    sole_forte: bool = True,
) -> ValutazioneLuce:
    """Confronta la luce nel punto della pianta con quella che vuole la specie.

    sole_forte: True in primavera ed estate, quando il sole diretto attraverso il vetro
    può bruciare le foglie delle piante da luce bassa o media.
    """
    if lux_misurati is not None:
        ricevuta, origine = livello_da_lux(lux_misurati), "misura"
    elif esposizione is not None:
        ricevuta, origine = stima_da_posizione(esposizione, distanza or "medio", schermatura), "stima"
    else:
        return ValutazioneLuce(None, voluta, "nessuna", "sconosciuta",
                               "Assegna la pianta a una stanza o misura la luce con una foto.")
    lux = round(lux_misurati) if lux_misurati is not None else None
    i_ricevuta, i_voluta = LIVELLI.index(ricevuta), LIVELLI.index(voluta)

    if i_ricevuta < i_voluta:
        return ValutazioneLuce(ricevuta, voluta, origine, "poca", _messaggio_poca(voluta, ricevuta, esposizione), lux)
    # Le piante da luce bassa o media non amano il sole diretto: può bruciare le foglie
    if ricevuta == "diretta" and voluta in ("bassa", "media"):
        if not sole_forte:
            return ValutazioneLuce(ricevuta, voluta, origine, "giusta",
                                   "Qui prende sole diretto: in questa stagione è debole e va bene, ma da "
                                   "primavera filtra la luce con una tenda chiara.", lux)
        return ValutazioneLuce(ricevuta, voluta, origine, "troppa",
                               "Qui prende sole diretto, che può bruciare le foglie: filtra la luce con una "
                               "tenda chiara o allontanala di un metro dalla finestra.", lux)
    if i_ricevuta == i_voluta:
        testo = f"Riceve {NOMI_LIVELLI[ricevuta]}, proprio quella che vuole."
    else:
        testo = f"Riceve {NOMI_LIVELLI[ricevuta]}: va bene, tollera anche più luce di quella minima."
    return ValutazioneLuce(ricevuta, voluta, origine, "giusta", testo, lux)
