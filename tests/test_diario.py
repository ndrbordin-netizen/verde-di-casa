"""Test del diario fotografico."""

import io
from datetime import date

import pytest
from PIL import Image

from app.config import impostazioni
from app.servizi import foto as servizio_foto
from app.servizi import tempo

OGGI = date(2026, 6, 15)


@pytest.fixture(autouse=True)
def oggi_fisso(monkeypatch):
    monkeypatch.setattr(tempo, "oggi", lambda: OGGI)


def jpeg(data_exif: str | None = None, colore=(40, 120, 50)) -> bytes:
    immagine = Image.new("RGB", (800, 600), colore)
    buffer = io.BytesIO()
    if data_exif:
        exif = Image.Exif()
        exif.get_ifd(0x8769)[36867] = data_exif  # DateTimeOriginal
        immagine.save(buffer, "JPEG", exif=exif)
    else:
        immagine.save(buffer, "JPEG")
    return buffer.getvalue()


def file_foto(nome: str) -> bool:
    return (impostazioni.cartella_foto / nome).is_file()


@pytest.fixture
def pianta(client_loggato):
    specie = client_loggato.post("/api/specie", json={"nome_comune": "Pothos"}).json()
    return client_loggato.post("/api/piante", json={"nome": "Pothos", "specie_id": specie["id"]}).json()


def carica(client, pianta_id, contenuto=None, **dati):
    return client.post(f"/api/piante/{pianta_id}/diario",
                       files={"file": ("f.jpg", contenuto or jpeg(), "image/jpeg")}, data=dati)


def test_data_scatto_da_exif():
    assert servizio_foto.data_scatto(jpeg("2025:04:03 10:20:30")) == date(2025, 4, 3)
    assert servizio_foto.data_scatto(jpeg()) is None
    assert servizio_foto.data_scatto(jpeg("data rotta")) is None
    assert servizio_foto.data_scatto(b"non una foto") is None


def test_aggiungi_con_data_exif_e_nota(client_loggato, pianta):
    r = carica(client_loggato, pianta["id"], jpeg("2026:05:01 09:00:00"), nota="  Prima foglia nuova  ")
    assert r.status_code == 201, r.text
    voce = r.json()
    assert voce["data"] == "2026-05-01"
    assert voce["nota"] == "Prima foglia nuova"
    assert file_foto(voce["foto"]) and file_foto(servizio_foto.nome_miniatura(voce["foto"]))


def test_senza_exif_usa_oggi_e_exif_futuro_ignorato(client_loggato, pianta):
    assert carica(client_loggato, pianta["id"]).json()["data"] == OGGI.isoformat()
    assert carica(client_loggato, pianta["id"], jpeg("2030:01:01 00:00:00")).json()["data"] == OGGI.isoformat()


def test_data_scelta_a_mano(client_loggato, pianta):
    assert carica(client_loggato, pianta["id"], jpeg("2026:05:01 09:00:00"), data="2026-03-10").json()["data"] == "2026-03-10"
    assert carica(client_loggato, pianta["id"], data="2026-07-01").status_code == 422


def test_prima_foto_diventa_principale(client_loggato, pianta):
    voce = carica(client_loggato, pianta["id"]).json()
    p = client_loggato.get(f"/api/piante/{pianta['id']}").json()
    assert p["foto"] and p["foto"] != voce["foto"]  # copia indipendente
    # la seconda non cambia la principale
    carica(client_loggato, pianta["id"])
    assert client_loggato.get(f"/api/piante/{pianta['id']}").json()["foto"] == p["foto"]


def test_elenco_dal_piu_recente(client_loggato, pianta):
    carica(client_loggato, pianta["id"], data="2026-01-10", nota="a")
    carica(client_loggato, pianta["id"], data="2026-06-01", nota="b")
    carica(client_loggato, pianta["id"], data="2026-03-05", nota="c")
    note = [v["nota"] for v in client_loggato.get(f"/api/piante/{pianta['id']}/diario").json()]
    assert note == ["b", "c", "a"]


def test_modifica_data_e_nota(client_loggato, pianta):
    voce = carica(client_loggato, pianta["id"]).json()
    r = client_loggato.put(f"/api/diario/{voce['id']}", json={"data": "2026-02-02", "nota": ""})
    assert r.status_code == 200
    assert r.json()["data"] == "2026-02-02" and r.json()["nota"] is None
    assert client_loggato.put(f"/api/diario/{voce['id']}", json={"data": "2027-01-01"}).status_code == 422


def test_elimina_cancella_i_file(client_loggato, pianta):
    voce = carica(client_loggato, pianta["id"]).json()
    assert client_loggato.delete(f"/api/diario/{voce['id']}").status_code == 204
    assert not file_foto(voce["foto"])
    assert client_loggato.get(f"/api/piante/{pianta['id']}/diario").json() == []
    # la foto principale (copia) resta
    assert file_foto(client_loggato.get(f"/api/piante/{pianta['id']}").json()["foto"])


def test_usa_come_principale(client_loggato, pianta):
    carica(client_loggato, pianta["id"])
    vecchia = client_loggato.get(f"/api/piante/{pianta['id']}").json()["foto"]
    seconda = carica(client_loggato, pianta["id"], jpeg(colore=(200, 0, 0))).json()
    p = client_loggato.post(f"/api/diario/{seconda['id']}/principale").json()
    assert p["foto"] not in (vecchia, seconda["foto"])
    assert not file_foto(vecchia)
    assert file_foto(seconda["foto"])


def test_foto_principale_entra_nel_diario(client_loggato, pianta):
    r = client_loggato.post(f"/api/piante/{pianta['id']}/foto",
                            files={"file": ("f.jpg", jpeg("2026:04:20 08:00:00"), "image/jpeg")})
    diario = client_loggato.get(f"/api/piante/{pianta['id']}/diario").json()
    assert len(diario) == 1
    assert diario[0]["data"] == "2026-04-20"
    assert diario[0]["foto"] != r.json()["foto"]


def test_eliminare_la_pianta_cancella_il_diario(client_loggato, pianta):
    voce = carica(client_loggato, pianta["id"]).json()
    principale = client_loggato.get(f"/api/piante/{pianta['id']}").json()["foto"]
    assert client_loggato.delete(f"/api/piante/{pianta['id']}").status_code == 204
    assert not file_foto(voce["foto"]) and not file_foto(principale)


def test_file_non_valido_e_404(client_loggato, pianta):
    assert carica(client_loggato, pianta["id"], b"ciao").status_code == 422
    assert carica(client_loggato, 999).status_code == 404
    assert client_loggato.delete("/api/diario/999").status_code == 404
    assert client_loggato.get("/api/piante/999/diario").status_code == 404


def test_richiede_login(client):
    assert client.get("/api/piante/1/diario").status_code == 401
