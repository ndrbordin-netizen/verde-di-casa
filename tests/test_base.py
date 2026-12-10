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


def test_statici_sempre_ricontrollati(client):
    # CSS e JS vanno ricontrollati a ogni apertura, se no dopo un aggiornamento il browser
    # mescola un CSS vecchio con le pagine nuove
    css = client.get("/static/css/app.css")
    assert css.headers["cache-control"] == "no-cache"
    non_cambiato = client.get("/static/css/app.css", headers={"if-none-match": css.headers["etag"]})
    assert non_cambiato.status_code == 304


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


def test_blocco_non_aggirabile_cambiando_x_forwarded_for(client):
    auth._tentativi_falliti.clear()
    # Chi attacca può scrivere i primi valori dell'header; l'ultimo lo aggiunge il proxy (Caddy)
    for i in range(auth.TENTATIVI_MASSIMI):
        client.post("/api/auth/login", json={"password": "no"}, headers={"X-Forwarded-For": f"10.0.0.{i}, 5.6.7.8"})
    r = client.post("/api/auth/login", json={"password": "password-di-prova"}, headers={"X-Forwarded-For": "10.9.9.9, 5.6.7.8"})
    assert r.status_code == 429
    auth._tentativi_falliti.clear()


def test_blocco_totale_da_molti_indirizzi(client):
    auth._tentativi_falliti.clear()
    for i in range(auth.TENTATIVI_MASSIMI_TOTALI):
        client.post("/api/auth/login", json={"password": "no"}, headers={"X-Forwarded-For": f"1.2.{i}.4"})
    r = client.post("/api/auth/login", json={"password": "password-di-prova"}, headers={"X-Forwarded-For": "9.9.9.9"})
    assert r.status_code == 429
    auth._tentativi_falliti.clear()
