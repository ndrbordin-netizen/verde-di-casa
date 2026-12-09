"""Test della valutazione della luce (stima e misura con foto) e della quantità d'acqua."""

import io
from datetime import date

import pytest
from PIL import Image

from app.cure import acqua, luce
from app.cure.motore import DatiSpecie
from app.db import SessionLocale
from app.modelli import Pianta
from app.servizi import luce_foto
from app.servizi.foto import ErroreFoto

ESTATE, INVERNO, APRILE = date(2026, 7, 10), date(2027, 1, 15), date(2027, 4, 10)


# ---------------------------------------------------------------------------
# Luce: stima dalla posizione
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("esposizione, distanza, schermatura, atteso", [
    ("S", "vicino", "nessuna", "diretta"),
    ("S", "medio", "nessuna", "intensa"),
    ("S", "lontano", "nessuna", "media"),
    ("E", "vicino", "nessuna", "intensa"),
    ("O", "lontano", "nessuna", "bassa"),
    ("N", "vicino", "nessuna", "media"),
    ("N", "medio", "nessuna", "bassa"),
    ("S", "vicino", "tenda", "intensa"),       # la tenda toglie un livello
    ("E", "medio", "ostacolo", "bassa"),
    ("N", "lontano", "ostacolo", "bassa"),     # non si scende sotto "bassa"
])
def test_stima_da_posizione(esposizione, distanza, schermatura, atteso):
    assert luce.stima_da_posizione(esposizione, distanza, schermatura) == atteso


@pytest.mark.parametrize("lux, atteso", [(200, "bassa"), (999, "bassa"), (1000, "media"), (4999, "media"),
                                         (5000, "intensa"), (19999, "intensa"), (20000, "diretta"), (60000, "diretta")])
def test_livello_da_lux(lux, atteso):
    assert luce.livello_da_lux(lux) == atteso


# ---------------------------------------------------------------------------
# Luce: confronto con quello che vuole la specie
# ---------------------------------------------------------------------------

def test_luce_giusta():
    v = luce.valuta("media", "E", "medio")
    assert (v.ricevuta, v.origine, v.esito) == ("media", "stima", "giusta")


def test_piu_luce_va_bene_per_piante_da_luce_media():
    assert luce.valuta("bassa", "E", "vicino").esito == "giusta"


def test_poca_luce():
    v = luce.valuta("intensa", "E", "lontano")
    assert v.esito == "poca" and "troppo poca" in v.messaggio and "avvicinala" in v.messaggio
    assert "un po' poca" in luce.valuta("intensa", "E", "medio").messaggio


def test_poca_luce_a_nord_consiglia_di_cambiare_stanza():
    assert "stanza esposta a sud" in luce.valuta("intensa", "N", "vicino").messaggio


def test_sole_diretto_brucia_solo_in_primavera_ed_estate():
    assert luce.valuta("media", "S", "vicino", sole_forte=True).esito == "troppa"
    inverno = luce.valuta("media", "S", "vicino", sole_forte=False)
    assert inverno.esito == "giusta" and "primavera" in inverno.messaggio
    assert luce.valuta("diretta", "S", "vicino").esito == "giusta"


def test_la_misura_prevale_sulla_stima():
    v = luce.valuta("intensa", "N", "lontano", lux_misurati=8000.4)
    assert (v.ricevuta, v.origine, v.esito, v.lux) == ("intensa", "misura", "giusta", 8000)


def test_misura_senza_stanza():
    assert luce.valuta("media", None, None, lux_misurati=300).esito == "poca"


def test_senza_stanza_ne_misura():
    v = luce.valuta("media", None, None)
    assert v.ricevuta is None and v.esito == "sconosciuta"


# ---------------------------------------------------------------------------
# Luce: dai dati di scatto ai lux
# ---------------------------------------------------------------------------

def test_lux_da_scatto():
    # EV100 = log2(4 / (1/250)) - log2(100/100) ≈ 9.97 → ~1000 cd/m² · π / 0.85 / 8
    assert luce.lux_da_scatto(1 / 250, 2.0, 100) == pytest.approx(462, rel=0.01)
    # Il doppio della luce: tempo dimezzato a parità del resto
    assert luce.lux_da_scatto(1 / 500, 2.0, 100) == pytest.approx(2 * luce.lux_da_scatto(1 / 250, 2.0, 100))
    # ISO doppi = metà della luce
    assert luce.lux_da_scatto(1 / 250, 2.0, 200) == pytest.approx(luce.lux_da_scatto(1 / 250, 2.0, 100) / 2)


def test_lux_corretti_dalla_luminosita_della_foto():
    base = luce.lux_da_scatto(1 / 250, 2.0, 100)
    assert luce.lux_da_scatto(1 / 250, 2.0, 100, 0.18) == pytest.approx(base)
    assert luce.lux_da_scatto(1 / 250, 2.0, 100, 0.36) == pytest.approx(2 * base)
    assert luce.lux_da_scatto(1 / 250, 2.0, 100, 1.0) == pytest.approx(4 * base)    # correzione limitata


def test_dati_di_scatto_non_validi():
    with pytest.raises(ValueError):
        luce.lux_da_scatto(0, 2.0, 100)


def foto_con_exif(tempo=1 / 250, diaframma=2.0, iso=100, ora="12:30:00", grigio=118):
    """JPEG di un foglio (grigio uniforme) con i dati di scatto."""
    immagine = Image.new("RGB", (200, 150), (grigio, grigio, grigio))
    exif = Image.Exif()
    dati = exif.get_ifd(0x8769)
    if tempo:
        dati[luce_foto.TAG_TEMPO] = tempo
        dati[luce_foto.TAG_DIAFRAMMA] = diaframma
        dati[luce_foto.TAG_ISO] = iso
    if ora:
        dati[luce_foto.TAG_DATA_SCATTO] = f"2026:07:10 {ora}"
    buffer = io.BytesIO()
    immagine.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def test_misura_da_foto():
    m = luce_foto.misura(foto_con_exif())
    # Grigio 118 ≈ 18 % lineare: nessuna correzione
    assert m.lux == pytest.approx(luce.lux_da_scatto(1 / 250, 2.0, 100), rel=0.05)
    assert m.ora_scatto == 12 and m.avvisi == []


def test_misura_lontano_da_mezzogiorno_avvisa():
    assert "18" in luce_foto.misura(foto_con_exif(ora="18:10:00")).avvisi[0]


def test_misura_foto_troppo_scura_avvisa():
    assert any("molto scura" in a for a in luce_foto.misura(foto_con_exif(grigio=10)).avvisi)


def test_foto_senza_dati_di_scatto():
    with pytest.raises(ErroreFoto, match="dati di scatto"):
        luce_foto.misura(foto_con_exif(tempo=None))


def test_file_non_immagine():
    with pytest.raises(ErroreFoto):
        luce_foto.misura(b"non sono una foto")


# ---------------------------------------------------------------------------
# Quantità d'acqua
# ---------------------------------------------------------------------------

POTHOS = DatiSpecie(acqua_estate_giorni=7, acqua_inverno_giorni=12)
FICUS = DatiSpecie(acqua_estate_giorni=10, acqua_inverno_giorni=14)
ZAMIA = DatiSpecie(acqua_estate_giorni=21, acqua_inverno_giorni=30)


def test_senza_vaso_nessuna_quantita():
    assert acqua.quantita_acqua(POTHOS, None, ESTATE) is None


def test_quantita_pothos():
    # 14 cm: 0.65 · 14³ = 1.78 litri di terra; un quarto in estate ≈ 446 → 450 ml
    q = acqua.quantita_acqua(POTHOS, 14, ESTATE)
    assert q.ml == 450 and q.testo == "circa 450 ml (2 bicchieri)"
    assert "fori" in q.metodo
    assert acqua.quantita_acqua(POTHOS, 14, INVERNO).ml == 300      # x0.70
    assert acqua.quantita_acqua(POTHOS, 14, APRILE).ml == 400       # x0.85


def test_succulente_ricevono_meno_acqua():
    pothos, ficus, zamia = (acqua.quantita_acqua(s, 20, ESTATE).ml for s in (POTHOS, FICUS, ZAMIA))
    assert pothos > ficus > zamia
    assert "asciutta in tutto il vaso" in acqua.quantita_acqua(ZAMIA, 20, ESTATE).metodo


def test_quantita_minima():
    assert acqua.quantita_acqua(ZAMIA, 6, INVERNO).ml == 50


@pytest.mark.parametrize("ml, atteso", [
    (50, "circa 50 ml (mezzo bicchiere)"),
    (200, "circa 200 ml (1 bicchiere)"),
    (300, "circa 300 ml (1 bicchiere e mezzo)"),
    (750, "circa 750 ml (4 bicchieri)"),
    (1000, "circa 1 litro"),
    (1150, "circa 1,1 litri"),
    (4400, "circa 4,4 litri"),
])
def test_testo_quantita(ml, atteso):
    assert acqua.testo_quantita(ml) == atteso


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture
def pianta(client_loggato):
    stanza = client_loggato.post("/api/stanze", json={"nome": "Studio", "esposizione": "N"}).json()
    specie = client_loggato.post("/api/specie/da-catalogo", json={"chiave": "pothos"}).json()
    return client_loggato.post("/api/piante", json={
        "nome": "Pothos", "specie_id": specie["id"], "stanza_id": stanza["id"], "vaso_cm": 14}).json()


def test_nuovi_campi_della_pianta(client_loggato, pianta):
    assert pianta["distanza_finestra"] is None and pianta["schermatura"] == "nessuna"
    assert pianta["stanza"]["distanza_finestra"] == "medio"
    dati = {"nome": "Pothos", "specie_id": pianta["specie"]["id"], "stanza_id": pianta["stanza"]["id"],
            "vaso_cm": 14, "distanza_finestra": "vicino", "schermatura": "tenda"}
    r = client_loggato.put(f"/api/piante/{pianta['id']}", json=dati)
    assert r.status_code == 200
    assert (r.json()["distanza_finestra"], r.json()["schermatura"]) == ("vicino", "tenda")
    assert client_loggato.put(f"/api/piante/{pianta['id']}", json={**dati, "schermatura": "muro"}).status_code == 422


def test_cure_con_luce_e_quantita(client_loggato, pianta):
    cure = client_loggato.get(f"/api/piante/{pianta['id']}/cure").json()
    # Stanza a nord, distanza media: poca luce; il pothos vuole luce media
    assert cure["luce"]["ricevuta"] == "bassa" and cure["luce"]["voluta"] == "media"
    assert cure["luce"]["esito"] == "poca" and cure["luce"]["origine"] == "stima"
    assert cure["luce"]["stima"] == "bassa"
    acqua_ = next(s for s in cure["scadenze"] if s["tipo"] == "annaffiatura")
    assert acqua_["quantita"]["ml"] > 0 and "ml" in acqua_["quantita"]["testo"]
    assert all("quantita" not in s for s in cure["scadenze"] if s["tipo"] != "annaffiatura")


def test_distanza_della_pianta_prevale_su_quella_della_stanza(client_loggato, pianta):
    client_loggato.put(f"/api/piante/{pianta['id']}", json={
        "nome": "Pothos", "specie_id": pianta["specie"]["id"], "stanza_id": pianta["stanza"]["id"],
        "distanza_finestra": "vicino"})
    cure = client_loggato.get(f"/api/piante/{pianta['id']}/cure").json()
    assert cure["luce"]["ricevuta"] == "media" and cure["luce"]["esito"] == "giusta"
    motivi = [c["motivo"] for s in cure["scadenze"] if s["intervallo"] for c in s["intervallo"]["correzioni"]]
    assert "vicino alla finestra" in motivi
    # Senza vaso: nessuna quantità
    acqua_ = next(s for s in cure["scadenze"] if s["tipo"] == "annaffiatura")
    assert acqua_["quantita"] is None


def test_misura_luce_con_foto(client_loggato, pianta):
    foto = foto_con_exif(tempo=1 / 4000, diaframma=2.0, iso=25)   # sole sul foglio
    r = client_loggato.post(f"/api/piante/{pianta['id']}/luce", files={"file": ("foglio.jpg", foto, "image/jpeg")})
    assert r.status_code == 200
    dati = r.json()
    assert dati["origine"] == "misura" and dati["lux"] > 20000 and dati["ricevuta"] == "diretta"
    assert dati["misurata_il"] is not None and dati["avvisi"] == []
    assert dati["stima"] == "bassa"   # la stima dalla posizione resta visibile per confronto
    with SessionLocale() as db:
        assert db.get(Pianta, pianta["id"]).lux_misurati == dati["lux"]
    # La foto non viene salvata nel diario
    assert client_loggato.get(f"/api/piante/{pianta['id']}/diario").json() == []

    r = client_loggato.delete(f"/api/piante/{pianta['id']}/luce")
    assert r.status_code == 200 and r.json()["origine"] == "stima" and r.json()["lux"] is None


def test_misura_luce_foto_senza_dati(client_loggato, pianta):
    r = client_loggato.post(f"/api/piante/{pianta['id']}/luce",
                            files={"file": ("foglio.jpg", foto_con_exif(tempo=None), "image/jpeg")})
    assert r.status_code == 422 and "dati di scatto" in r.json()["detail"]


def test_quantita_nella_pagina_oggi(client_loggato, pianta):
    oggi = client_loggato.get("/api/oggi").json()
    voci = oggi["in_ritardo"] + oggi["oggi"] + oggi["prossimi"]
    acqua_ = [v for v in voci if v["tipo"] == "annaffiatura"]
    assert all(v["quantita"]["ml"] > 0 for v in acqua_)
