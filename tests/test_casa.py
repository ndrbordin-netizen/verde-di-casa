"""Test del modulo 2: calendario del riscaldamento, profilo casa, stanze, meteo."""

from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.cure.calendario import Stagione, riscaldamento_acceso, stagione
from app.servizi import meteo


# --- Calendario ---

@pytest.mark.parametrize(
    "giorno, atteso",
    [
        (date(2026, 10, 14), False),  # il giorno prima dell'accensione
        (date(2026, 10, 15), True),   # primo giorno (incluso)
        (date(2026, 12, 25), True),
        (date(2027, 1, 10), True),    # dopo capodanno
        (date(2027, 4, 15), True),    # ultimo giorno (incluso)
        (date(2027, 4, 16), False),
        (date(2027, 7, 1), False),
    ],
)
def test_riscaldamento_periodo_a_cavallo_di_capodanno(giorno, atteso):
    assert riscaldamento_acceso(giorno, "10-15", "04-15") is atteso


def test_riscaldamento_periodo_nello_stesso_anno():
    assert riscaldamento_acceso(date(2026, 2, 1), "01-10", "03-31") is True
    assert riscaldamento_acceso(date(2026, 12, 1), "01-10", "03-31") is False


def test_stagioni():
    assert stagione(date(2026, 1, 15)) is Stagione.INVERNO
    assert stagione(date(2026, 4, 1)) is Stagione.PRIMAVERA
    assert stagione(date(2026, 7, 1)) is Stagione.ESTATE
    assert stagione(date(2026, 10, 1)) is Stagione.AUTUNNO
    assert stagione(date(2026, 12, 1)) is Stagione.INVERNO


# --- API casa ---

def test_api_protette_senza_login(client):
    assert client.get("/api/casa").status_code == 401
    assert client.get("/api/stanze").status_code == 401


def test_casa_valori_predefiniti(client_loggato):
    casa = client_loggato.get("/api/casa").json()
    assert casa["citta"] is None
    assert casa["riscaldamento_inizio"] == "10-15"
    assert casa["riscaldamento_fine"] == "04-15"


def test_aggiorna_casa(client_loggato):
    r = client_loggato.put(
        "/api/casa",
        json={"citta": "Bergamo", "latitudine": 45.69, "longitudine": 9.67,
              "riscaldamento_inizio": "11-1", "riscaldamento_fine": "03-31"},
    )
    assert r.status_code == 200
    assert r.json()["riscaldamento_inizio"] == "11-01"  # normalizzato
    assert client_loggato.get("/api/casa").json()["citta"] == "Bergamo"


def test_casa_data_non_valida(client_loggato):
    r = client_loggato.put("/api/casa", json={"riscaldamento_inizio": "13-40", "riscaldamento_fine": "04-15"})
    assert r.status_code == 422


# --- API stanze ---

STANZA = {"nome": "Soggiorno", "esposizione": "S", "distanza_finestra": "vicino",
          "termosifone_vicino": True, "umidita": "secca"}


def test_crud_stanze(client_loggato):
    r = client_loggato.post("/api/stanze", json=STANZA)
    assert r.status_code == 201
    stanza = r.json()
    assert stanza["nome"] == "Soggiorno" and stanza["termosifone_vicino"] is True

    r = client_loggato.put(f"/api/stanze/{stanza['id']}", json={**STANZA, "nome": "Sala", "esposizione": "E"})
    assert r.json()["nome"] == "Sala" and r.json()["esposizione"] == "E"

    assert len(client_loggato.get("/api/stanze").json()) == 1
    assert client_loggato.delete(f"/api/stanze/{stanza['id']}").status_code == 204
    assert client_loggato.get("/api/stanze").json() == []


def test_stanza_valori_non_ammessi(client_loggato):
    assert client_loggato.post("/api/stanze", json={**STANZA, "esposizione": "X"}).status_code == 422
    assert client_loggato.post("/api/stanze", json={**STANZA, "nome": "   "}).status_code == 422
    assert client_loggato.put("/api/stanze/999", json=STANZA).status_code == 404


# --- Meteo (Open-Meteo simulato) ---

RISPOSTA_OPEN_METEO = {
    "time": ["2026-12-08", "2026-12-09", "2026-12-10"],
    "temperature_2m_max": [9.5, 11.0, 7.2],
    "temperature_2m_min": [1.0, 2.5, -0.5],
    "relative_humidity_2m_mean": [80, 75, 90],
}


def test_meteo_senza_posizione(client_loggato):
    r = client_loggato.get("/api/meteo").json()
    assert r["disponibile"] is False


def test_meteo_scarica_e_usa_la_cache(client_loggato, monkeypatch):
    chiamate = []

    def finto_scarica(lat, lon):
        chiamate.append((lat, lon))
        return RISPOSTA_OPEN_METEO

    monkeypatch.setattr(meteo, "_scarica_previsioni", finto_scarica)
    client_loggato.put("/api/casa", json={"citta": "Bergamo", "latitudine": 45.69, "longitudine": 9.67})

    r = client_loggato.get("/api/meteo").json()
    assert r["disponibile"] is True
    assert [g["t_max"] for g in r["giorni"]] == [9.5, 11.0, 7.2]
    assert r["giorni"][2]["umidita"] == 90

    # Seconda richiesta: viene dalla cache, Open-Meteo non viene richiamato
    client_loggato.get("/api/meteo")
    assert len(chiamate) == 1


def test_meteo_non_disponibile_usa_cache_vecchia(client_loggato, monkeypatch):
    from app.db import SessionLocale
    from app.modelli import CacheMeteo

    client_loggato.put("/api/casa", json={"citta": "Bergamo", "latitudine": 45.69, "longitudine": 9.67})
    with SessionLocale() as db:
        db.add(CacheMeteo(id=1, latitudine=45.69, longitudine=9.67, dati=RISPOSTA_OPEN_METEO,
                          scaricato_il=datetime.now(timezone.utc) - timedelta(hours=5)))
        db.commit()

    def rete_assente(lat, lon):
        raise httpx.ConnectError("rete assente")

    monkeypatch.setattr(meteo, "_scarica_previsioni", rete_assente)
    r = client_loggato.get("/api/meteo").json()
    assert r["disponibile"] is True
    assert r["da_cache_vecchia"] is True


def test_meteo_non_disponibile_senza_cache(client_loggato, monkeypatch):
    def rete_assente(lat, lon):
        raise httpx.ConnectError("rete assente")

    monkeypatch.setattr(meteo, "_scarica_previsioni", rete_assente)
    client_loggato.put("/api/casa", json={"citta": "Bergamo", "latitudine": 45.69, "longitudine": 9.67})
    r = client_loggato.get("/api/meteo").json()
    assert r == {"disponibile": False, "motivo": "Meteo non raggiungibile in questo momento"}


def test_cerca_citta(client_loggato, monkeypatch):
    class FintaRisposta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"name": "Bergamo", "admin1": "Lombardia", "country": "Italia",
                                 "latitude": 45.69, "longitude": 9.67}]}

    monkeypatch.setattr(meteo.httpx, "get", lambda *a, **k: FintaRisposta())
    r = client_loggato.get("/api/casa/cerca-citta?q=Berg").json()
    assert r == [{"nome": "Bergamo", "zona": "Lombardia, Italia", "latitudine": 45.69, "longitudine": 9.67}]
