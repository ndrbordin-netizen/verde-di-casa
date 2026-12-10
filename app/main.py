"""Punto di ingresso dell'app FastAPI.

- /api/...       API JSON (tutte protette dal login, tranne /api/auth)
- /health        controllo di salute (usato da Docker)
- /              PWA (index.html), più manifest e service worker alla radice
- /static/...    file statici dell'interfaccia
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app import auth
from app.api import ai, casa, cure, diagnosi, diario, piante, push, specie
from app.config import CARTELLA_PROGETTO, impostazioni
from app.db import engine
from app.servizi import promemoria

CARTELLA_STATIC = CARTELLA_PROGETTO / "static"

# Messaggi dell'app (promemoria, errori AI e push) visibili nei log (docker compose logs app)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("verde")


@asynccontextmanager
async def ciclo_vita(_app: FastAPI):
    # In produzione (HTTPS) la chiave di sviluppo non è accettabile: chiunque potrebbe
    # firmarsi un cookie valido. Meglio non partire che partire insicuri.
    if impostazioni.cookie_sicuro and impostazioni.secret_key == "chiave-di-sviluppo-da-cambiare":
        raise RuntimeError("SECRET_KEY non impostata: impostala prima di avviare in produzione")
    # All'avvio: cartella foto pronta
    impostazioni.cartella_foto.mkdir(parents=True, exist_ok=True)
    if impostazioni.push_configurato and "example.com" in impostazioni.vapid_subject:
        log.warning("VAPID_SUBJECT è ancora l'indirizzo di esempio: impostane uno tuo "
                    "(mailto:...), alcuni servizi push (Apple) potrebbero rifiutare le notifiche")
    # Promemoria delle 8:00. L'app gira in un solo processo, quindi un solo scheduler;
    # in ogni caso il registro giornaliero impedisce invii doppi.
    if impostazioni.scheduler_attivo:
        promemoria.avvia_scheduler()
    try:
        yield
    finally:
        promemoria.ferma_scheduler()


app = FastAPI(title="Verde di Casa", lifespan=ciclo_vita, docs_url=None, redoc_url=None)

app.add_middleware(
    SessionMiddleware,
    secret_key=impostazioni.secret_key,
    session_cookie="verde_sessione",
    max_age=impostazioni.durata_sessione_giorni * 24 * 3600,
    same_site="lax",
    https_only=impostazioni.cookie_sicuro,
)

# --- API ---
app.include_router(auth.router)
app.include_router(casa.router)
app.include_router(specie.router)
app.include_router(piante.router)
app.include_router(cure.router)
app.include_router(ai.router)
app.include_router(diario.router)
app.include_router(diagnosi.router)
app.include_router(push.router)
app.include_router(push.router_cron)


@app.get("/health", include_in_schema=False)
def health():
    """Usato da Docker per sapere se l'app è viva: controlla anche il database."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"stato": "errore", "database": False}, status_code=503)
    return {"stato": "ok", "database": True}


# --- PWA ---
# manifest e service worker stanno alla radice: il service worker controlla solo
# le pagine "sotto" il suo percorso, quindi deve essere servito da /sw.js.
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(
        CARTELLA_STATIC / "sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(CARTELLA_STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(CARTELLA_STATIC / "index.html", headers={"Cache-Control": "no-cache"})


class StaticiDaRicontrollare(StaticFiles):
    """File statici con "no-cache": il browser li tiene, ma a ogni apertura chiede se sono cambiati.

    Senza, Safari può usare a lungo un CSS o un JS vecchio insieme alle pagine nuove (che
    l'app scarica sempre fresche) e l'interfaccia si rompe dopo un aggiornamento. Se il file
    non è cambiato il server risponde 304, senza riscaricarlo.
    """

    def file_response(self, *args, **kwargs):
        risposta = super().file_response(*args, **kwargs)
        risposta.headers["Cache-Control"] = "no-cache"
        return risposta


app.mount("/static", StaticiDaRicontrollare(directory=CARTELLA_STATIC), name="static")
