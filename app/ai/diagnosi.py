"""Diagnosi AI su richiesta: contesto della pianta, domande facoltative, risposta strutturata.

Attenzione: il contatore delle chiamate AI fa commit sulla sessione del database.
Per questo una diagnosi NUOVA viene aggiunta alla sessione solo dopo una risposta valida
(chi chiama passa la pianta a parte): se l'AI fallisce non resta una diagnosi vuota.

L'AI riceve tutto ciò che l'app sa della pianta (non solo la foto), così può notare per
esempio un termosifone vicino o annaffiature troppo frequenti. Le cure quotidiane non
usano l'AI: questa funzione è solo su richiesta.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import prompt
from app.ai.client import blocco_immagine, chiama_strutturato, errore
from app.cure import pianificatore
from app.cure.calendario import stagione
from app.cure.luce import NOMI_LIVELLI, SCHERMATURE
from app.cure.motore import TipoAttivita
from app.modelli import Attivita, Diagnosi, Pianta
from app.servizi import foto as servizio_foto
from app.servizi.tempo import adesso

MAX_DOMANDE = 3
MAX_CAUSE = 4

# --- Schemi della risposta del modello ---


class CausaAI(BaseModel):
    causa: str
    probabilita: Literal["alta", "media", "bassa"]
    spiegazione: str = Field(description="Quale indizio fa pensare a questa causa")


class DiagnosiAI(BaseModel):
    stato: Literal["buono", "attenzione", "grave"]
    riepilogo: str = Field(description="Una o due frasi: cosa sta succedendo")
    foto_sufficiente: bool = Field(description="false se la foto manca o non basta per una diagnosi affidabile")
    cosa_manca: str | None = Field(description="Quale foto o informazione servirebbe, oppure null")
    cause: list[CausaAI] = Field(description="Dalla più probabile alla meno probabile")
    cosa_fare_subito: list[str]
    cosa_evitare: list[str]
    ricontrollare_tra_giorni: int
    cosa_ricontrollare: str


class RispostaDiagnosiAI(BaseModel):
    domande: list[str] = Field(description="Al massimo 3 domande; lista vuota se non servono")
    diagnosi: DiagnosiAI | None


# --- Contesto ---

NOMI_ESPOSIZIONE = {"N": "nord", "S": "sud", "E": "est", "O": "ovest"}
NOMI_DISTANZA = {"vicino": "vicino alla finestra", "medio": "a media distanza dalla finestra",
                 "lontano": "lontano dalla finestra"}
NOMI_LUCE = {"diretta": "sole diretto", "intensa": "molto luminosa", "media": "luminosa senza sole diretto",
             "bassa": "tollera la penombra"}


def _data(giorno: date) -> str:
    return giorno.strftime("%d/%m/%Y")


def testo_contesto(db: Session, pianta: Pianta, oggi: date) -> str:
    """Tutto ciò che l'app sa della pianta, in un testo leggibile per l'AI."""
    s = pianta.specie
    righe = [f"Oggi è il {_data(oggi)} ({stagione(oggi).value}).", "", "PIANTA"]
    righe.append(f"- Nome: {pianta.nome}")
    righe.append(f"- Specie: {s.nome_comune}" + (f" ({s.nome_scientifico})" if s.nome_scientifico else ""))
    in_casa = pianta.data_acquisto or pianta.creata_il.date()
    righe.append(f"- In casa dal: {_data(in_casa)}" + (" (data di acquisto)" if pianta.data_acquisto else " (aggiunta all'app)"))
    if pianta.vaso_cm:
        righe.append(f"- Vaso: {pianta.vaso_cm} cm di diametro")
    if pianta.terriccio:
        righe.append(f"- Terriccio: {pianta.terriccio}")
    if pianta.note:
        righe.append(f"- Note: {pianta.note}")

    righe += ["", "SCHEDA DELLA SPECIE (valori di base, per condizioni medie)"]
    righe.append(f"- Luce: {NOMI_LUCE.get(s.luce, s.luce)}")
    righe.append(f"- Acqua: ogni {s.acqua_estate_giorni} giorni in estate, ogni {s.acqua_inverno_giorni} in inverno")
    righe.append(f"- Umidità dell'aria preferita: {s.umidita}")
    if s.temperatura_minima is not None:
        righe.append(f"- Temperatura minima: {s.temperatura_minima:g} °C")
    if s.ciclo_vita:
        righe.append(f"- Ciclo di vita: {s.ciclo_vita}")
    for evento in s.eventi_speciali or []:
        righe.append(f"- Evento normale per la specie: {evento.get('titolo')}: {evento.get('descrizione', '')}")

    righe += ["", "POSIZIONE"]
    st = pianta.stanza
    if st:
        righe.append(f"- Stanza: {st.nome}, finestra esposta a {NOMI_ESPOSIZIONE.get(st.esposizione, st.esposizione)}")
        distanza = pianificatore.distanza_pianta(pianta)
        righe.append(f"- Pianta {NOMI_DISTANZA.get(distanza, distanza)}")
        if pianta.schermatura and pianta.schermatura != "nessuna":
            righe.append(f"- Davanti alla finestra: {SCHERMATURE[pianta.schermatura]}")
        righe.append(f"- Termosifone vicino: {'sì' if st.termosifone_vicino else 'no'}")
        righe.append(f"- Umidità percepita nella stanza: {st.umidita}")
    else:
        righe.append("- Stanza non indicata")

    ctx = pianificatore.contesto(db, oggi)  # usa la cache del meteo
    if ctx.temperatura_casa is not None:
        righe.append(f"- Clima in casa in questa stagione: circa {ctx.temperatura_casa:.0f} °C, "
                     f"umidità {ctx.umidita_casa:.0f} %")
    if ctx.previsioni:
        temp = [f"{_data(g.data)[:5]} {g.t_min:.0f}-{g.t_max:.0f} °C" for g in ctx.previsioni[:3]
                if g.t_min is not None and g.t_max is not None]
        if temp:
            righe.append("- Meteo esterno (min-max): " + ", ".join(temp))

    righe += ["", "CURE REGISTRATE NELL'APP"]
    cure = pianificatore.cure_pianta(db, pianta, ctx)
    if cure.luce and cure.luce.ricevuta:
        origine = f"misurata con una foto: circa {cure.luce.lux} lux" if cure.luce.origine == "misura" else "stimata dalla posizione"
        righe.append(f"- Luce nel punto della pianta: {NOMI_LIVELLI[cure.luce.ricevuta]} ({origine}); "
                     f"la specie vuole {NOMI_LIVELLI[cure.luce.voluta]}")
    for sc in cure.scadenze:
        if sc.tipo == TipoAttivita.ANNAFFIATURA and sc.intervallo:
            righe.append(f"- Intervallo di annaffiatura calcolato per questa casa oggi: ogni {sc.intervallo.giorni} giorni")
            if sc.quantita:
                righe.append(f"- Quantità d'acqua suggerita dall'app: {sc.quantita.testo}")
    annaffiature = db.scalars(
        select(Attivita.data).where(Attivita.pianta_id == pianta.id, Attivita.tipo == TipoAttivita.ANNAFFIATURA.value)
        .order_by(Attivita.data.desc()).limit(6)
    ).all()
    if annaffiature:
        righe.append("- Ultime annaffiature: " + ", ".join(_data(d) for d in annaffiature)
                     + f" (l'ultima {(oggi - annaffiature[0]).days} giorni fa)")
    else:
        righe.append("- Nessuna annaffiatura registrata")
    ultime = pianificatore.ultime_attivita(db, pianta.id)
    for tipo, nome in (("concimazione", "Ultima concimazione"), ("rinvaso", "Ultimo rinvaso"), ("controllo", "Ultimo controllo")):
        if tipo in ultime:
            righe.append(f"- {nome}: {_data(ultime[tipo])}")

    precedente = db.scalars(
        select(Diagnosi).where(Diagnosi.pianta_id == pianta.id, Diagnosi.stato_richiesta == "completata")
        .order_by(Diagnosi.completata_il.desc()).limit(1)
    ).first()
    if precedente and precedente.risultato:
        righe += ["", "DIAGNOSI PRECEDENTE"]
        righe.append(f"- {_data(precedente.completata_il.date())}: {precedente.risultato.get('riepilogo', '')}")

    return "\n".join(righe)


# --- Costruzione del messaggio ---


def _contenuto(db: Session, pianta: Pianta, diagnosi: Diagnosi, oggi: date, secondo_passo: bool) -> list[dict]:
    contenuto: list[dict] = []
    if diagnosi.foto:
        percorso = servizio_foto.percorso_foto(diagnosi.foto)
        if percorso:
            contenuto.append(blocco_immagine(servizio_foto.jpeg_per_ai(percorso.read_bytes())))
    parti = ["CONTESTO DELL'APP", testo_contesto(db, pianta, oggi), ""]
    parti.append("FOTO: " + ("allegata" if contenuto else "nessuna foto"))
    parti.append("DESCRIZIONE DEL PROBLEMA: " + (diagnosi.descrizione or "(nessuna descrizione)"))
    if secondo_passo:
        parti += ["", "DOMANDE E RISPOSTE"]
        for domanda, risposta in zip(diagnosi.domande, diagnosi.risposte):
            parti.append(f"- {domanda}\n  Risposta: {risposta.strip() or 'non lo so'}")
        parti += ["", prompt.ISTRUZIONI_SECONDO_PASSO]
    else:
        parti += ["", prompt.ISTRUZIONI_PRIMO_PASSO]
    contenuto.append({"type": "text", "text": "\n".join(parti)})
    return contenuto


def _pulisci(diagnosi: DiagnosiAI) -> dict:
    """Riporta la risposta nei limiti dell'app (liste corte, giorni ragionevoli)."""
    def testi(lista: list[str], massimo: int = 6) -> list[str]:
        return [t.strip() for t in lista if t.strip()][:massimo]

    return {
        "stato": diagnosi.stato,
        "riepilogo": diagnosi.riepilogo.strip(),
        "foto_sufficiente": diagnosi.foto_sufficiente,
        "cosa_manca": (diagnosi.cosa_manca or "").strip() or None,
        "cause": [
            {"causa": c.causa.strip(), "probabilita": c.probabilita, "spiegazione": c.spiegazione.strip()}
            for c in diagnosi.cause if c.causa.strip()
        ][:MAX_CAUSE],
        "cosa_fare_subito": testi(diagnosi.cosa_fare_subito),
        "cosa_evitare": testi(diagnosi.cosa_evitare),
        "ricontrollare_tra_giorni": max(1, min(60, diagnosi.ricontrollare_tra_giorni)),
        "cosa_ricontrollare": diagnosi.cosa_ricontrollare.strip(),
    }


def _completa(db: Session, diagnosi: Diagnosi, risultato: DiagnosiAI, oggi: date) -> None:
    dati = _pulisci(risultato)
    diagnosi.risultato = dati
    diagnosi.stato = dati["stato"]
    diagnosi.stato_richiesta = "completata"
    diagnosi.completata_il = adesso()
    diagnosi.ricontrollo_il = oggi + timedelta(days=dati["ricontrollare_tra_giorni"])
    # Una diagnosi nuova sostituisce i ricontrolli ancora aperti delle precedenti
    condizioni = [Diagnosi.pianta_id == diagnosi.pianta_id, Diagnosi.ricontrollata.is_(False)]
    if diagnosi.id is not None:
        condizioni.append(Diagnosi.id != diagnosi.id)
    for vecchia in db.scalars(select(Diagnosi).where(*condizioni)):
        vecchia.ricontrollata = True


def chiedi(db: Session, pianta: Pianta, diagnosi: Diagnosi, oggi: date) -> Diagnosi:
    """Primo passo: l'AI fa domande oppure risponde subito con la diagnosi."""
    risposta = chiama_strutturato(
        db, funzione="diagnosi", sistema=prompt.SISTEMA_DIAGNOSI,
        contenuto=_contenuto(db, pianta, diagnosi, oggi, secondo_passo=False), schema=RispostaDiagnosiAI,
    )
    domande = [d.strip() for d in risposta.domande if d.strip()][:MAX_DOMANDE]
    if risposta.diagnosi is not None:
        _completa(db, diagnosi, risposta.diagnosi, oggi)
    elif domande:
        diagnosi.domande = domande
        diagnosi.stato_richiesta = "domande"
    else:
        raise errore("risposta_non_valida")
    return diagnosi


def rispondi(db: Session, diagnosi: Diagnosi, risposte: list[str], oggi: date) -> Diagnosi:
    """Secondo passo: con le risposte alle domande, l'AI deve dare la diagnosi."""
    diagnosi.risposte = [r.strip()[:1000] for r in risposte][: len(diagnosi.domande)]
    diagnosi.risposte += [""] * (len(diagnosi.domande) - len(diagnosi.risposte))
    risposta = chiama_strutturato(
        db, funzione="diagnosi", sistema=prompt.SISTEMA_DIAGNOSI,
        contenuto=_contenuto(db, diagnosi.pianta, diagnosi, oggi, secondo_passo=True), schema=RispostaDiagnosiAI,
    )
    if risposta.diagnosi is None:
        raise errore("risposta_non_valida")
    _completa(db, diagnosi, risposta.diagnosi, oggi)
    return diagnosi
