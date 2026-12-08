"""Test delle notifiche push e del promemoria giornaliero (nessun invio vero)."""

import base64
from datetime import date, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException

from app.config import impostazioni
from app.db import SessionLocale
from app.modelli import InvioPromemoria, IscrizionePush
from app.servizi import promemoria, push, tempo
from scripts.genera_vapid import genera
from tests.test_pianificatore import OGGI, crea_pianta

PUBBLICA, PRIVATA = genera()


def b64url(dati: bytes) -> str:
    return base64.urlsafe_b64encode(dati).rstrip(b"=").decode()


def chiavi_browser() -> dict:
    """Chiavi come le genera un browser vero (p256dh = punto pubblico, auth = 16 byte)."""
    chiave = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"p256dh": b64url(chiave), "auth": b64url(b"0123456789abcdef")}


def iscrizione(n=1) -> dict:
    return {"endpoint": f"https://push.esempio.it/dispositivo-{n}", "keys": chiavi_browser(), "dispositivo": "iPhone"}


class RispostaFinta:
    def __init__(self, stato):
        self.status_code = stato
        self.text = ""
        self.headers = {}


@pytest.fixture(autouse=True)
def oggi_fisso(monkeypatch):
    monkeypatch.setattr(tempo, "oggi", lambda: OGGI)
    from app.api import cure
    monkeypatch.setattr(cure, "oggi_locale", lambda: OGGI)


@pytest.fixture
def vapid(monkeypatch):
    monkeypatch.setattr(impostazioni, "vapid_public_key", PUBBLICA)
    monkeypatch.setattr(impostazioni, "vapid_private_key", PRIVATA)
    monkeypatch.setattr(impostazioni, "vapid_subject", "mailto:prova@esempio.it")


@pytest.fixture
def invii(monkeypatch):
    """Sostituisce webpush: registra gli invii; esiti[endpoint] = codice HTTP di errore."""
    registro = {"invii": [], "esiti": {}}

    def finto(subscription_info, data, **altri):
        stato = registro["esiti"].get(subscription_info["endpoint"])
        if stato:
            raise WebPushException("errore", response=RispostaFinta(stato))
        registro["invii"].append({"endpoint": subscription_info["endpoint"], "data": data, **altri})

    monkeypatch.setattr(push, "webpush", finto)
    return registro


def oggi_con_cure(client):
    crea_pianta(client, nome="Pothos")
    crea_pianta(client, chiave="monstera", nome="Monstera")


# --- Chiavi VAPID ---
def test_chiavi_generate_funzionano_con_pywebpush(monkeypatch):
    """Invio completo con pywebpush vero (cifratura e firma), intercettando solo la rete."""
    import requests
    inviate = []

    def post(url, data=None, headers=None, timeout=None):
        inviate.append((url, data, headers))
        return RispostaFinta(201)

    monkeypatch.setattr(requests, "post", post)
    from pywebpush import webpush
    webpush(subscription_info={"endpoint": "https://push.esempio.it/x", "keys": chiavi_browser()},
            data='{"titolo": "prova"}', vapid_private_key=PRIVATA, vapid_claims={"sub": "mailto:a@esempio.it"})
    [(url, corpo, intestazioni)] = inviate
    assert url == "https://push.esempio.it/x"
    assert intestazioni["content-encoding"] == "aes128gcm" and b"prova" not in corpo  # cifrato
    assert PUBBLICA in intestazioni["authorization"]  # vapid t=...,k=<chiave pubblica>
    assert len(base64.urlsafe_b64decode(PUBBLICA + "==")) == 65


# --- API ---
def test_stato_senza_chiavi(client_loggato):
    stato = client_loggato.get("/api/push/stato").json()
    assert stato["configurato"] is False and stato["chiave_pubblica"] is None
    assert client_loggato.post("/api/push/iscrizione", json=iscrizione()).status_code == 503


def test_serve_il_login(client):
    assert client.get("/api/push/stato").status_code == 401
    assert client.post("/api/push/iscrizione", json=iscrizione()).status_code == 401


def test_iscrizione_e_disiscrizione(client_loggato, vapid):
    assert client_loggato.get("/api/push/stato").json()["chiave_pubblica"] == PUBBLICA
    dati = iscrizione()
    assert client_loggato.post("/api/push/iscrizione", json=dati).status_code == 201
    # La stessa iscrizione con chiavi nuove aggiorna, non duplica
    dati["keys"] = chiavi_browser()
    client_loggato.post("/api/push/iscrizione", json=dati)
    [d] = client_loggato.get("/api/push/stato").json()["dispositivi"]
    assert d["dispositivo"] == "iPhone"
    with SessionLocale() as db:
        assert db.query(IscrizionePush).one().p256dh == dati["keys"]["p256dh"]

    assert client_loggato.request("DELETE", "/api/push/iscrizione", json={"endpoint": dati["endpoint"]}).status_code == 204
    assert client_loggato.get("/api/push/stato").json()["dispositivi"] == []


def test_iscrizione_non_valida(client_loggato, vapid):
    dati = iscrizione()
    dati["endpoint"] = "http://non-sicuro.it/x"
    assert client_loggato.post("/api/push/iscrizione", json=dati).status_code == 422


def test_rimuovi_dispositivo(client_loggato, vapid):
    id_ = client_loggato.post("/api/push/iscrizione", json=iscrizione()).json()["id"]
    assert client_loggato.delete(f"/api/push/iscrizione/{id_}").status_code == 204
    assert client_loggato.delete(f"/api/push/iscrizione/{id_}").status_code == 404


def test_notifica_di_prova(client_loggato, vapid, invii):
    assert client_loggato.post("/api/push/prova").status_code == 409  # nessun dispositivo
    client_loggato.post("/api/push/iscrizione", json=iscrizione(1))
    client_loggato.post("/api/push/iscrizione", json=iscrizione(2))
    r = client_loggato.post("/api/push/prova", json={"endpoint": "https://push.esempio.it/dispositivo-2"})
    assert r.status_code == 200 and r.json()["ok"] == 1
    [invio] = invii["invii"]
    assert invio["endpoint"].endswith("dispositivo-2") and "nessuna cura" in invio["data"]
    assert invio["vapid_claims"] == {"sub": "mailto:prova@esempio.it"} and invio["ttl"] == 12 * 3600

    invii["esiti"]["https://push.esempio.it/dispositivo-1"] = 500
    assert client_loggato.post("/api/push/prova", json={"endpoint": "https://push.esempio.it/dispositivo-1"}).status_code == 502


def test_iscrizione_scaduta_viene_eliminata(client_loggato, vapid, invii):
    client_loggato.post("/api/push/iscrizione", json=iscrizione(1))
    client_loggato.post("/api/push/iscrizione", json=iscrizione(2))
    invii["esiti"]["https://push.esempio.it/dispositivo-1"] = 410
    with SessionLocale() as db:
        assert push.invia_a_tutti(db, "t", "x") == {"ok": 1, "errore": 0, "eliminate": 1}
        assert [i.endpoint for i in db.query(IscrizionePush)] == ["https://push.esempio.it/dispositivo-2"]


def test_errori_temporanei_poi_eliminata(client_loggato, vapid, invii):
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    invii["esiti"]["https://push.esempio.it/dispositivo-1"] = 503
    with SessionLocale() as db:
        for _ in range(push.MAX_ERRORI_CONSECUTIVI - 1):
            push.invia_a_tutti(db, "t", "x")
        assert db.query(IscrizionePush).one().errori_consecutivi == push.MAX_ERRORI_CONSECUTIVI - 1
        push.invia_a_tutti(db, "t", "x")
        assert db.query(IscrizionePush).count() == 0


# --- Promemoria ---
def test_messaggio(client_loggato):
    with SessionLocale() as db:
        assert promemoria.componi_messaggio(db, OGGI) is None
    oggi_con_cure(client_loggato)
    cose = client_loggato.get("/api/oggi").json()
    attese = len(cose["in_ritardo"]) + len(cose["oggi"])
    with SessionLocale() as db:
        titolo, testo, totale = promemoria.componi_messaggio(db, OGGI)
    assert totale == attese > 0
    assert titolo.startswith(f"🌿 {totale} cure per oggi")
    assert "Pothos" in testo and "Monstera" in testo and "Controlla:" in testo


def test_messaggio_troppo_lungo_viene_accorciato(client_loggato):
    for i in range(30):
        crea_pianta(client_loggato, nome=f"Pianta con un nome lungo {i}")
    with SessionLocale() as db:
        _, testo, _ = promemoria.componi_messaggio(db, OGGI)
    assert len(testo) <= promemoria.LUNGHEZZA_MASSIMA and testo.endswith("…")


def test_promemoria_una_volta_al_giorno(client_loggato, vapid, invii):
    oggi_con_cure(client_loggato)
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    with SessionLocale() as db:
        primo = promemoria.invia_promemoria(db, OGGI, origine="scheduler")
        assert primo["esito"] == "inviato" and primo["dispositivi_ok"] == 1
        assert promemoria.invia_promemoria(db, OGGI, origine="cron") == {"esito": "gia_inviato"}
    assert len(invii["invii"]) == 1
    assert '"url": "/#/oggi"' in invii["invii"][0]["data"]
    ultimo = client_loggato.get("/api/push/stato").json()["ultimo_promemoria"]
    assert ultimo["giorno"] == OGGI.isoformat() and ultimo["esito"] == "inviato"


def test_niente_da_fare_niente_notifica(client_loggato, vapid, invii):
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "niente"
    assert invii["invii"] == []


def test_senza_dispositivi_il_giorno_non_viene_consumato(client_loggato, vapid, invii):
    oggi_con_cure(client_loggato)
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "nessun_dispositivo"
        assert db.query(InvioPromemoria).count() == 0
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "inviato"


def test_senza_chiavi_non_invia(client_loggato):
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "push_non_configurato"


def test_tutti_gli_invii_falliti(client_loggato, vapid, invii):
    oggi_con_cure(client_loggato)
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    invii["esiti"]["https://push.esempio.it/dispositivo-1"] = 500
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "errore"
        # Il giorno resta comunque registrato: niente raffiche di tentativi
        assert db.query(InvioPromemoria).one().esito == "errore"


def test_eccezione_imprevista_registrata(client_loggato, vapid, monkeypatch):
    client_loggato.post("/api/push/iscrizione", json=iscrizione())
    monkeypatch.setattr(promemoria, "componi_messaggio", lambda db, oggi: 1 / 0)
    with SessionLocale() as db:
        assert promemoria.invia_promemoria(db, OGGI)["esito"] == "errore"


# --- Cron esterno ---
def test_cron(client, vapid, invii, monkeypatch):
    assert client.post("/api/cron/promemoria").status_code == 404  # token vuoto: disattivo
    monkeypatch.setattr(impostazioni, "cron_token", "segreto-lungo")
    assert client.post("/api/cron/promemoria").status_code == 403
    assert client.post("/api/cron/promemoria", headers={"X-Cron-Token": "sbagliato"}).status_code == 403
    r = client.post("/api/cron/promemoria", headers={"X-Cron-Token": "segreto-lungo"})
    assert r.status_code == 200 and r.json()["esito"] == "nessun_dispositivo"
    assert client.get("/api/cron/promemoria?token=segreto-lungo").status_code == 200


# --- Scheduler ---
@pytest.mark.parametrize("ora,atteso", [(7, False), (8, True), (11, True), (12, False), (23, False)])
def test_recupero_all_avvio(ora, atteso):
    assert promemoria.serve_recupero(datetime(2027, 1, 15, ora, 30, tzinfo=tempo.fuso())) is atteso


def test_scheduler_ore_8_ora_italiana(monkeypatch):
    monkeypatch.setattr(tempo, "adesso", lambda: datetime(2027, 1, 15, 6, 0, tzinfo=tempo.fuso()))
    scheduler = promemoria.avvia_scheduler()
    try:
        [lavoro] = scheduler.get_jobs()  # alle 6 nessun recupero
        prossimo = lavoro.next_run_time
        assert (prossimo.hour, prossimo.minute) == (8, 0)
        assert prossimo.utcoffset().total_seconds() == 3600  # Europe/Rome in inverno
    finally:
        promemoria.ferma_scheduler()


def test_scheduler_con_recupero(monkeypatch):
    monkeypatch.setattr(tempo, "adesso", lambda: datetime(2027, 1, 15, 9, 10, tzinfo=tempo.fuso()))
    chiamate = []
    monkeypatch.setattr(promemoria, "_lavoro", lambda origine: chiamate.append(origine))
    scheduler = promemoria.avvia_scheduler()
    try:
        import time
        for _ in range(50):
            if chiamate:
                break
            time.sleep(0.05)
        assert chiamate == ["recupero"]
        time.sleep(0.2)  # lascia finire il thread dello scheduler
    finally:
        promemoria.ferma_scheduler()
