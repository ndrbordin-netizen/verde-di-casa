"""Tabelle del database (SQLAlchemy 2, stile dichiarativo tipizzato).

Le tabelle vengono aggiunte modulo per modulo; ogni modifica ha la sua migrazione Alembic.
I valori "a scelta" (esposizione, distanza, ...) sono stringhe: i valori ammessi
sono controllati dagli schemi Pydantic in app/schemi.py.
"""

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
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
    # Clima della casa per stagione: temperatura media (°C) e umidità relativa (%)
    temperatura_inverno: Mapped[float] = mapped_column(Float, default=20.0)
    umidita_inverno: Mapped[int] = mapped_column(Integer, default=40)
    temperatura_primavera: Mapped[float] = mapped_column(Float, default=21.0)
    umidita_primavera: Mapped[int] = mapped_column(Integer, default=50)
    temperatura_estate: Mapped[float] = mapped_column(Float, default=26.0)
    umidita_estate: Mapped[int] = mapped_column(Integer, default=55)
    temperatura_autunno: Mapped[float] = mapped_column(Float, default=20.0)
    umidita_autunno: Mapped[int] = mapped_column(Integer, default=50)
    # La guida iniziale è stata completata (o saltata): non ricompare all'apertura
    guida_completata: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    aggiornata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc, onupdate=adesso_utc)

    def clima(self, stagione: str) -> tuple[float, int]:
        """(temperatura, umidità) della casa nella stagione indicata ("inverno", "estate"...)."""
        return getattr(self, f"temperatura_{stagione}"), getattr(self, f"umidita_{stagione}")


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

    piante: Mapped[list["Pianta"]] = relationship(back_populates="stanza")

    @property
    def numero_piante(self) -> int:
        return sum(1 for p in self.piante if p.attiva)


class CacheMeteo(Base):
    """Ultime previsioni scaricate da Open-Meteo, per non richiamarlo a ogni pagina."""

    __tablename__ = "cache_meteo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    latitudine: Mapped[float] = mapped_column(Float)
    longitudine: Mapped[float] = mapped_column(Float)
    dati: Mapped[dict] = mapped_column(JSON)
    scaricato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)


class Specie(Base):
    """Scheda di cura di una specie. Una specie può essere usata da più piante.

    Gli intervalli sono "di base": valgono per condizioni medie (luce adatta, umidità
    normale, circa 20°C). Il motore delle cure li corregge in base alla casa reale.
    """

    __tablename__ = "specie"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome_comune: Mapped[str] = mapped_column(String(120))
    nome_scientifico: Mapped[str | None] = mapped_column(String(160))
    # catalogo | ai | manuale: da dove arriva la scheda
    origine: Mapped[str] = mapped_column(String(10), default="manuale")
    # Chiave nel catalogo iniziale (app/dati/catalogo_specie.json), se la scheda viene da lì
    chiave_catalogo: Mapped[str | None] = mapped_column(String(60), unique=True)

    # Luce: diretta | intensa | media | bassa
    luce: Mapped[str] = mapped_column(String(10), default="media")
    luce_note: Mapped[str | None] = mapped_column(Text)

    # Acqua: giorni tra un'annaffiatura e l'altra, in estate e in inverno
    acqua_estate_giorni: Mapped[int] = mapped_column(Integer, default=7)
    acqua_inverno_giorni: Mapped[int] = mapped_column(Integer, default=14)
    acqua_note: Mapped[str | None] = mapped_column(Text)

    # Umidità dell'aria preferita: bassa | media | alta
    umidita: Mapped[str] = mapped_column(String(10), default="media")
    umidita_note: Mapped[str | None] = mapped_column(Text)

    temperatura_minima: Mapped[float | None] = mapped_column(Float)

    # Concime: ogni quanti giorni, e in quali stagioni (lista di "primavera", "estate", ...)
    # Attenzione: niente default sulle colonne che possono essere vuote. SQLAlchemy userebbe
    # il default anche quando il valore è None (= "non serve"). I default stanno negli schemi.
    concime_giorni: Mapped[int | None] = mapped_column(Integer)
    concime_stagioni: Mapped[list] = mapped_column(JSON, default=lambda: ["primavera", "estate"])
    concime_note: Mapped[str | None] = mapped_column(Text)

    # Rinvaso: ogni quanti mesi (vuoto = non serve, es. piante che muoiono dopo la fioritura)
    rinvaso_mesi: Mapped[int | None] = mapped_column(Integer)
    rinvaso_note: Mapped[str | None] = mapped_column(Text)

    # Controllo generale (parassiti, foglie, terriccio): ogni quanti giorni
    controllo_giorni: Mapped[int] = mapped_column(Integer, default=14)

    # Tossicità per cani e gatti: True, False o None (non si sa)
    tossica_animali: Mapped[bool | None] = mapped_column(Boolean)
    tossicita_note: Mapped[str | None] = mapped_column(Text)

    # Ciclo di vita ed eventi speciali: [{"titolo": ..., "descrizione": ...}]
    ciclo_vita: Mapped[str | None] = mapped_column(Text)
    eventi_speciali: Mapped[list] = mapped_column(JSON, default=list)

    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)

    piante: Mapped[list["Pianta"]] = relationship(back_populates="specie")

    @property
    def numero_piante(self) -> int:
        return len(self.piante)


class Pianta(Base):
    __tablename__ = "piante"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    specie_id: Mapped[int] = mapped_column(ForeignKey("specie.id", ondelete="RESTRICT"))
    # Se la stanza viene eliminata la pianta resta, senza stanza
    stanza_id: Mapped[int | None] = mapped_column(ForeignKey("stanze.id", ondelete="SET NULL"))
    data_acquisto: Mapped[date | None] = mapped_column(Date)
    vaso_cm: Mapped[int | None] = mapped_column(Integer)  # diametro del vaso
    terriccio: Mapped[str | None] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    # Posizione della pianta: distanza dalla finestra (None = quella tipica della stanza)
    # e cosa c'è davanti alla finestra (nessuna | tenda | ostacolo). Servono a stimare la luce.
    distanza_finestra: Mapped[str | None] = mapped_column(String(10))
    schermatura: Mapped[str] = mapped_column(String(10), default="nessuna", server_default="nessuna")
    # Ultima misura della luce con una foto (lux sul foglio bianco) e giorno della misura
    lux_misurati: Mapped[int | None] = mapped_column(Integer)
    luce_misurata_il: Mapped[date | None] = mapped_column(Date)
    # Nome del file della foto principale nella cartella foto (vedi app/servizi/foto.py)
    foto: Mapped[str | None] = mapped_column(String(80))
    # False = non più in casa (morta, regalata): resta nello storico ma senza promemoria
    attiva: Mapped[bool] = mapped_column(Boolean, default=True)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)

    specie: Mapped[Specie] = relationship(back_populates="piante")
    stanza: Mapped[Stanza | None] = relationship(back_populates="piante")
    attivita: Mapped[list["Attivita"]] = relationship(
        back_populates="pianta", cascade="all, delete-orphan", order_by="Attivita.data.desc()"
    )
    diagnosi: Mapped[list["Diagnosi"]] = relationship(
        back_populates="pianta", cascade="all, delete-orphan", order_by="Diagnosi.creata_il.desc()"
    )
    diario: Mapped[list["FotoDiario"]] = relationship(
        back_populates="pianta", cascade="all, delete-orphan",
        order_by="(FotoDiario.data.desc(), FotoDiario.id.desc())",
    )


class Attivita(Base):
    """Una cura fatta (tasto "Fatto"): annaffiatura, concimazione, controllo, rinvaso."""

    __tablename__ = "attivita"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pianta_id: Mapped[int] = mapped_column(ForeignKey("piante.id", ondelete="CASCADE"), index=True)
    # annaffiatura | concimazione | controllo | rinvaso (vedi app.cure.motore.TipoAttivita)
    tipo: Mapped[str] = mapped_column(String(15))
    # Giorno in cui è stata fatta (di solito oggi, ma si può registrare anche "ieri")
    data: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    registrata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)

    pianta: Mapped[Pianta] = relationship(back_populates="attivita")


class FotoDiario(Base):
    """Una foto del diario di una pianta, con la data in cui è stata scattata e una nota."""

    __tablename__ = "foto_diario"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pianta_id: Mapped[int] = mapped_column(ForeignKey("piante.id", ondelete="CASCADE"), index=True)
    # Nome del file nella cartella foto (vedi app/servizi/foto.py)
    foto: Mapped[str] = mapped_column(String(80))
    # Giorno dello scatto: dai dati EXIF della foto se ci sono, altrimenti il giorno del caricamento
    data: Mapped[date] = mapped_column(Date)
    nota: Mapped[str | None] = mapped_column(Text)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)

    pianta: Mapped[Pianta] = relationship(back_populates="diario")


class Diagnosi(Base):
    """Una diagnosi AI chiesta su richiesta per una pianta.

    Flusso: la persona manda foto e/o descrizione; l'AI può fare fino a 3 domande
    (stato_richiesta = "domande"); con le risposte arriva la diagnosi ("completata").
    """

    __tablename__ = "diagnosi"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pianta_id: Mapped[int] = mapped_column(ForeignKey("piante.id", ondelete="CASCADE"), index=True)
    foto: Mapped[str | None] = mapped_column(String(80))
    descrizione: Mapped[str | None] = mapped_column(Text)
    domande: Mapped[list] = mapped_column(JSON, default=list)
    risposte: Mapped[list] = mapped_column(JSON, default=list)
    # domande | completata
    stato_richiesta: Mapped[str] = mapped_column(String(12), default="domande")
    # buono | attenzione | grave (solo a diagnosi completata)
    stato: Mapped[str | None] = mapped_column(String(10))
    # Diagnosi completa: cause, cosa fare, cosa evitare... (vedi app/ai/diagnosi.py)
    risultato: Mapped[dict | None] = mapped_column(JSON)
    # Quando ricontrollare la pianta: compare nella pagina Oggi finché non è segnato fatto
    ricontrollo_il: Mapped[date | None] = mapped_column(Date)
    ricontrollata: Mapped[bool] = mapped_column(Boolean, default=False)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)
    completata_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    pianta: Mapped[Pianta] = relationship(back_populates="diagnosi")


class ChiamataAI(Base):
    """Una chiamata all'API di Anthropic: serve per il contatore e il costo stimato del mese.

    Si registra anche quando la chiamata fallisce (esito diverso da "ok"), per capire
    dalla pagina Impostazioni se l'AI sta avendo problemi.
    """

    __tablename__ = "chiamate_ai"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # identifica | scheda | diagnosi
    funzione: Mapped[str] = mapped_column(String(20))
    # Modello che ha risposto davvero (può essere quello di riserva)
    modello: Mapped[str | None] = mapped_column(String(80))
    # ok | timeout | limite | sovraccarico | credito | rifiuto | risposta_non_valida | ...
    esito: Mapped[str] = mapped_column(String(30))
    token_input: Mapped[int] = mapped_column(Integer, default=0)
    token_output: Mapped[int] = mapped_column(Integer, default=0)
    costo_usd: Mapped[float] = mapped_column(Float, default=0.0)
    durata_secondi: Mapped[float | None] = mapped_column(Float)
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc, index=True)


class IscrizionePush(Base):
    """Un dispositivo (browser o app installata) che riceve le notifiche push.

    I dati arrivano dal browser (PushSubscription): l'endpoint del servizio push e le
    chiavi per cifrare il messaggio. Se il servizio risponde "scaduta" (404/410),
    l'iscrizione viene eliminata.
    """

    __tablename__ = "iscrizioni_push"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    # Descrizione leggibile del dispositivo (es. "iPhone"), solo per la pagina Impostazioni
    dispositivo: Mapped[str | None] = mapped_column(String(120))
    creata_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)
    ultimo_invio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    errori_consecutivi: Mapped[int] = mapped_column(Integer, default=0)


class InvioPromemoria(Base):
    """Registro dei promemoria giornalieri: una riga per giorno.

    La riga viene creata PRIMA di inviare: il vincolo di unicità sul giorno garantisce
    che il promemoria parta una sola volta anche se scheduler interno e cron esterno
    scattano insieme, o se il server si riavvia.
    """

    __tablename__ = "invii_promemoria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    giorno: Mapped[date] = mapped_column(Date, unique=True)
    # in_corso | inviato | niente (nessuna cura) | errore
    esito: Mapped[str] = mapped_column(String(20))
    testo: Mapped[str | None] = mapped_column(Text)
    attivita: Mapped[int] = mapped_column(Integer, default=0)
    dispositivi_ok: Mapped[int] = mapped_column(Integer, default=0)
    dispositivi_errore: Mapped[int] = mapped_column(Integer, default=0)
    # scheduler | cron | recupero
    origine: Mapped[str | None] = mapped_column(String(20))
    creato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=adesso_utc)
