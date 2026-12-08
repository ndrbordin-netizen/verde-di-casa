"""Configurazione dell'app, letta dalle variabili d'ambiente (o dal file .env in locale).

Tutte le impostazioni passano da qui: il resto del codice importa `impostazioni`
e non legge mai direttamente os.environ.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Cartella radice del progetto (quella che contiene app/, static/, alembic/)
CARTELLA_PROGETTO = Path(__file__).resolve().parent.parent


class Impostazioni(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=CARTELLA_PROGETTO / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Una variabile presente ma vuota (es. "CARTELLA_FOTO=") vale come non impostata
        env_ignore_empty=True,
    )

    # --- Sicurezza e accesso ---
    # Chiave per firmare il cookie di sessione: in produzione una stringa casuale lunga.
    secret_key: str = "chiave-di-sviluppo-da-cambiare"
    # Password dell'unico utente. Se vuota il login è impossibile (l'app lo segnala).
    app_password: str = ""
    # Cookie solo su HTTPS: true in produzione, false in locale (http://localhost).
    cookie_sicuro: bool = False
    # Durata della sessione in giorni.
    durata_sessione_giorni: int = 30

    # --- Database ---
    # Senza DATABASE_URL si usa SQLite nella cartella dati/.
    database_url: str = f"sqlite:///{CARTELLA_PROGETTO / 'dati' / 'verde.db'}"

    # --- Foto ---
    # Cartella delle foto: con Docker è il volume /dati/foto (impostato da docker-compose.yml).
    cartella_foto: Path = CARTELLA_PROGETTO / "dati" / "foto"
    foto_lato_massimo: int = 1600
    foto_lato_miniatura: int = 400

    # --- AI (Anthropic) ---
    anthropic_api_key: str = ""
    # Nome del modello (con visione), es. claude-haiku-5-5. Vuoto = AI spenta.
    anthropic_model: str = ""
    # Attesa massima per una risposta. Il modello "ragiona" prima di rispondere:
    # con una foto servono di solito 10-40 secondi.
    ai_timeout_secondi: float = 90.0
    # Se il modello rifiuta una richiesta per un falso allarme dei filtri di sicurezza,
    # l'API la ripete da sola su un modello di riserva (funzione "fallbacks" di Anthropic).
    # Con i modelli Haiku non viene mai usata (non la supportano).
    ai_fallback_rifiuto: bool = True
    # Prezzi in dollari per milione di token, per stimare il costo del mese.
    # Valori predefiniti: listino di claude-haiku-5-5 (0,10 $ input, 0,50 $ output,
    # per richieste fino a 100.000 token, cioè sempre in questa app).
    ai_prezzo_input_mtok: float = 0.10
    ai_prezzo_output_mtok: float = 0.50
    # Cambio indicativo dollaro → euro per mostrare il costo anche in euro.
    cambio_usd_eur: float = 0.92

    # --- Notifiche push (Web Push / VAPID) ---
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    # Contatto obbligatorio per i servizi push (mailto:... oppure https://...).
    vapid_subject: str = "mailto:admin@example.com"

    # --- Promemoria ---
    fuso_orario: str = "Europe/Rome"
    ora_promemoria: int = 8
    # Scheduler interno: true in produzione con un solo processo.
    scheduler_attivo: bool = False
    # Token per l'endpoint /api/cron/promemoria (cron esterno di riserva). Vuoto = endpoint disattivo.
    cron_token: str = ""

    @field_validator("database_url")
    @classmethod
    def normalizza_database_url(cls, valore: str) -> str:
        """Accetta URL postgres://... o postgresql://...: SQLAlchemy vuole postgresql+psycopg://..."""
        if valore.startswith("postgres://"):
            valore = "postgresql+psycopg://" + valore[len("postgres://"):]
        elif valore.startswith("postgresql://"):
            valore = "postgresql+psycopg://" + valore[len("postgresql://"):]
        return valore

    @property
    def ai_configurata(self) -> bool:
        return bool(self.anthropic_api_key and self.anthropic_model)

    @property
    def push_configurato(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)


@lru_cache
def get_impostazioni() -> Impostazioni:
    return Impostazioni()


impostazioni = get_impostazioni()
