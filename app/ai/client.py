"""Client unico verso l'API di Anthropic.

Ogni chiamata AI dell'app passa da `chiama_strutturato`, che:
- controlla che l'AI sia configurata (chiave e modello nelle variabili d'ambiente);
- chiede una risposta JSON che rispetta uno schema Pydantic (structured outputs);
- traduce ogni errore dell'API in un `ErroreAI` con un messaggio in italiano;
- registra la chiamata (token, costo stimato, esito) nella tabella chiamate_ai.

La chiave API vive solo qui, nel backend: non viene mai inviata al browser.
"""

from __future__ import annotations

import base64
import logging
import time
from datetime import datetime, timezone
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.modelli import ChiamataAI
from app.servizi.tempo import adesso

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Beta di Anthropic per ripetere su un modello di riserva le richieste rifiutate
# per errore dai filtri di sicurezza ("fallbacks": "default" sceglie il modello da sé).
BETA_FALLBACK = "server-side-fallback-2026-07-01"
# Modelli che non hanno il fallback: il parametro non va proprio inviato
SENZA_FALLBACK = ("haiku",)


def usa_fallback() -> bool:
    """True se chiedere il fallback: attivo nelle impostazioni e supportato dal modello."""
    modello = impostazioni.anthropic_model.lower()
    return impostazioni.ai_fallback_rifiuto and not any(m in modello for m in SENZA_FALLBACK)

# Tentativi automatici dell'SDK sugli errori temporanei (sovraccarico, rete...).
# Pochi, perché dall'altra parte c'è una persona che aspetta col telefono in mano.
TENTATIVI = 1


class ErroreAI(Exception):
    """Errore "spiegabile" all'utente. `codice` è stabile, `messaggio` è in italiano."""

    def __init__(self, codice: str, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice
        self.messaggio = messaggio


MESSAGGI = {
    "non_configurata": "L'AI non è configurata: aggiungi ANTHROPIC_API_KEY e ANTHROPIC_MODEL.",
    "timeout": "L'AI ci sta mettendo troppo: riprova tra poco.",
    "limite": "Troppe richieste all'AI in poco tempo: riprova tra qualche minuto.",
    "sovraccarico": "Il servizio AI è sovraccarico in questo momento: riprova tra poco.",
    "credito": "Credito o limite di spesa dell'account Anthropic esaurito: controlla la console Anthropic.",
    "chiave_non_valida": "La chiave API di Anthropic non è valida.",
    "permesso": "La chiave API non ha accesso a questo modello.",
    "modello_non_trovato": "Il modello indicato in ANTHROPIC_MODEL non esiste o non è disponibile.",
    "richiesta_non_valida": "L'AI ha rifiutato la richiesta come non valida.",
    "connessione": "Impossibile raggiungere il servizio AI: controlla la connessione.",
    "errore_server": "Il servizio AI ha avuto un problema: riprova tra poco.",
    "rifiuto": "L'AI non ha voluto rispondere a questa richiesta.",
    "troncata": "La risposta dell'AI è stata interrotta: riprova.",
    "risposta_non_valida": "L'AI ha dato una risposta non leggibile: riprova.",
    "errore": "Errore imprevisto del servizio AI.",
}


def errore(codice: str) -> ErroreAI:
    return ErroreAI(codice, MESSAGGI.get(codice, MESSAGGI["errore"]))


# --- Client ---

_client: anthropic.Anthropic | None = None
_chiave_client: tuple | None = None


def ottieni_client() -> anthropic.Anthropic:
    """Client riusato tra le richieste (ricreato solo se cambiano chiave o timeout)."""
    global _client, _chiave_client
    chiave = (impostazioni.anthropic_api_key, impostazioni.ai_timeout_secondi)
    if _client is None or _chiave_client != chiave:
        _client = anthropic.Anthropic(
            api_key=impostazioni.anthropic_api_key,
            timeout=impostazioni.ai_timeout_secondi,
            max_retries=TENTATIVI,
        )
        _chiave_client = chiave
    return _client


def blocco_immagine(jpeg: bytes) -> dict:
    """Blocco "immagine" per il messaggio (JPEG in base64)."""
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": base64.standard_b64encode(jpeg).decode("ascii"),
        },
    }


# --- Costi ---

def costo_usd(token_input: int, token_output: int, cache_scrittura: int = 0, cache_lettura: int = 0) -> float:
    """Costo stimato con i prezzi configurati (dollari per milione di token).

    La cache dei prompt costa 1,25× in scrittura e 0,1× in lettura rispetto all'input normale.
    """
    pin = impostazioni.ai_prezzo_input_mtok
    pout = impostazioni.ai_prezzo_output_mtok
    input_pesato = token_input + cache_scrittura * 1.25 + cache_lettura * 0.1
    return (input_pesato * pin + token_output * pout) / 1_000_000


def _registra(db: Session, funzione: str, esito: str, inizio: float, risposta=None) -> None:
    """Salva la chiamata nel contatore. Non deve mai far fallire la richiesta."""
    token_in = token_out = scrittura = lettura = 0
    modello = impostazioni.anthropic_model
    if risposta is not None:
        uso = risposta.usage
        token_in = uso.input_tokens or 0
        token_out = uso.output_tokens or 0
        scrittura = getattr(uso, "cache_creation_input_tokens", 0) or 0
        lettura = getattr(uso, "cache_read_input_tokens", 0) or 0
        modello = getattr(risposta, "model", None) or modello
    try:
        db.add(ChiamataAI(
            funzione=funzione,
            modello=modello,
            esito=esito,
            token_input=token_in + scrittura + lettura,
            token_output=token_out,
            costo_usd=costo_usd(token_in, token_out, scrittura, lettura),
            durata_secondi=round(time.monotonic() - inizio, 2),
        ))
        db.commit()
    except Exception:  # pragma: no cover - il contatore è secondario
        db.rollback()
        log.exception("Impossibile registrare la chiamata AI")


def _codice_da_eccezione(e: Exception) -> str:
    """Traduce le eccezioni dell'SDK nei nostri codici (dal caso più specifico)."""
    if isinstance(e, anthropic.APITimeoutError):  # sottoclasse di APIConnectionError
        return "timeout"
    if isinstance(e, anthropic.APIConnectionError):
        return "connessione"
    if isinstance(e, (anthropic.EnforcedSpendLimitReachedError, anthropic.ContractSpendLimitReachedError)):
        return "credito"  # limite di spesa mensile: è un 429, ma non passa riprovando
    if isinstance(e, anthropic.RateLimitError):
        return "limite"
    if isinstance(e, anthropic.PaymentRequiredError):
        return "credito"
    if isinstance(e, anthropic.AuthenticationError):
        return "chiave_non_valida"
    if isinstance(e, anthropic.PermissionDeniedError):
        return "permesso"
    if isinstance(e, anthropic.NotFoundError):
        return "modello_non_trovato"
    if isinstance(e, anthropic.OverloadedError):  # 529, prima del generico 5xx
        return "sovraccarico"
    if isinstance(e, anthropic.InternalServerError):
        return "errore_server"
    if isinstance(e, anthropic.BadRequestError):
        # Il credito prepagato esaurito arriva come 400 con un messaggio esplicito
        if "credit" in str(getattr(e, "message", "")).lower():
            return "credito"
        return "richiesta_non_valida"
    if isinstance(e, ValidationError):
        return "risposta_non_valida"
    return "errore"


def chiama_strutturato(
    db: Session,
    funzione: str,
    sistema: str,
    contenuto: list[dict],
    schema: type[T],
    max_tokens: int = 16000,
) -> T:
    """Chiama il modello e restituisce la risposta già validata con `schema`.

    Solleva `ErroreAI` in ogni caso di problema: chi chiama deve solo mostrarne il messaggio.
    """
    if not impostazioni.ai_configurata:
        raise errore("non_configurata")

    parametri: dict = {
        "model": impostazioni.anthropic_model,
        "max_tokens": max_tokens,
        "system": sistema,
        "messages": [{"role": "user", "content": contenuto}],
        "output_format": schema,
    }
    if usa_fallback():
        parametri["betas"] = [BETA_FALLBACK]
        parametri["fallbacks"] = "default"

    inizio = time.monotonic()
    try:
        risposta = ottieni_client().beta.messages.parse(**parametri)
    except Exception as e:
        codice = _codice_da_eccezione(e)
        if codice == "errore":
            log.exception("Errore AI imprevisto")
        else:
            log.warning("Errore AI (%s): %s", codice, e)
        _registra(db, funzione, codice, inizio)
        raise errore(codice) from e

    # Il modello (anche quello di riserva) ha rifiutato, oppure la risposta è stata tagliata
    if risposta.stop_reason == "refusal":
        _registra(db, funzione, "rifiuto", inizio, risposta)
        raise errore("rifiuto")
    if risposta.stop_reason == "max_tokens":
        _registra(db, funzione, "troncata", inizio, risposta)
        raise errore("troncata")
    risultato = getattr(risposta, "parsed_output", None)
    if risultato is None:
        _registra(db, funzione, "risposta_non_valida", inizio, risposta)
        raise errore("risposta_non_valida")

    _registra(db, funzione, "ok", inizio, risposta)
    return risultato


# --- Riepilogo per la pagina Impostazioni ---

def inizio_mese() -> datetime:
    """Primo giorno del mese corrente (ora italiana), convertito in UTC."""
    ora = adesso()
    return ora.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def riepilogo_mese(db: Session) -> dict:
    da = inizio_mese()
    riga = db.execute(
        select(
            func.count(ChiamataAI.id),
            func.coalesce(func.sum(ChiamataAI.token_input), 0),
            func.coalesce(func.sum(ChiamataAI.token_output), 0),
            func.coalesce(func.sum(ChiamataAI.costo_usd), 0.0),
        ).where(ChiamataAI.creata_il >= da)
    ).one()
    errori = db.scalar(
        select(func.count(ChiamataAI.id)).where(ChiamataAI.creata_il >= da, ChiamataAI.esito != "ok")
    ) or 0
    per_funzione = dict(db.execute(
        select(ChiamataAI.funzione, func.count(ChiamataAI.id))
        .where(ChiamataAI.creata_il >= da)
        .group_by(ChiamataAI.funzione)
    ).all())
    ultimo = db.scalar(
        select(ChiamataAI).where(ChiamataAI.esito != "ok").order_by(ChiamataAI.creata_il.desc()).limit(1)
    )
    costo = float(riga[3])
    return {
        "chiamate": riga[0],
        "errori": errori,
        "token_input": int(riga[1]),
        "token_output": int(riga[2]),
        "costo_usd": round(costo, 4),
        "costo_eur": round(costo * impostazioni.cambio_usd_eur, 4),
        "per_funzione": per_funzione,
        "ultimo_errore": None if ultimo is None else {
            "esito": ultimo.esito,
            "messaggio": MESSAGGI.get(ultimo.esito, MESSAGGI["errore"]),
            "quando": ultimo.creata_il.isoformat(),
        },
    }
