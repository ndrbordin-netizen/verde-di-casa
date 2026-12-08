"""Tabelle del database (SQLAlchemy 2, stile dichiarativo tipizzato).

Le tabelle vengono aggiunte modulo per modulo; ogni modifica ha la sua migrazione Alembic.
I valori "a scelta" (esposizione, distanza, ...) sono stringhe: i valori ammessi
sono controllati dagli schemi Pydantic in app/schemi.py.
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def adesso_utc() -> datetime:
    return datetime.now(timezone.utc)


class Casa(Base):
    """Profilo della casa: una sola riga (id = 1)."""

    __tablename__ = "casa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    citta: Mapped[str | None] = mapped_column(String(120))
    latitudine: Mapped[float | None] = mapped_column(Float)
    longitudine: Mapped[float | None] = mapped_column(Float)
    # Periodo di riscaldamento acceso, nel formato "MM-GG" (vale ogni anno)
    riscaldamento_inizio: Mapped[str] = mapped_column(String(5), default="10-15")
    riscaldamento_fine: Mapped[str] = mapped_column(String(5), default="04-15")
    aggiornata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc, onupdate=adesso_utc)


class Stanza(Base):
    __tablename__ = "stanze"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    # N, S, E, O: dove guarda la finestra principale
    esposizione: Mapped[str] = mapped_column(String(1))
    # vicino | medio | lontano: distanza tipica delle piante dalla finestra
    distanza_finestra: Mapped[str] = mapped_column(String(10), default="medio")
    termosifone_vicino: Mapped[bool] = mapped_column(Boolean, default=False)
    # secca | normale | umida
    umidita: Mapped[str] = mapped_column(String(10), default="normale")
    note: Mapped[str | None] = mapped_column(Text)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)


class CacheMeteo(Base):
    """Ultime previsioni scaricate da Open-Meteo, per non richiamarlo a ogni pagina."""

    __tablename__ = "cache_meteo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    latitudine: Mapped[float] = mapped_column(Float)
    longitudine: Mapped[float] = mapped_column(Float)
    dati: Mapped[dict] = mapped_column(JSON)
    scaricato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)
