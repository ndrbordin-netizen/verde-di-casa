"""Test del modulo 3: catalogo, schede specie, piante, foto."""

import io

import pytest
from PIL import Image

from app.config import impostazioni
from app.schemi import SpecieIn
from app.servizi import catalogo


# --- Catalogo ---

def test_catalogo_valido():
    """Ogni voce del catalogo deve rispettare le stesse regole delle schede inserite a mano."""
    voci = catalogo.catalogo()
    assert len(voci) >= 25
    chiavi = [v["chiave"] for v in voci]
    assert len(chiavi) == len(set(chiavi))
    for voce in voci:
        SpecieIn(**{c: voce.get(c) for c in catalogo.CAMPI_SCHEDA})


def test_guzmania_ha_il_ciclo_di_vita_speciale():
    guzmania = catalogo.voce_catalogo("guzmania")
    assert guzmania["rinvaso_mesi"] is None
    titoli = [e["titolo"] for e in guzmania["eventi_speciali"]]
    assert "Fioritura unica" in titoli and "Polloni" in titoli


@pytest.mark.parametrize("testo, chiave", [
    ("pothos", "pothos"),
    ("POTHOS", "pothos"),
    ("lingua di suocera", "sansevieria"),   # nome alternativo
    ("Spathiphyllum", "spathiphyllum"),     # nome scientifico
    ("orchid", "phalaenopsis"),             # inizio di parola
])
def test_ricerca_nel_catalogo(testo, chiave):
    assert catalogo.cerca_nel_catalogo(testo)[0]["chiave"] == chiave


# --- API specie ---

def test_specie_da_catalogo_una_sola_volta(client_loggato):
    r1 = client_loggato.post("/api/specie/da-catalogo", json={"chiave": "monstera"})
    r2 = client_loggato.post("/api/specie/da-catalogo", json={"chiave": "monstera"})
    assert r1.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.json()["origine"] == "catalogo"
    assert client_loggato.post("/api/specie/da-catalogo", json={"chiave": "inesistente"}).status_code == 404


def test_ricerca_specie_salvate_e_catalogo(client_loggato):
    client_loggato.post("/api/specie/da-catalogo", json={"chiave": "ficus-elastica"})
    client_loggato.post("/api/specie", json={"nome_comune": "Ficus ginseng"})
    risultati = client_loggato.get("/api/specie/cerca?q=ficus").json()
    tipi = {(r["nome_comune"], r["tipo"]) for r in risultati}
    assert ("Ficus elastica", "salvata") in tipi       # già salvata: non ripetuta come catalogo
    assert ("Ficus elastica", "catalogo") not in tipi
    assert ("Ficus ginseng", "salvata") in tipi
    assert ("Ficus lyrata", "catalogo") in tipi


def test_specie_manuale_con_valori_predefiniti(client_loggato):
    r = client_loggato.post("/api/specie", json={"nome_comune": "Felce di Boston", "acqua_estate_giorni": 4})
    assert r.status_code == 201
    s = r.json()
    assert s["origine"] == "manuale"
    assert s["acqua_estate_giorni"] == 4 and s["acqua_inverno_giorni"] == 14
    assert s["concime_stagioni"] == ["primavera", "estate"]


def test_modifica_specie_e_valori_non_validi(client_loggato):
    s = client_loggato.post("/api/specie/da-catalogo", json={"chiave": "pothos"}).json()
    dati = {k: v for k, v in s.items() if k in SpecieIn.model_fields}
    dati.update(acqua_estate_giorni=5, eventi_speciali=[{"titolo": "Talee", "descrizione": "In acqua"}])
    r = client_loggato.put(f"/api/specie/{s['id']}", json=dati)
    assert r.status_code == 200 and r.json()["acqua_estate_giorni"] == 5
    assert r.json()["eventi_speciali"][0]["titolo"] == "Talee"

    assert client_loggato.put(f"/api/specie/{s['id']}", json={**dati, "luce": "fortissima"}).status_code == 422
    assert client_loggato.put(f"/api/specie/{s['id']}", json={**dati, "acqua_estate_giorni": 0}).status_code == 422


# --- API piante ---

def _crea_pianta(client, **altri):
    specie = client.post("/api/specie/da-catalogo", json={"chiave": "pothos"}).json()
    dati = {"nome": "Pothos cucina", "specie_id": specie["id"], **altri}
    r = client.post("/api/piante", json=dati)
    assert r.status_code == 201, r.text
    return r.json()


def test_crud_pianta(client_loggato):
    stanza = client_loggato.post("/api/stanze", json={"nome": "Cucina", "esposizione": "E"}).json()
    p = _crea_pianta(client_loggato, stanza_id=stanza["id"], data_acquisto="2026-03-01", vaso_cm=14)
    assert p["specie"]["nome_comune"] == "Pothos" and p["stanza"]["nome"] == "Cucina"
    assert client_loggato.get("/api/stanze").json()[0]["numero_piante"] == 1

    dati = {"nome": "Pothos grande", "specie_id": p["specie"]["id"], "stanza_id": None, "attiva": False}
    r = client_loggato.put(f"/api/piante/{p['id']}", json=dati)
    assert r.json()["nome"] == "Pothos grande" and r.json()["stanza"] is None

    # Le piante non più in casa compaiono solo con ?tutte=true
    assert client_loggato.get("/api/piante").json() == []
    assert len(client_loggato.get("/api/piante?tutte=true").json()) == 1

    assert client_loggato.delete(f"/api/piante/{p['id']}").status_code == 204
    assert client_loggato.get(f"/api/piante/{p['id']}").status_code == 404


def test_pianta_collegamenti_non_validi(client_loggato):
    assert client_loggato.post("/api/piante", json={"nome": "X", "specie_id": 999}).status_code == 422
    specie = client_loggato.post("/api/specie", json={"nome_comune": "Y"}).json()
    r = client_loggato.post("/api/piante", json={"nome": "X", "specie_id": specie["id"], "stanza_id": 999})
    assert r.status_code == 422


def test_eliminare_stanza_lascia_la_pianta(client_loggato):
    stanza = client_loggato.post("/api/stanze", json={"nome": "Bagno", "esposizione": "N"}).json()
    p = _crea_pianta(client_loggato, stanza_id=stanza["id"])
    client_loggato.delete(f"/api/stanze/{stanza['id']}")
    assert client_loggato.get(f"/api/piante/{p['id']}").json()["stanza"] is None


def test_specie_in_uso_non_eliminabile(client_loggato):
    p = _crea_pianta(client_loggato)
    assert client_loggato.delete(f"/api/specie/{p['specie']['id']}").status_code == 409


# --- Foto ---

def _jpeg(larghezza, altezza, orientamento=None) -> bytes:
    immagine = Image.new("RGB", (larghezza, altezza), (40, 120, 50))
    buffer = io.BytesIO()
    if orientamento:
        exif = Image.Exif()
        exif[0x0112] = orientamento  # tag EXIF "Orientation"
        immagine.save(buffer, "JPEG", exif=exif)
    else:
        immagine.save(buffer, "JPEG")
    return buffer.getvalue()


def test_foto_ridimensionata_con_miniatura(client_loggato):
    p = _crea_pianta(client_loggato)
    r = client_loggato.post(f"/api/piante/{p['id']}/foto",
                            files={"file": ("foto.jpg", _jpeg(4000, 3000), "image/jpeg")})
    assert r.status_code == 200
    nome = r.json()["foto"]

    grande = Image.open(io.BytesIO(client_loggato.get(f"/api/foto/{nome}").content))
    assert grande.size == (1600, 1200)
    mini = Image.open(io.BytesIO(client_loggato.get(f"/api/foto/{nome.replace('.jpg', '_mini.jpg')}").content))
    assert max(mini.size) == 400


def test_foto_raddrizzata_secondo_exif(client_loggato):
    p = _crea_pianta(client_loggato)
    # Orientamento 6 = da ruotare di 90°: una foto 3000x2000 diventa verticale
    r = client_loggato.post(f"/api/piante/{p['id']}/foto",
                            files={"file": ("foto.jpg", _jpeg(3000, 2000, orientamento=6), "image/jpeg")})
    grande = Image.open(io.BytesIO(client_loggato.get(f"/api/foto/{r.json()['foto']}").content))
    assert grande.size == (1067, 1600)


def test_foto_sostituita_ed_eliminata(client_loggato):
    p = _crea_pianta(client_loggato)
    prima = client_loggato.post(f"/api/piante/{p['id']}/foto",
                                files={"file": ("a.jpg", _jpeg(800, 600), "image/jpeg")}).json()["foto"]
    seconda = client_loggato.post(f"/api/piante/{p['id']}/foto",
                                  files={"file": ("b.jpg", _jpeg(800, 600), "image/jpeg")}).json()["foto"]
    cartella = impostazioni.cartella_foto
    assert not (cartella / prima).exists()           # la vecchia foto viene cancellata
    assert (cartella / seconda).exists()

    client_loggato.delete(f"/api/piante/{p['id']}")   # eliminando la pianta spariscono le foto
    assert not (cartella / seconda).exists()
    assert not (cartella / seconda.replace(".jpg", "_mini.jpg")).exists()


def test_file_non_immagine_rifiutato(client_loggato):
    p = _crea_pianta(client_loggato)
    r = client_loggato.post(f"/api/piante/{p['id']}/foto",
                            files={"file": ("x.jpg", b"non sono una foto", "image/jpeg")})
    assert r.status_code == 422


def test_foto_protette_e_nomi_sicuri(client, client_loggato):
    p = _crea_pianta(client_loggato)
    nome = client_loggato.post(f"/api/piante/{p['id']}/foto",
                               files={"file": ("a.jpg", _jpeg(500, 500), "image/jpeg")}).json()["foto"]
    assert client_loggato.get("/api/foto/..%2F..%2Fapp%2Fconfig.py").status_code == 404
    assert client_loggato.get("/api/foto/nonvalido.jpg").status_code == 404
    client_loggato.post("/api/auth/logout")
    assert client.get(f"/api/foto/{nome}").status_code == 401


def test_valori_vuoti_restano_vuoti(client_loggato):
    """Rinvaso o concime "non serve" (None) non devono diventare il valore predefinito."""
    guzmania = client_loggato.post("/api/specie/da-catalogo", json={"chiave": "guzmania"}).json()
    assert guzmania["rinvaso_mesi"] is None
    s = client_loggato.post("/api/specie", json={"nome_comune": "Tillandsia", "concime_giorni": None,
                                                 "rinvaso_mesi": None}).json()
    assert s["concime_giorni"] is None and s["rinvaso_mesi"] is None
