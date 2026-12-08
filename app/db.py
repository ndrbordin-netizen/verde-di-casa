"""Connessione al database con SQLAlchemy 2.

In locale SQLite, sul server PostgreSQL: il codice è lo stesso.
"""

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import impostazioni


class Base(DeclarativeBase):
    """Classe base di tutte le tabelle."""


def crea_engine(url: str):
    argomenti = {}
    if url.startswith("sqlite"):
        # Crea la cartella del file SQLite se manca
        percorso = url.replace("sqlite:///", "", 1)
        if percorso and percorso != ":memory:":
            Path(percorso).parent.mkdir(parents=True, exist_ok=True)
        # FastAPI usa più thread: SQLite deve accettarlo
        argomenti["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, pool_pre_ping=True, **argomenti)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _attiva_foreign_key(conn, _record):
            # SQLite ignora le chiavi esterne se non le si attiva esplicitamente
            cursore = conn.cursor()
            cursore.execute("PRAGMA foreign_keys=ON")
            cursore.close()

    return engine


engine = crea_engine(impostazioni.database_url)
SessionLocale = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Dipendenza FastAPI: una sessione per richiesta, chiusa sempre alla fine."""
    db = SessionLocale()
    try:
        yield db
    finally:
        db.close()
