"""Motore delle cure adattive.

Prende gli intervalli "di base" della specie e li corregge in base alla casa reale:
stagione, temperatura e umidità della casa, esposizione e posizione della stanza, vaso e meteo.

Regole del modulo:
- È PURO: niente database, niente rete, niente AI. Riceve dati, restituisce risultati.
  Così ogni regola si può testare con poche righe (vedi tests/test_motore_cure.py).
- Ogni correzione è un FATTORE che moltiplica l'intervallo in giorni:
    < 1  → intervallo più corto (cura più frequente)
    > 1  → intervallo più lungo
  ed è sempre accompagnata da una spiegazione leggibile, mostrata nell'app.
- I fattori si moltiplicano tra loro; il totale è limitato tra FATTORE_MINIMO e
  FATTORE_MASSIMO, per evitare risultati estremi quando molte regole vanno nella stessa
  direzione. Il risultato è arrotondato a giorni interi (minimo 1).

Per cambiare il comportamento dell'app basta modificare le costanti qui sotto.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

from app.cure.calendario import Stagione, stagione


class TipoAttivita(str, Enum):
    ANNAFFIATURA = "annaffiatura"
    CONCIMAZIONE = "concimazione"
    CONTROLLO = "controllo"
    RINVASO = "rinvaso"


# ---------------------------------------------------------------------------
# Costanti delle regole (i "numeri" del motore, tutti in un posto solo)
# ---------------------------------------------------------------------------

FATTORE_MINIMO = 0.5
FATTORE_MASSIMO = 2.0

# Clima della casa nella stagione in corso (valori inseriti nella pagina Casa).
# Temperatura media: più fa caldo, più in fretta asciuga il terriccio.
SOGLIA_CASA_CALDA = 26.0      # da 26 °C in su
SOGLIA_CASA_TIEPIDA = 23.0    # da 23 a 26 °C
SOGLIA_CASA_FRESCA = 18.0     # sotto i 18 °C
FATTORE_CASA_CALDA = 0.85
FATTORE_CASA_TIEPIDA = 0.95
FATTORE_CASA_FRESCA = 1.15
# Umidità dell'aria: aria secca asciuga prima la terra, aria umida la tiene bagnata più a lungo
SOGLIA_ARIA_SECCA = 40        # sotto il 40 %
SOGLIA_ARIA_UMIDA = 60        # sopra il 60 %
FATTORE_ARIA_SECCA = 0.85
FATTORE_ARIA_UMIDA = 1.15
# Le piante che amano l'umidità soffrono già sotto questa soglia (solo consiglio)
SOGLIA_UMIDITA_PIANTE_TROPICALI = 50

# Termosifone vicino alla pianta: conta in inverno, quando i termosifoni sono accesi
FATTORE_TERMOSIFONE = 0.80

# Esposizione della finestra: a sud entra più sole (e calore), a nord molto meno.
# A ovest il sole arriva nelle ore più calde del pomeriggio, a est al mattino.
FATTORE_ESPOSIZIONE = {"S": 0.90, "O": 0.95, "E": 1.00, "N": 1.10}

# Distanza dalla finestra: vicino al vetro più luce e calore, lontano meno
FATTORE_DISTANZA = {"vicino": 0.95, "medio": 1.00, "lontano": 1.10}

# Umidità della stanza rispetto al resto della casa (ritocco: il grosso lo fa il clima della casa)
FATTORE_UMIDITA_STANZA = {"secca": 0.90, "normale": 1.00, "umida": 1.10}

# Vaso: poca terra asciuga in fretta, tanta terra trattiene l'acqua più a lungo
VASO_PICCOLO_CM = 12
VASO_GRANDE_CM = 30
FATTORE_VASO_PICCOLO = 0.90
FATTORE_VASO_GRANDE = 1.10

# Meteo (non in inverno: con i termosifoni accesi la temperatura in casa non dipende
# da quella esterna). Media delle massime dei prossimi giorni.
GIORNI_METEO = 3
SOGLIA_CALDO_FORTE = 32.0
SOGLIA_CALDO = 28.0
SOGLIA_FRESCO = 15.0
FATTORE_CALDO_FORTE = 0.80
FATTORE_CALDO = 0.90
FATTORE_FRESCO = 1.10

# Concime: in una stanza poco luminosa la pianta cresce piano e consuma meno nutrienti
FATTORE_CONCIME_POCA_LUCE = 1.25

# Controllo: l'aria secca (casa secca o termosifone vicino in inverno) favorisce
# ragnetto rosso e cocciniglia, quindi conviene controllare più spesso
FATTORE_CONTROLLO_ARIA_SECCA = 0.75

# Rinvaso: si fa in primavera (mesi di marzo, aprile, maggio)
MESI_RINVASO = (3, 4, 5)

ORDINE_STAGIONI = [Stagione.PRIMAVERA, Stagione.ESTATE, Stagione.AUTUNNO, Stagione.INVERNO]
INIZIO_STAGIONE = {  # (mese, giorno) di inizio di ogni stagione, come in calendario.stagione()
    Stagione.PRIMAVERA: (3, 1),
    Stagione.ESTATE: (6, 1),
    Stagione.AUTUNNO: (9, 1),
    Stagione.INVERNO: (12, 1),
}


# ---------------------------------------------------------------------------
# Dati in ingresso
# ---------------------------------------------------------------------------

@dataclass
class DatiSpecie:
    luce: str = "media"                 # diretta | intensa | media | bassa
    acqua_estate_giorni: int = 7
    acqua_inverno_giorni: int = 14
    umidita: str = "media"              # bassa | media | alta
    temperatura_minima: float | None = None
    concime_giorni: int | None = 21
    concime_stagioni: list[str] = field(default_factory=lambda: ["primavera", "estate"])
    rinvaso_mesi: int | None = 24
    controllo_giorni: int = 14


@dataclass
class DatiStanza:
    esposizione: str = "E"              # N | S | E | O
    distanza_finestra: str = "medio"    # vicino | medio | lontano
    termosifone_vicino: bool = False
    umidita: str = "normale"            # secca | normale | umida


@dataclass
class GiornoPrevisto:
    data: date
    t_max: float | None = None
    t_min: float | None = None
    umidita: float | None = None


@dataclass
class Contesto:
    """La situazione "di oggi" della casa."""

    giorno: date
    # Clima della casa nella stagione in corso; None = non indicato (nessuna correzione)
    temperatura_casa: float | None = None
    umidita_casa: float | None = None
    previsioni: list[GiornoPrevisto] | None = None  # None = meteo non disponibile


# ---------------------------------------------------------------------------
# Risultati
# ---------------------------------------------------------------------------

@dataclass
class Correzione:
    fattore: float
    motivo: str

    @property
    def percentuale(self) -> int:
        """Effetto sull'intervallo in %, es. 0.85 → -15 (cioè 15% più frequente)."""
        return round((self.fattore - 1) * 100)


@dataclass
class Intervallo:
    tipo: TipoAttivita
    giorni_base: int
    giorni: int
    correzioni: list[Correzione] = field(default_factory=list)
    nota_base: str = ""          # da dove viene il valore di base
    sospeso: bool = False        # es. concime in inverno
    motivo_sospensione: str = ""
    limitato: bool = False       # True se il fattore totale è stato contenuto nei limiti


# ---------------------------------------------------------------------------
# Funzioni di supporto
# ---------------------------------------------------------------------------

def _combina(base: int, correzioni: list[Correzione]) -> tuple[int, bool]:
    """Applica le correzioni a un intervallo base. Restituisce (giorni, limitato)."""
    totale = 1.0
    for c in correzioni:
        totale *= c.fattore
    limitato_totale = min(max(totale, FATTORE_MINIMO), FATTORE_MASSIMO)
    giorni = max(1, round(base * limitato_totale))
    return giorni, limitato_totale != totale


def _media_massime(contesto: Contesto) -> float | None:
    """Media delle temperature massime dei prossimi GIORNI_METEO giorni (da oggi)."""
    if not contesto.previsioni:
        return None
    valori = [
        g.t_max for g in contesto.previsioni
        if g.t_max is not None and contesto.giorno <= g.data < contesto.giorno + timedelta(days=GIORNI_METEO)
    ]
    if not valori:
        return None
    return sum(valori) / len(valori)


def stanza_poco_luminosa(stanza: DatiStanza | None) -> bool:
    """Esposta a nord oppure lontana dalla finestra."""
    return stanza is not None and (stanza.esposizione == "N" or stanza.distanza_finestra == "lontano")


def termosifoni_accesi(contesto: Contesto) -> bool:
    """I termosifoni contano in inverno (dicembre-febbraio)."""
    return stagione(contesto.giorno) is Stagione.INVERNO


def aria_secca_da_termosifone(stanza: DatiStanza | None, contesto: Contesto) -> bool:
    return stanza is not None and stanza.termosifone_vicino and termosifoni_accesi(contesto)


def casa_secca(contesto: Contesto) -> bool:
    return contesto.umidita_casa is not None and contesto.umidita_casa < SOGLIA_ARIA_SECCA


def correzioni_clima(contesto: Contesto) -> list[Correzione]:
    """Correzioni dovute a temperatura e umidità della casa nella stagione in corso."""
    correzioni: list[Correzione] = []
    t, u = contesto.temperatura_casa, contesto.umidita_casa
    if t is not None:
        if t >= SOGLIA_CASA_CALDA:
            correzioni.append(Correzione(FATTORE_CASA_CALDA, f"casa calda ({t:.0f} °C): la terra asciuga in fretta"))
        elif t >= SOGLIA_CASA_TIEPIDA:
            correzioni.append(Correzione(FATTORE_CASA_TIEPIDA, f"casa tiepida ({t:.0f} °C)"))
        elif t < SOGLIA_CASA_FRESCA:
            correzioni.append(Correzione(FATTORE_CASA_FRESCA, f"casa fresca ({t:.0f} °C): la terra asciuga lentamente"))
    if u is not None:
        if u < SOGLIA_ARIA_SECCA:
            correzioni.append(Correzione(FATTORE_ARIA_SECCA, f"aria secca in casa ({u:.0f} %)"))
        elif u > SOGLIA_ARIA_UMIDA:
            correzioni.append(Correzione(FATTORE_ARIA_UMIDA, f"aria umida in casa ({u:.0f} %): la terra resta bagnata più a lungo"))
    return correzioni


# ---------------------------------------------------------------------------
# Annaffiatura
# ---------------------------------------------------------------------------

def base_acqua(specie: DatiSpecie, giorno: date) -> tuple[int, str]:
    """Intervallo di base per la stagione.

    La scheda della specie ha un valore estivo e uno invernale (già diversi tra loro: è
    la correzione stagionale principale). In primavera e autunno, stagioni di passaggio,
    si usa la media dei due.
    """
    s = stagione(giorno)
    if s is Stagione.ESTATE:
        return specie.acqua_estate_giorni, "valore estivo della specie"
    if s is Stagione.INVERNO:
        return specie.acqua_inverno_giorni, "valore invernale della specie"
    media = round((specie.acqua_estate_giorni + specie.acqua_inverno_giorni) / 2)
    return media, f"{s.value}: media tra valore estivo e invernale"


def intervallo_annaffiatura(
    specie: DatiSpecie, stanza: DatiStanza | None, contesto: Contesto, vaso_cm: int | None = None
) -> Intervallo:
    base, nota = base_acqua(specie, contesto.giorno)
    correzioni: list[Correzione] = []

    # Regola 1 - Temperatura e umidità della casa nella stagione in corso
    correzioni.extend(correzioni_clima(contesto))
    # Regola 2 - Termosifone vicino (conta in inverno, quando è acceso)
    if aria_secca_da_termosifone(stanza, contesto):
        correzioni.append(Correzione(FATTORE_TERMOSIFONE, "termosifone vicino: calore diretto sul vaso"))

    if stanza:
        # Regola 3 - Esposizione della finestra
        f = FATTORE_ESPOSIZIONE.get(stanza.esposizione, 1.0)
        if f != 1.0:
            nomi = {"S": "a sud: più sole e calore", "O": "a ovest: sole caldo del pomeriggio",
                    "N": "a nord: poca luce, la terra asciuga più lentamente"}
            correzioni.append(Correzione(f, "stanza esposta " + nomi[stanza.esposizione]))

        # Regola 4 - Distanza dalla finestra
        f = FATTORE_DISTANZA.get(stanza.distanza_finestra, 1.0)
        if f != 1.0:
            testo = "vicino alla finestra" if stanza.distanza_finestra == "vicino" else "lontano dalla finestra"
            correzioni.append(Correzione(f, testo))

        # Regola 5 - Umidità della stanza rispetto al resto della casa
        f = FATTORE_UMIDITA_STANZA.get(stanza.umidita, 1.0)
        if f != 1.0:
            testo = "stanza più secca del resto della casa" if stanza.umidita == "secca" else "stanza più umida del resto della casa"
            correzioni.append(Correzione(f, testo))

    # Regola 6 - Dimensione del vaso
    if vaso_cm:
        if vaso_cm < VASO_PICCOLO_CM:
            correzioni.append(Correzione(FATTORE_VASO_PICCOLO, f"vaso piccolo ({vaso_cm} cm): poca terra"))
        elif vaso_cm >= VASO_GRANDE_CM:
            correzioni.append(Correzione(FATTORE_VASO_GRANDE, f"vaso grande ({vaso_cm} cm): tanta terra"))

    # Regola 7 - Meteo dei prossimi giorni, tranne in inverno
    if not termosifoni_accesi(contesto):
        media = _media_massime(contesto)
        if media is not None:
            if media >= SOGLIA_CALDO_FORTE:
                correzioni.append(Correzione(FATTORE_CALDO_FORTE, f"caldo forte previsto (massime medie {media:.0f}°C)"))
            elif media >= SOGLIA_CALDO:
                correzioni.append(Correzione(FATTORE_CALDO, f"caldo previsto (massime medie {media:.0f}°C)"))
            elif media <= SOGLIA_FRESCO:
                correzioni.append(Correzione(FATTORE_FRESCO, f"giornate fresche previste (massime medie {media:.0f}°C)"))

    giorni, limitato = _combina(base, correzioni)
    return Intervallo(TipoAttivita.ANNAFFIATURA, base, giorni, correzioni, nota, limitato=limitato)


# ---------------------------------------------------------------------------
# Concimazione
# ---------------------------------------------------------------------------

def prossimo_inizio_stagione(giorno: date, stagioni: list[str]) -> date | None:
    """Primo giorno della prossima stagione (dopo `giorno`) tra quelle indicate."""
    candidati = []
    for nome in stagioni:
        s = Stagione(nome)
        mese, g = INIZIO_STAGIONE[s]
        inizio = date(giorno.year, mese, g)
        if inizio <= giorno:
            inizio = date(giorno.year + 1, mese, g)
        candidati.append(inizio)
    return min(candidati) if candidati else None


def intervallo_concimazione(specie: DatiSpecie, stanza: DatiStanza | None, contesto: Contesto) -> Intervallo | None:
    """None se la specie non ha bisogno di concime."""
    if not specie.concime_giorni:
        return None
    base = specie.concime_giorni
    s = stagione(contesto.giorno)

    # Regola 1 - Fuori dalle stagioni di crescita il concime si sospende
    if s.value not in specie.concime_stagioni:
        ripresa = prossimo_inizio_stagione(contesto.giorno, specie.concime_stagioni)
        motivo = f"in {s.value} il concime è sospeso"
        if ripresa:
            motivo += f": riprende in {stagione(ripresa).value}"
        return Intervallo(TipoAttivita.CONCIMAZIONE, base, base, [], "valore della specie",
                          sospeso=True, motivo_sospensione=motivo)

    correzioni: list[Correzione] = []
    # Regola 2 - Poca luce: crescita lenta, meno concime
    if stanza_poco_luminosa(stanza):
        correzioni.append(Correzione(FATTORE_CONCIME_POCA_LUCE, "stanza poco luminosa: crescita più lenta"))

    giorni, limitato = _combina(base, correzioni)
    return Intervallo(TipoAttivita.CONCIMAZIONE, base, giorni, correzioni, "valore della specie", limitato=limitato)


# ---------------------------------------------------------------------------
# Controllo generale
# ---------------------------------------------------------------------------

def intervallo_controllo(specie: DatiSpecie, stanza: DatiStanza | None, contesto: Contesto) -> Intervallo:
    base = specie.controllo_giorni
    correzioni: list[Correzione] = []
    # Regola 1 - Aria secca: più rischio di parassiti
    if aria_secca_da_termosifone(stanza, contesto):
        correzioni.append(Correzione(FATTORE_CONTROLLO_ARIA_SECCA,
                                     "termosifone acceso vicino: rischio di ragnetto rosso e cocciniglia"))
    elif casa_secca(contesto):
        correzioni.append(Correzione(FATTORE_CONTROLLO_ARIA_SECCA,
                                     "aria secca in casa: rischio di ragnetto rosso e cocciniglia"))
    giorni, limitato = _combina(base, correzioni)
    return Intervallo(TipoAttivita.CONTROLLO, base, giorni, correzioni, "valore della specie", limitato=limitato)


# ---------------------------------------------------------------------------
# Rinvaso
# ---------------------------------------------------------------------------

def aggiungi_mesi(giorno: date, mesi: int) -> date:
    """Somma mesi a una data; se il giorno non esiste (es. 31 aprile) usa l'ultimo del mese."""
    mese_totale = giorno.month - 1 + mesi
    anno, mese = giorno.year + mese_totale // 12, mese_totale % 12 + 1
    for g in (giorno.day, 30, 29, 28):
        try:
            return date(anno, mese, g)
        except ValueError:
            continue
    raise ValueError("data non valida")  # non succede mai


def _prossima_primavera(giorno: date) -> date:
    """Il giorno stesso se è in primavera, altrimenti il 1° marzo successivo."""
    if giorno.month in MESI_RINVASO:
        return giorno
    if giorno.month < MESI_RINVASO[0]:
        return date(giorno.year, MESI_RINVASO[0], 1)
    return date(giorno.year + 1, MESI_RINVASO[0], 1)


def data_rinvaso(specie: DatiSpecie, riferimento: date, oggi: date | None = None) -> date | None:
    """Quando rinvasare: `riferimento` (ultimo rinvaso o acquisto) + mesi della specie,
    spostato alla primavera successiva se cade in un'altra stagione.

    Regola: il rinvaso si fa in primavera, quando la pianta riprende a crescere e
    ricostruisce in fretta le radici. Se la scadenza cade tra giugno e dicembre si
    rimanda al 1° marzo dell'anno dopo; se cade a gennaio o febbraio, al 1° marzo
    dello stesso anno.
    Se la scadenza è già passata e oggi NON è primavera, non ha senso segnalarla "in
    ritardo" in pieno inverno: si sposta alla prossima primavera.
    """
    if not specie.rinvaso_mesi:
        return None
    scadenza = _prossima_primavera(aggiungi_mesi(riferimento, specie.rinvaso_mesi))
    if oggi is not None and scadenza < oggi and oggi.month not in MESI_RINVASO:
        scadenza = _prossima_primavera(oggi)
    return scadenza


# ---------------------------------------------------------------------------
# Consigli (non cambiano le date, ma vengono mostrati nella scheda della pianta)
# ---------------------------------------------------------------------------

def consigli(specie: DatiSpecie, stanza: DatiStanza | None, contesto: Contesto) -> list[str]:
    elenco: list[str] = []
    s = stagione(contesto.giorno)

    if stanza is None:
        elenco.append("Assegna la pianta a una stanza: le cure verranno adattate alla sua posizione.")
        return elenco

    # Luce insufficiente per piante che vogliono molta luce
    if specie.luce in ("diretta", "intensa") and stanza_poco_luminosa(stanza):
        elenco.append("Questa pianta ama molta luce: in questa posizione potrebbe crescere poco o perdere colore. "
                      "Se puoi, avvicinala a una finestra luminosa.")

    # Sole diretto estivo su piante da luce media o bassa
    if (specie.luce in ("media", "bassa") and stanza.esposizione in ("S", "O")
            and stanza.distanza_finestra == "vicino" and s in (Stagione.PRIMAVERA, Stagione.ESTATE)):
        elenco.append("Il sole diretto attraverso il vetro può bruciare le foglie: filtra la luce con una tenda "
                      "o allontanala di un metro.")

    # Freddo in casa per piante delicate
    if (specie.temperatura_minima is not None and contesto.temperatura_casa is not None
            and contesto.temperatura_casa < specie.temperatura_minima):
        elenco.append(f"In casa ci sono circa {contesto.temperatura_casa:.0f} °C, ma questa pianta sopporta al minimo "
                      f"{specie.temperatura_minima:.0f} °C: mettila nella stanza più calda.")

    # Umidità: specie che la vogliono alta in aria secca
    umidita_bassa = (contesto.umidita_casa is not None and contesto.umidita_casa < SOGLIA_UMIDITA_PIANTE_TROPICALI)
    if specie.umidita == "alta" and (stanza.umidita == "secca" or umidita_bassa
                                     or aria_secca_da_termosifone(stanza, contesto)):
        elenco.append("Ha bisogno di aria umida: metti il vaso su un sottovaso con argilla espansa bagnata "
                      "o raggruppala con altre piante.")

    # Termosifone acceso vicino
    if aria_secca_da_termosifone(stanza, contesto):
        elenco.append("Il termosifone vicino scalda e secca il vaso: se possibile allontanala di almeno un metro.")

    # Notti fredde vicino al vetro
    if (specie.temperatura_minima is not None and contesto.previsioni and stanza.distanza_finestra == "vicino"):
        fine = contesto.giorno + timedelta(days=GIORNI_METEO)
        minime = [g.t_min for g in contesto.previsioni
                  if g.t_min is not None and contesto.giorno <= g.data < fine]
        if minime and min(minime) <= 0:
            elenco.append(f"Previste minime fino a {min(minime):.0f}°C: di notte il vetro si raffredda molto, "
                          f"allontanala dalla finestra (sopporta al minimo {specie.temperatura_minima:.0f}°C).")
    return elenco


# ---------------------------------------------------------------------------
# Tutto insieme
# ---------------------------------------------------------------------------

@dataclass
class PianoCure:
    intervalli: dict[TipoAttivita, Intervallo]   # rinvaso escluso (si calcola per data)
    consigli: list[str]


def calcola_piano(
    specie: DatiSpecie, stanza: DatiStanza | None, contesto: Contesto, vaso_cm: int | None = None
) -> PianoCure:
    intervalli = {
        TipoAttivita.ANNAFFIATURA: intervallo_annaffiatura(specie, stanza, contesto, vaso_cm),
        TipoAttivita.CONTROLLO: intervallo_controllo(specie, stanza, contesto),
    }
    concime = intervallo_concimazione(specie, stanza, contesto)
    if concime:
        intervalli[TipoAttivita.CONCIMAZIONE] = concime
    return PianoCure(intervalli, consigli(specie, stanza, contesto))
