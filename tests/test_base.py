"""Test del modulo 1: salute dell'app, accesso, PWA."""

from app import auth


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"stato": "ok", "database": True}


def test_pagina_principale_e_pwa(client):
    assert "Verde di Casa" in client.get("/").text
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["display"] == "standalone"
    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "javascript" in sw.headers["content-type"]
    assert client.get("/static/js/vendor/alpine.min.js").status_code == 200


def test_stato_iniziale_non_loggato(client):
    r = client.get("/api/auth/stato")
    assert r.json() == {"loggato": False, "password_configurata": True}


def test_login_password_errata(client):
    r = client.post("/api/auth/login", json={"password": "sbagliata"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Password errata"
    assert client.get("/api/auth/stato").json()["loggato"] is False


def test_login_e_logout(client):
    r = client.post("/api/auth/login", json={"password": "password-di-prova"})
    assert r.status_code == 200
    assert "verde_sessione" in client.cookies
    assert client.get("/api/auth/stato").json()["loggato"] is True

    client.post("/api/auth/logout")
    assert client.get("/api/auth/stato").json()["loggato"] is False


def test_blocco_dopo_troppi_tentativi(client):
    auth._tentativi_falliti.clear()
    for _ in range(auth.TENTATIVI_MASSIMI):
        assert client.post("/api/auth/login", json={"password": "no"}).status_code == 401
    # Anche con la password giusta, ora è bloccato
    r = client.post("/api/auth/login", json={"password": "password-di-prova"})
    assert r.status_code == 429
    auth._tentativi_falliti.clear()
