"""Test del modulo 4 lato database: pianificatore, pagina Oggi, tasto Fatto, storico.

La data di "oggi" è fissata al 15 gennaio 2027 (inverno), la casa in inverno è a 21 °C
con aria secca (35 %) e il meteo è disattivato.
"""

from datetime import date, datetime, timezone

import pytest

from app.api import cure as api_cure
from app.db import SessionLocale
from app.modelli import Pianta

OGGI = date(2027, 1, 15)


@pytest.fixture(autouse=True)
def oggi_fisso(monkeypatch):
    monkeypatch.setattr(api_cure, "oggi_locale", lambda: OGGI)


@pytest.fixture(autouse=True)
def inverno_secco(client_loggato):
    client_loggato.put("/api/casa", json={"temperatura_inverno": 21, "umidita_inverno": 35})


def crea_pianta(client, chiave="pothos", aggiunta=date(2027, 1, 1), **altri):
    specie = client.post("/api/specie/da-catalogo", json={"chiave": chiave}).json()
    p = client.post("/api/piante", json={"nome": altri.pop("nome", "Pianta"), "specie_id": specie["id"], **altri}).json()
    # Simula che la pianta sia stata aggiunta all'app in una certa data
    with SessionLocale() as db:
        db.get(Pianta, p["id"]).creata_il = datetime(aggiunta.year, aggiunta.month, aggiunta.day, 10, tzinfo=timezone.utc)
        db.commit()
    return p


def per_tipo(cure):
    return {s["tipo"]: s for s in cure["scadenze"]}


def test_cure_di_una_pianta_nuova(client_loggato):
    p = crea_pianta(client_loggato)
    cure = client_loggato.get(f"/api/piante/{p['id']}/cure").json()
    assert cure["clima"] == {"stagione": "inverno", "temperatura": 21.0, "umidita": 35}
    s = per_tipo(cure)

    # Pothos in inverno: base 12 giorni, aria secca in casa x0.85 → 10 giorni dal 1° gennaio
    acqua = s["annaffiatura"]
    assert acqua["intervallo"]["giorni_base"] == 12 and acqua["intervallo"]["giorni"] == 10
    assert acqua["data"] == "2027-01-11" and acqua["stato"] == "in_ritardo" and acqua["giorni_ritardo"] == 4
    assert "aria secca" in acqua["intervallo"]["correzioni"][0]["motivo"]

    # Concime sospeso in inverno, con data di ripresa
    assert s["concimazione"]["stato"] == "sospesa" and s["concimazione"]["data"] is None
    assert "primavera" in s["concimazione"]["intervallo"]["motivo_sospensione"]

    # Controllo ogni 14 giorni, con aria secca x0.75 → 10 giorni: 11 gennaio, in ritardo
    assert s["controllo"]["data"] == "2027-01-11" and s["controllo"]["stato"] == "in_ritardo"

    # Rinvaso: aggiunta il 1/1/2027 + 24 mesi = 1/1/2029 → primavera: 1/3/2029
    assert s["rinvaso"]["data"] == "2029-03-01"


def test_stanza_cambia_le_cure(client_loggato):
    stanza = client_loggato.post("/api/stanze", json={
        "nome": "Soggiorno", "esposizione": "S", "distanza_finestra": "vicino",
        "termosifone_vicino": True, "umidita": "secca"}).json()
    p = crea_pianta(client_loggato, stanza_id=stanza["id"])
    cure = client_loggato.get(f"/api/piante/{p['id']}/cure").json()
    acqua = per_tipo(cure)["annaffiatura"]["intervallo"]
    assert acqua["giorni"] == 6   # vedi test del motore
    assert per_tipo(cure)["controllo"]["intervallo"]["giorni"] == round(14 * 0.75)
    assert any("termosifone" in c for c in cure["consigli"])


def test_fatto_sposta_la_scadenza_e_annulla(client_loggato):
    p = crea_pianta(client_loggato)
    r = client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura"})
    assert r.status_code == 201 and r.json()["data"] == "2027-01-15"

    acqua = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["annaffiatura"]
    assert acqua["ultima"] == "2027-01-15" and acqua["data"] == "2027-01-25" and acqua["stato"] == "prossima"

    storico = client_loggato.get(f"/api/piante/{p['id']}/attivita").json()
    assert [a["tipo"] for a in storico] == ["annaffiatura"]

    client_loggato.delete(f"/api/attivita/{r.json()['id']}")
    acqua = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["annaffiatura"]
    assert acqua["stato"] == "in_ritardo"


def test_fatto_due_volte_nello_stesso_giorno(client_loggato):
    p = crea_pianta(client_loggato)
    a = client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura"}).json()
    b = client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura"}).json()
    assert a["id"] == b["id"]
    assert len(client_loggato.get(f"/api/piante/{p['id']}/attivita").json()) == 1


def test_fatto_ieri(client_loggato):
    p = crea_pianta(client_loggato)
    client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura", "data": "2027-01-14"})
    acqua = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["annaffiatura"]
    assert acqua["data"] == "2027-01-24"


def test_date_non_valide(client_loggato):
    p = crea_pianta(client_loggato)
    url = f"/api/piante/{p['id']}/attivita"
    assert client_loggato.post(url, json={"tipo": "annaffiatura", "data": "2027-01-16"}).status_code == 422
    assert client_loggato.post(url, json={"tipo": "annaffiatura", "data": "2025-01-01"}).status_code == 422
    assert client_loggato.post(url, json={"tipo": "potatura"}).status_code == 422
    assert client_loggato.delete("/api/attivita/999").status_code == 404


def test_rinvaso_dalla_data_di_acquisto(client_loggato):
    # Acquistata a marzo 2024: rinvaso previsto a marzo 2026, ormai passato.
    # A gennaio non si segnala in ritardo: si propone il 1° marzo 2027.
    p = crea_pianta(client_loggato, data_acquisto="2024-03-10")
    rinvaso = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["rinvaso"]
    assert rinvaso["data"] == "2027-03-01" and rinvaso["stato"] == "prossima"

    # Dopo il rinvaso registrato, il prossimo è tra 24 mesi (in primavera)
    client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "rinvaso"})
    rinvaso = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["rinvaso"]
    assert rinvaso["data"] == "2029-03-01"


def test_pagina_oggi(client_loggato):
    a = crea_pianta(client_loggato, nome="Annaffiare", aggiunta=date(2027, 1, 1))     # acqua e controllo l'11: in ritardo
    b = crea_pianta(client_loggato, chiave="zamioculcas", nome="Zamia", aggiunta=date(2027, 1, 15))  # tutto lontano
    oggi = client_loggato.get("/api/oggi").json()
    assert oggi["data"] == "2027-01-15" and oggi["clima"]["stagione"] == "inverno"

    ritardo = [(x["pianta"]["nome"], x["tipo"]) for x in oggi["in_ritardo"]]
    assert sorted(ritardo) == [("Annaffiare", "annaffiatura"), ("Annaffiare", "controllo")]
    assert all(x["giorni_ritardo"] == 4 for x in oggi["in_ritardo"])
    assert oggi["oggi"] == [] and oggi["fatte_oggi"] == 0
    assert all(x["pianta"]["id"] != b["id"] for x in oggi["in_ritardo"] + oggi["oggi"] + oggi["prossimi"])

    # Fatto tutto: la pagina si svuota
    for tipo in ("annaffiatura", "controllo"):
        client_loggato.post(f"/api/piante/{a['id']}/attivita", json={"tipo": tipo})
    client_loggato.post(f"/api/piante/{a['id']}/attivita", json={"tipo": "controllo"})  # doppione: conta una volta
    oggi = client_loggato.get("/api/oggi").json()
    assert oggi["in_ritardo"] == [] and oggi["oggi"] == []
    assert oggi["fatte_oggi"] == 2


def test_clima_predefinito_neutro(client_loggato):
    # Valori predefiniti dell'inverno (20 °C, 40 %): nessuna correzione
    client_loggato.put("/api/casa", json={"temperatura_inverno": 20, "umidita_inverno": 40})
    p = crea_pianta(client_loggato)
    acqua = per_tipo(client_loggato.get(f"/api/piante/{p['id']}/cure").json())["annaffiatura"]["intervallo"]
    assert acqua["giorni"] == 12 and acqua["correzioni"] == []


def test_prossimi_giorni(client_loggato):
    # Aggiunta il 7: acqua dopo 10 giorni → 17 gennaio, tra 2 giorni
    crea_pianta(client_loggato, nome="Domani", aggiunta=date(2027, 1, 7))
    oggi = client_loggato.get("/api/oggi").json()
    prossimi = [(x["tipo"], x["data"]) for x in oggi["prossimi"]]
    assert ("annaffiatura", "2027-01-17") in prossimi


def test_piante_non_piu_in_casa_escluse_da_oggi(client_loggato):
    p = crea_pianta(client_loggato)
    client_loggato.put(f"/api/piante/{p['id']}", json={"nome": "Pianta", "specie_id": p["specie"]["id"], "attiva": False})
    oggi = client_loggato.get("/api/oggi").json()
    assert oggi["in_ritardo"] == [] and oggi["oggi"] == [] and oggi["prossimi"] == []


def test_eliminare_la_pianta_elimina_lo_storico(client_loggato):
    p = crea_pianta(client_loggato)
    client_loggato.post(f"/api/piante/{p['id']}/attivita", json={"tipo": "annaffiatura"})
    client_loggato.delete(f"/api/piante/{p['id']}")
    from app.modelli import Attivita
    with SessionLocale() as db:
        assert db.query(Attivita).count() == 0
