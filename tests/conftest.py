"""Configurazione comune dei test.

Le variabili d'ambiente vanno impostate PRIMA di importare l'app, perché la
configurazione viene letta all'import. Ogni sessione di test usa un database
SQLite temporaneo e una cartella foto temporanea. Per provare su PostgreSQL:
TEST_DATABASE_URL=postgresql://utente@host/database_di_prova pytest
(il database indicato viene svuotato a ogni test).
"""

import os
import tempfile
from pathlib import Path

_cartella_test = Path(tempfile.mkdtemp(prefix="verde-test-"))
os.environ.update(
    {
        "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_cartella_test / 'test.db'}",
        "CARTELLA_FOTO": str(_cartella_test / "foto"),
        "APP_PASSWORD": "password-di-prova",
        "SECRET_KEY": "chiave-dei-test",
        "COOKIE_SICURO": "false",
        "SCHEDULER_ATTIVO": "false",
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_MODEL": "",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app import modelli  # noqa: E402,F401


@pytest.fixture(autouse=True)
def database_pulito():
    """Ogni test parte da un database vuoto con tutte le tabelle (e senza pause del meteo)."""
    from app.servizi import meteo

    meteo._ultimo_errore = None
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    """Client non autenticato."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client_loggato(client):
    """Client già autenticato con la password dei test."""
    risposta = client.post("/api/auth/login", json={"password": "password-di-prova"})
    assert risposta.status_code == 200
    return client
