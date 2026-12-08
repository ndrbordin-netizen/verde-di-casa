"""Tabelle del database (SQLAlchemy 2, stile dichiarativo tipizzato).

Le tabelle vengono aggiunte modulo per modulo; ogni modifica ha la sua migrazione Alembic.
"""

from app.db import Base  # noqa: F401  (importato da Alembic per leggere i metadati)
