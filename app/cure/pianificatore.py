"""Pianificatore: collega il motore delle cure (puro) al database.

Per ogni pianta legge specie, stanza, storico delle attività e situazione della casa
(clima della stagione, meteo), chiede al motore gli intervalli corretti e calcola le date:

    prossima scadenza = ultima volta che è stata fatta + intervallo corretto di oggi

Se un'attività non è mai stata registrata si parte dal giorno in cui la pianta è stata
aggiunta all'app (per il rinvaso: dalla data di acquisto, se c'è).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cure import luce, motore
from app.cure.acqua import QuantitaAcqua, quantita_acqua
from app.cure.calendario import CLIMA_PREDEFINITO, Stagione, stagione
from app.cure.motore import Contesto, DatiSpecie, DatiStanza, GiornoPrevisto, Intervallo, TipoAttivita
from app.modelli import Attivita, Casa, Diagnosi, Pianta
from app.servizi import meteo
from app.servizi.tempo import fuso


@dataclass
class Scadenza:
    pianta: Pianta
    tipo: TipoAttivita
    data: date | None                 # None se sospesa
    ultima: date | None               # ultima volta fatta
    intervallo: Intervallo | None     # None per il rinvaso (si calcola a mesi)
    stato: str                        # in_ritardo | oggi | prossima | sospesa
    giorni_ritardo: int = 0
    quantita: QuantitaAcqua | None = None   # solo annaffiatura: quanta acqua dare


@dataclass
class CurePianta:
    scadenze: list[Scadenza]
    consigli: list[str] = field(default_factory=list)
    luce: luce.ValutazioneLuce | None = None


ORDINE_TIPI = [TipoAttivita.ANNAFFIATURA, TipoAttivita.CONCIMAZIONE, TipoAttivita.CONTROLLO, TipoAttivita.RINVASO]


# --- Conversione dal database ai dati del motore ---

def dati_specie(pianta: Pianta) -> DatiSpecie:
    s = pianta.specie
    return DatiSpecie(
        luce=s.luce, acqua_estate_giorni=s.acqua_estate_giorni, acqua_inverno_giorni=s.acqua_inverno_giorni,
        umidita=s.umidita, temperatura_minima=s.temperatura_minima, concime_giorni=s.concime_giorni,
        concime_stagioni=list(s.concime_stagioni or []), rinvaso_mesi=s.rinvaso_mesi,
        controllo_giorni=s.controllo_giorni,
    )


def distanza_pianta(pianta: Pianta) -> str | None:
    """Distanza della pianta dalla finestra: la sua, se indicata, altrimenti quella della stanza."""
    if pianta.distanza_finestra:
        return pianta.distanza_finestra
    return pianta.stanza.distanza_finestra if pianta.stanza else None


def valuta_luce(pianta: Pianta, giorno: date) -> luce.ValutazioneLuce:
    st = pianta.stanza
    return luce.valuta(
        voluta=pianta.specie.luce,
        esposizione=st.esposizione if st else None,
        distanza=distanza_pianta(pianta),
        schermatura=pianta.schermatura or "nessuna",
        lux_misurati=pianta.lux_misurati,
        sole_forte=stagione(giorno) in (Stagione.PRIMAVERA, Stagione.ESTATE),
    )


def dati_stanza(pianta: Pianta, livello_luce: str | None = None) -> DatiStanza | None:
    """Dati della stanza visti dal punto della pianta (distanza dalla finestra e luce)."""
    st = pianta.stanza
    if st is None:
        return None
    return DatiStanza(esposizione=st.esposizione, distanza_finestra=distanza_pianta(pianta),
                      termosifone_vicino=st.termosifone_vicino, umidita=st.umidita, luce=livello_luce)


def contesto(db: Session, giorno: date, con_meteo: bool = True) -> Contesto:
    """Situazione della casa nel giorno indicato: clima della stagione e previsioni meteo."""
    casa = db.get(Casa, 1)
    s = stagione(giorno)
    temperatura, umidita = casa.clima(s.value) if casa else CLIMA_PREDEFINITO[s]
    previsioni = None
    if con_meteo and casa and casa.latitudine is not None and casa.longitudine is not None:
        prev = meteo.previsioni(db, casa.latitudine, casa.longitudine)
        if prev:
            previsioni = [GiornoPrevisto(g.data, g.t_max, g.t_min, g.umidita) for g in prev.giorni]
    return Contesto(giorno=giorno, temperatura_casa=temperatura, umidita_casa=umidita, previsioni=previsioni)


# --- Calcolo delle scadenze ---

def _data_locale_creazione(pianta: Pianta) -> date:
    creata = pianta.creata_il
    if creata.tzinfo is None:  # SQLite: data senza fuso, salvata in UTC
        creata = creata.replace(tzinfo=timezone.utc)
    return creata.astimezone(fuso()).date()


def ultime_attivita(db: Session, pianta_id: int) -> dict[str, date]:
    """Data dell'ultima attività registrata per ogni tipo."""
    ultime: dict[str, date] = {}
    righe = db.execute(
        select(Attivita.tipo, Attivita.data).where(Attivita.pianta_id == pianta_id).order_by(Attivita.data)
    ).all()
    for tipo, data in righe:
        ultime[tipo] = data  # ordinate per data: resta la più recente
    return ultime


def _stato(data: date, oggi: date) -> tuple[str, int]:
    if data < oggi:
        return "in_ritardo", (oggi - data).days
    if data == oggi:
        return "oggi", 0
    return "prossima", 0


def cure_pianta(db: Session, pianta: Pianta, ctx: Contesto) -> CurePianta:
    oggi = ctx.giorno
    specie = dati_specie(pianta)
    valutazione = valuta_luce(pianta, oggi)
    stanza = dati_stanza(pianta, valutazione.ricevuta)
    piano = motore.calcola_piano(specie, stanza, ctx, pianta.vaso_cm)
    ultime = ultime_attivita(db, pianta.id)
    aggiunta = _data_locale_creazione(pianta)
    scadenze: list[Scadenza] = []

    for tipo in ORDINE_TIPI:
        ultima = ultime.get(tipo.value)

        if tipo is TipoAttivita.RINVASO:
            riferimento = ultima or pianta.data_acquisto or aggiunta
            data = motore.data_rinvaso(specie, riferimento, oggi)
            if data is None:
                continue
            stato, ritardo = _stato(data, oggi)
            scadenze.append(Scadenza(pianta, tipo, data, ultima, None, stato, ritardo))
            continue

        intervallo = piano.intervalli.get(tipo)
        if intervallo is None:
            continue
        if intervallo.sospeso:
            scadenze.append(Scadenza(pianta, tipo, None, ultima, intervallo, "sospesa"))
            continue
        data = (ultima or aggiunta) + timedelta(days=intervallo.giorni)
        stato, ritardo = _stato(data, oggi)
        quantita = quantita_acqua(specie, pianta.vaso_cm, oggi) if tipo is TipoAttivita.ANNAFFIATURA else None
        scadenze.append(Scadenza(pianta, tipo, data, ultima, intervallo, stato, ritardo, quantita))

    return CurePianta(scadenze, piano.consigli, valutazione)


def scadenze_casa(db: Session, oggi: date, giorni_avanti: int = 0) -> list[Scadenza]:
    """Scadenze di tutte le piante attive fino a `oggi + giorni_avanti` (ritardi compresi),
    ordinate: prima le più in ritardo, poi per data e nome della pianta."""
    ctx = contesto(db, oggi)
    limite = oggi + timedelta(days=giorni_avanti)
    risultato: list[Scadenza] = []
    piante = db.scalars(select(Pianta).where(Pianta.attiva.is_(True)).order_by(Pianta.nome)).all()
    for pianta in piante:
        for s in cure_pianta(db, pianta, ctx).scadenze:
            if s.data is not None and s.data <= limite:
                risultato.append(s)
    risultato.sort(key=lambda s: (s.data, s.pianta.nome.lower(), ORDINE_TIPI.index(s.tipo)))
    return risultato


# --- Ricontrolli suggeriti dalle diagnosi AI ---

@dataclass
class Ricontrollo:
    diagnosi: Diagnosi
    data: date
    stato: str             # in_ritardo | oggi | prossima
    giorni_ritardo: int = 0


def ricontrolli_casa(db: Session, oggi: date, giorni_avanti: int = 0) -> list[Ricontrollo]:
    """Ricontrolli non ancora fatti, delle piante in casa, entro `giorni_avanti` giorni."""
    limite = oggi + timedelta(days=giorni_avanti)
    righe = db.scalars(
        select(Diagnosi)
        .join(Pianta)
        .where(
            Pianta.attiva.is_(True),
            Diagnosi.ricontrollata.is_(False),
            Diagnosi.ricontrollo_il.is_not(None),
            Diagnosi.ricontrollo_il <= limite,
        )
        .order_by(Diagnosi.ricontrollo_il)
    ).all()
    risultato = []
    for d in righe:
        stato, ritardo = _stato(d.ricontrollo_il, oggi)
        risultato.append(Ricontrollo(d, d.ricontrollo_il, stato, ritardo))
    return risultato
