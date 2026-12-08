"""Accesso con password unica e sessione su cookie firmato.

- La password è in APP_PASSWORD (variabile d'ambiente).
- La sessione è un cookie firmato con SECRET_KEY (SessionMiddleware di Starlette).
- Dopo 5 tentativi sbagliati dallo stesso indirizzo l'accesso è bloccato per 15 minuti;
  dopo 30 tentativi sbagliati in tutto (da qualsiasi indirizzo) è bloccato per tutti,
  così cambiare indirizzo non serve a provare password all'infinito.
"""

import hmac
import time
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from app.config import impostazioni

router = APIRouter(prefix="/api/auth", tags=["accesso"])

TENTATIVI_MASSIMI = 5
TENTATIVI_MASSIMI_TOTALI = 30
BLOCCO_SECONDI = 15 * 60

# Tentativi falliti per indirizzo IP: {ip: [istanti dei tentativi]}.
# Tenuti in memoria: con un solo utente e un solo processo è più che sufficiente.
_tentativi_falliti: dict[str, list[float]] = defaultdict(list)


class DatiLogin(BaseModel):
    password: str


def _ip_client(request: Request) -> str:
    # Sul server l'app sta dietro Caddy, che scrive in X-Forwarded-For l'IP da cui arriva
    # la richiesta (in fondo, se il client ne manda già uno). I valori precedenti li può
    # scrivere chiunque: per questo si usa l'ultimo, che non è falsificabile.
    inoltrato = request.headers.get("x-forwarded-for")
    if inoltrato:
        return inoltrato.split(",")[-1].strip()
    return request.client.host if request.client else "sconosciuto"


def _tentativi_recenti(ip: str) -> list[float]:
    adesso = time.time()
    recenti = [t for t in _tentativi_falliti[ip] if adesso - t < BLOCCO_SECONDI]
    _tentativi_falliti[ip] = recenti
    return recenti


def _tentativi_totali() -> int:
    adesso = time.time()
    return sum(1 for lista in _tentativi_falliti.values() for t in lista if adesso - t < BLOCCO_SECONDI)


def utente_loggato(request: Request) -> bool:
    return bool(request.session.get("loggato"))


def richiede_login(request: Request) -> None:
    """Dipendenza da aggiungere a ogni router protetto."""
    if not utente_loggato(request):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accesso richiesto")


@router.get("/stato")
def stato(request: Request):
    return {
        "loggato": utente_loggato(request),
        "password_configurata": bool(impostazioni.app_password),
    }


@router.post("/login")
def login(dati: DatiLogin, request: Request):
    if not impostazioni.app_password:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Password non configurata: imposta la variabile APP_PASSWORD",
        )

    ip = _ip_client(request)
    if len(_tentativi_recenti(ip)) >= TENTATIVI_MASSIMI or _tentativi_totali() >= TENTATIVI_MASSIMI_TOTALI:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Troppi tentativi sbagliati: riprova tra qualche minuto",
        )

    # Confronto a tempo costante, per non dare indizi sulla password
    corretta = hmac.compare_digest(
        dati.password.encode("utf-8"), impostazioni.app_password.encode("utf-8")
    )
    if not corretta:
        _tentativi_falliti[ip].append(time.time())
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Password errata")

    _tentativi_falliti.pop(ip, None)
    request.session.clear()
    request.session["loggato"] = True
    return {"loggato": True}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"loggato": False}
