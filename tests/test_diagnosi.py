"""Test della diagnosi AI (client finto, nessuna chiamata vera)."""

from datetime import date

import anthropic
import pytest

from app.ai import diagnosi as servizio
from app.config import impostazioni
from app.db import SessionLocale
from app.modelli import Diagnosi, Pianta
from app.servizi import tempo
from tests.test_ai import ClientFinto, errore_http, foto_jpeg

OGGI = date(2026, 12, 8)


@pytest.fixture(autouse=True)
def oggi_fisso(monkeypatch):
    from app.api import cure

    monkeypatch.setattr(tempo, "oggi", lambda: OGGI)
    monkeypatch.setattr(cure, "oggi_locale", lambda: OGGI)  # la pagina Oggi importa la funzione per nome


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(impostazioni, "anthropic_api_key", "chiave-finta")
    monkeypatch.setattr(impostazioni, "anthropic_model", "modello-di-prova")
    from app.ai import client as client_ai

    def usa(*risposte, errore=None):
        """Il client finto restituisce le risposte nell'ordine dato."""
        finto = ClientFinto(errore=errore)
        coda = list(risposte)
        originale = finto.parse

        def parse(**parametri):
            if coda:
                finto.risultato = coda.pop(0)
            return originale(**parametri)

        finto.beta.messages.parse = parse
        monkeypatch.setattr(client_ai, "ottieni_client", lambda: finto)
        return finto

    return usa


def diagnosi_ai(**modifiche) -> servizio.DiagnosiAI:
    dati = dict(
        stato="attenzione", riepilogo="Troppa acqua: le radici soffrono.", foto_sufficiente=True, cosa_manca=None,
        cause=[servizio.CausaAI(causa="Ristagno d'acqua", probabilita="alta", spiegazione="Foglie gialle e molli."),
               servizio.CausaAI(causa="Poca luce", probabilita="bassa", spiegazione="Stanza a nord.")],
        cosa_fare_subito=["Sospendi le annaffiature", "  ", "Svuota il sottovaso"],
        cosa_evitare=["Non concimare ora"], ricontrollare_tra_giorni=7,
        cosa_ricontrollare="Se le foglie nuove sono sode.",
    )
    dati.update(modifiche)
    return servizio.DiagnosiAI(**dati)


def risposta(domande=(), diagnosi=None):
    return servizio.RispostaDiagnosiAI(domande=list(domande), diagnosi=diagnosi)


@pytest.fixture
def pianta(client_loggato):
    stanza = client_loggato.post("/api/stanze", json={"nome": "Studio", "esposizione": "N", "termosifone_vicino": True}).json()
    specie = client_loggato.post("/api/specie", json={"nome_comune": "Calathea", "acqua_estate_giorni": 5}).json()
    p = client_loggato.post("/api/piante", json={"nome": "Calathea", "specie_id": specie["id"],
                                                  "stanza_id": stanza["id"], "vaso_cm": 14}).json()
    client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura", "data": "2026-12-05"})
    client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura", "data": "2026-12-07"})
    return p


def invia(client, pianta_id, foto=True, **dati):
    files = {"file": ("f.jpg", foto_jpeg(), "image/jpeg")} if foto else None
    return client.post(f"/api/piante/{pianta_id}/diagnosi", files=files, data=dati)


# --- Contesto ---

def test_contesto_contiene_le_informazioni_utili(client_loggato, pianta):
    with SessionLocale() as db:
        testo = servizio.testo_contesto(db, db.get(Pianta, pianta["id"]), OGGI)
    assert "08/12/2026 (inverno)" in testo
    assert "Calathea" in testo
    assert "esposta a nord" in testo
    assert "Termosifone vicino: sì" in testo
    assert "Clima in casa" in testo
    assert "Vaso: 14 cm" in testo
    assert "07/12/2026, 05/12/2026 (l'ultima 1 giorni fa)" in testo
    assert "Intervallo di annaffiatura calcolato" in testo


# --- Flusso ---

def test_diagnosi_diretta(client_loggato, pianta, ai):
    finto = ai(risposta(diagnosi=diagnosi_ai()))
    r = invia(client_loggato, pianta["id"], descrizione="Foglie gialle e molli")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["stato_richiesta"] == "completata"
    assert d["stato"] == "attenzione"
    assert d["risultato"]["cause"][0]["causa"] == "Ristagno d'acqua"
    assert d["risultato"]["cosa_fare_subito"] == ["Sospendi le annaffiature", "Svuota il sottovaso"]
    assert d["ricontrollo_il"] == "2026-12-15"
    # all'AI arrivano foto, contesto e descrizione
    immagine, testo = finto.chiamate[0]["messages"][0]["content"]
    assert immagine["type"] == "image"
    assert "Foglie gialle e molli" in testo["text"] and "Termosifone vicino: sì" in testo["text"]
    assert finto.chiamate[0]["output_format"] is servizio.RispostaDiagnosiAI
    # la foto è finita anche nel diario
    diario = client_loggato.get(f"/api/piante/{pianta['id']}/diario").json()
    assert len(diario) == 1 and diario[0]["nota"].startswith("Foto per la diagnosi")


def test_domande_e_risposte(client_loggato, pianta, ai):
    finto = ai(
        risposta(domande=["Il terriccio è bagnato?", "Da quanto?", "Ci sono insetti?", "Quarta di troppo?"]),
        risposta(diagnosi=diagnosi_ai(stato="grave")),
    )
    d = invia(client_loggato, pianta["id"], descrizione="Foglie gialle", aggiungi_al_diario="false").json()
    assert d["stato_richiesta"] == "domande"
    assert len(d["domande"]) == 3  # mai più di 3
    assert client_loggato.get(f"/api/piante/{pianta['id']}/diario").json() == []

    r = client_loggato.post(f"/api/diagnosi/{d['id']}/risposte", json={"risposte": ["Sì, molto", "", "No"]})
    assert r.status_code == 200, r.text
    assert r.json()["stato"] == "grave"
    testo = finto.chiamate[1]["messages"][0]["content"][-1]["text"]
    assert "Risposta: Sì, molto" in testo
    assert "Risposta: non lo so" in testo
    # a diagnosi completa non si risponde più
    assert client_loggato.post(f"/api/diagnosi/{d['id']}/risposte", json={"risposte": []}).status_code == 409


def test_secondo_passo_senza_diagnosi_e_errore(client_loggato, pianta, ai):
    ai(risposta(domande=["Bagnato?"]), risposta(domande=["Ancora?"]))
    d = invia(client_loggato, pianta["id"], descrizione="x").json()
    r = client_loggato.post(f"/api/diagnosi/{d['id']}/risposte", json={"risposte": ["sì"]})
    assert r.status_code == 503
    # le risposte restano salvate per riprovare
    assert client_loggato.get(f"/api/diagnosi/{d['id']}").json()["risposte"] == ["sì"]


def test_foto_insufficiente(client_loggato, pianta, ai):
    ai(risposta(diagnosi=diagnosi_ai(foto_sufficiente=False, cosa_manca="Una foto da vicino del retro delle foglie.")))
    d = invia(client_loggato, pianta["id"]).json()
    assert d["risultato"]["foto_sufficiente"] is False
    assert "retro delle foglie" in d["risultato"]["cosa_manca"]


def test_solo_descrizione_senza_foto(client_loggato, pianta, ai):
    finto = ai(risposta(diagnosi=diagnosi_ai()))
    r = invia(client_loggato, pianta["id"], foto=False, descrizione="Punte secche")
    assert r.status_code == 201
    contenuto = finto.chiamate[0]["messages"][0]["content"]
    assert len(contenuto) == 1 and "FOTO: nessuna foto" in contenuto[0]["text"]


def test_serve_foto_o_descrizione(client_loggato, pianta, ai):
    finto = ai(risposta(diagnosi=diagnosi_ai()))
    assert invia(client_loggato, pianta["id"], foto=False).status_code == 422
    assert finto.chiamate == []


def test_errore_ai_non_lascia_diagnosi_ne_foto(client_loggato, pianta, ai):
    ai(errore=errore_http(anthropic.OverloadedError, 529))
    prima = set(impostazioni.cartella_foto.glob("*.jpg"))
    r = invia(client_loggato, pianta["id"], descrizione="Foglie gialle")
    assert r.status_code == 503 and "sovraccarico" in r.json()["detail"]
    with SessionLocale() as db:
        assert db.query(Diagnosi).count() == 0
    assert set(impostazioni.cartella_foto.glob("*.jpg")) == prima  # foto caricata già eliminata
    assert client_loggato.get(f"/api/piante/{pianta['id']}/diario").json() == []


def test_senza_ai(client_loggato, pianta):
    r = invia(client_loggato, pianta["id"], descrizione="Foglie gialle")
    assert r.status_code == 503 and "non è configurata" in r.json()["detail"]


# --- Storico e ricontrolli ---

def test_storico_e_ricontrollo_in_oggi(client_loggato, pianta, ai, monkeypatch):
    ai(risposta(diagnosi=diagnosi_ai(ricontrollare_tra_giorni=2)))
    d = invia(client_loggato, pianta["id"], descrizione="Foglie gialle").json()
    assert [x["id"] for x in client_loggato.get(f"/api/piante/{pianta['id']}/diagnosi").json()] == [d["id"]]

    assert client_loggato.get("/api/oggi").json()["ricontrolli"][0]["stato"] == "prossima"
    monkeypatch.setattr(tempo, "oggi", lambda: date(2026, 12, 11))
    from app.api import cure
    monkeypatch.setattr(cure, "oggi_locale", lambda: date(2026, 12, 11))
    [r] = client_loggato.get("/api/oggi").json()["ricontrolli"]
    assert r["stato"] == "in_ritardo" and r["giorni_ritardo"] == 1
    assert r["cosa"] == "Se le foglie nuove sono sode."

    client_loggato.post(f"/api/diagnosi/{d['id']}/ricontrollata")
    assert client_loggato.get("/api/oggi").json()["ricontrolli"] == []


def test_nuova_diagnosi_sostituisce_il_ricontrollo(client_loggato, pianta, ai):
    ai(risposta(diagnosi=diagnosi_ai(ricontrollare_tra_giorni=1)), risposta(diagnosi=diagnosi_ai(ricontrollare_tra_giorni=3)))
    invia(client_loggato, pianta["id"], descrizione="a")
    seconda = invia(client_loggato, pianta["id"], descrizione="b").json()
    ricontrolli = client_loggato.get("/api/oggi").json()["ricontrolli"]
    assert [r["diagnosi_id"] for r in ricontrolli] == [seconda["id"]]


def test_elimina_diagnosi_e_pianta(client_loggato, pianta, ai):
    ai(risposta(diagnosi=diagnosi_ai()), risposta(diagnosi=diagnosi_ai()))
    d = invia(client_loggato, pianta["id"], aggiungi_al_diario="false").json()
    assert (impostazioni.cartella_foto / d["foto"]).is_file()
    assert client_loggato.delete(f"/api/diagnosi/{d['id']}").status_code == 204
    assert not (impostazioni.cartella_foto / d["foto"]).is_file()

    d2 = invia(client_loggato, pianta["id"], aggiungi_al_diario="false").json()
    client_loggato.delete(f"/api/piante/{pianta['id']}")
    assert not (impostazioni.cartella_foto / d2["foto"]).is_file()


def test_limiti_della_risposta():
    dati = servizio._pulisci(diagnosi_ai(ricontrollare_tra_giorni=500, cause=[
        servizio.CausaAI(causa=f"c{i}", probabilita="bassa", spiegazione="") for i in range(8)]))
    assert dati["ricontrollare_tra_giorni"] == 60
    assert len(dati["cause"]) == 4
