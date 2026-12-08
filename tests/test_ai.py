"""Test delle funzioni AI con un client finto: nessuna chiamata vera ad Anthropic."""

import io
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from PIL import Image

from app.ai import client as client_ai
from app.ai import identifica
from app.config import impostazioni
from app.db import SessionLocale
from app.modelli import ChiamataAI


def foto_jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2400, 1800), (40, 120, 50)).save(buffer, "JPEG")
    return buffer.getvalue()


def scheda_ai(**modifiche) -> identifica.SchedaAI:
    dati = dict(
        nome_comune="Pothos", nome_scientifico="Epipremnum aureum", luce="media", luce_note=None,
        acqua_estate_giorni=7, acqua_inverno_giorni=12, acqua_note="Lascia asciugare.",
        umidita="media", umidita_note=None, temperatura_minima=12, concime_giorni=30,
        concime_stagioni=["estate", "primavera", "estate"], concime_note=None, rinvaso_mesi=24,
        rinvaso_note=None, controllo_giorni=14, tossica_animali=True, tossicita_note="Irritante.",
        ciclo_vita="Perenne.", eventi_speciali=[],
    )
    dati.update(modifiche)
    return identifica.SchedaAI(**dati)


def risposta_ai(**modifiche) -> identifica.RispostaAI:
    dati = dict(riconosciuta=True, confidenza="alta", motivo_incertezza=None, consigli_foto=None,
                alternative=[], scheda=scheda_ai())
    dati.update(modifiche)
    return identifica.RispostaAI(**dati)


class ClientFinto:
    """Imita client.beta.messages.parse: restituisce una risposta o solleva un errore."""

    def __init__(self, risultato=None, errore=None, stop_reason="end_turn"):
        self.risultato, self.errore, self.stop_reason = risultato, errore, stop_reason
        self.chiamate = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **parametri):
        self.chiamate.append(parametri)
        if self.errore:
            raise self.errore
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            parsed_output=self.risultato,
            model=parametri["model"],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500,
                                  cache_creation_input_tokens=0, cache_read_input_tokens=0),
        )


@pytest.fixture
def ai_attiva(monkeypatch):
    monkeypatch.setattr(impostazioni, "anthropic_api_key", "chiave-finta")
    monkeypatch.setattr(impostazioni, "anthropic_model", "modello-di-prova")
    monkeypatch.setattr(impostazioni, "ai_prezzo_input_mtok", 4.0)
    monkeypatch.setattr(impostazioni, "ai_prezzo_output_mtok", 20.0)

    def usa(finto):
        monkeypatch.setattr(client_ai, "ottieni_client", lambda: finto)
        return finto

    return usa


def errore_http(classe, stato, messaggio="errore"):
    richiesta = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return classe(messaggio, response=httpx2.Response(stato, request=richiesta), body=None)


def chiamate_registrate():
    with SessionLocale() as db:
        return db.query(ChiamataAI).all()


# --- Costi e conversioni ---

def test_costo_usd(monkeypatch):
    monkeypatch.setattr(impostazioni, "ai_prezzo_input_mtok", 4.0)
    monkeypatch.setattr(impostazioni, "ai_prezzo_output_mtok", 20.0)
    assert client_ai.costo_usd(1_000_000, 0) == pytest.approx(4.0)
    assert client_ai.costo_usd(0, 1_000_000) == pytest.approx(20.0)
    # cache: 1,25× in scrittura, 0,1× in lettura
    assert client_ai.costo_usd(0, 0, cache_scrittura=1_000_000) == pytest.approx(5.0)
    assert client_ai.costo_usd(0, 0, cache_lettura=1_000_000) == pytest.approx(0.4)


def test_scheda_riportata_nei_limiti():
    scheda = identifica.a_specie_in(scheda_ai(
        acqua_estate_giorni=0, acqua_inverno_giorni=500, concime_giorni=2, rinvaso_mesi=1000,
        controllo_giorni=1, temperatura_minima=45, nome_comune="  ", luce_note="   ",
    ))
    assert scheda.acqua_estate_giorni == 1
    assert scheda.acqua_inverno_giorni == 120
    assert scheda.concime_giorni == 7
    assert scheda.rinvaso_mesi == 120
    assert scheda.controllo_giorni == 3
    assert scheda.temperatura_minima == 30
    assert scheda.nome_comune == "Pianta senza nome"
    assert scheda.luce_note is None
    # stagioni senza doppioni e in ordine
    assert scheda.concime_stagioni == ["primavera", "estate"]


def test_valori_vuoti_restano_vuoti():
    scheda = identifica.a_specie_in(scheda_ai(rinvaso_mesi=None, concime_giorni=None, tossica_animali=None))
    assert scheda.rinvaso_mesi is None
    assert scheda.concime_giorni is None
    assert scheda.tossica_animali is None


# --- Endpoint ---

def test_stato_senza_ai(client_loggato):
    dati = client_loggato.get("/api/ai/stato").json()
    assert dati["configurata"] is False
    assert dati["mese"]["chiamate"] == 0


def test_identifica_senza_ai_non_rompe_nulla(client_loggato):
    r = client_loggato.post("/api/ai/identifica", files={"file": ("p.jpg", foto_jpeg(), "image/jpeg")})
    assert r.status_code == 503
    assert "non è configurata" in r.json()["detail"]
    # il resto dell'app funziona
    assert client_loggato.get("/api/oggi").status_code == 200


def test_richiede_login(client):
    assert client.get("/api/ai/stato").status_code == 401


def test_identifica_da_foto(client_loggato, ai_attiva):
    finto = ai_attiva(ClientFinto(risposta_ai()))
    r = client_loggato.post(
        "/api/ai/identifica",
        files={"file": ("p.jpg", foto_jpeg(), "image/jpeg")},
        data={"nota": "comprata al vivaio"},
    )
    assert r.status_code == 200, r.text
    dati = r.json()
    assert dati["riconosciuta"] is True
    assert dati["scheda"]["nome_comune"] == "Pothos"
    # il pothos è nel catalogo: l'app propone di usare quella scheda
    assert dati["corrispondenza"]["tipo"] == "catalogo"
    assert dati["corrispondenza"]["chiave"] == "pothos"

    parametri = finto.chiamate[0]
    assert parametri["model"] == "modello-di-prova"
    assert parametri["output_format"] is identifica.RispostaAI
    assert parametri["fallbacks"] == "default"
    immagine, testo = parametri["messages"][0]["content"]
    assert immagine["type"] == "image" and immagine["source"]["media_type"] == "image/jpeg"
    assert "comprata al vivaio" in testo["text"]

    [chiamata] = chiamate_registrate()
    assert chiamata.esito == "ok" and chiamata.funzione == "identifica"
    assert chiamata.costo_usd == pytest.approx((1000 * 4 + 500 * 20) / 1_000_000)


def test_corrispondenza_con_specie_salvata(client_loggato, ai_attiva):
    client_loggato.post("/api/specie", json={"nome_comune": "Potos", "nome_scientifico": "Epipremnum aureum 'N'Joy'"})
    ai_attiva(ClientFinto(risposta_ai()))
    dati = client_loggato.post("/api/ai/identifica", files={"file": ("p.jpg", foto_jpeg(), "image/jpeg")}).json()
    assert dati["corrispondenza"]["tipo"] == "salvata"


def test_foto_insufficiente(client_loggato, ai_attiva):
    ai_attiva(ClientFinto(risposta_ai(
        riconosciuta=False, confidenza="bassa", scheda=None,
        motivo_incertezza="Si vedono solo due foglie sfocate.",
        consigli_foto="Fotografa la pianta intera con luce naturale.",
        alternative=["Pothos (Epipremnum aureum)", "Philodendron scandens"],
    )))
    dati = client_loggato.post("/api/ai/identifica", files={"file": ("p.jpg", foto_jpeg(), "image/jpeg")}).json()
    assert dati["riconosciuta"] is False
    assert dati["scheda"] is None
    assert "sfocate" in dati["motivo_incertezza"]
    assert len(dati["alternative"]) == 2


def test_file_non_immagine(client_loggato, ai_attiva):
    finto = ai_attiva(ClientFinto(risposta_ai()))
    r = client_loggato.post("/api/ai/identifica", files={"file": ("x.jpg", b"non sono una foto", "image/jpeg")})
    assert r.status_code == 400
    assert finto.chiamate == []  # nessuna spesa inutile


def test_scheda_da_nome(client_loggato, ai_attiva):
    finto = ai_attiva(ClientFinto(risposta_ai(scheda=scheda_ai(nome_comune="Felce di Boston",
                                                               nome_scientifico="Nephrolepis exaltata"))))
    r = client_loggato.post("/api/ai/scheda", json={"nome": "felce di boston"})
    assert r.status_code == 200
    assert r.json()["scheda"]["nome_scientifico"] == "Nephrolepis exaltata"
    assert r.json()["corrispondenza"] is None
    assert "felce di boston" in finto.chiamate[0]["messages"][0]["content"][0]["text"]
    # la scheda proposta si salva come specie con origine "ai"
    scheda = r.json()["scheda"] | {"origine": "ai"}
    salvata = client_loggato.post("/api/specie", json=scheda)
    assert salvata.status_code == 201, salvata.text
    assert salvata.json()["origine"] == "ai"


def test_fallback_disattivabile(client_loggato, ai_attiva, monkeypatch):
    monkeypatch.setattr(impostazioni, "ai_fallback_rifiuto", False)
    finto = ai_attiva(ClientFinto(risposta_ai()))
    client_loggato.post("/api/ai/scheda", json={"nome": "pothos"})
    assert "fallbacks" not in finto.chiamate[0] and "betas" not in finto.chiamate[0]


def test_niente_fallback_con_haiku(client_loggato, ai_attiva, monkeypatch):
    monkeypatch.setattr(impostazioni, "anthropic_model", "claude-haiku-5-5")
    finto = ai_attiva(ClientFinto(risposta_ai()))
    client_loggato.post("/api/ai/scheda", json={"nome": "pothos"})
    assert finto.chiamate[0]["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in finto.chiamate[0] and "betas" not in finto.chiamate[0]


@pytest.mark.parametrize(
    "errore, codice, testo",
    [
        (anthropic.APITimeoutError(request=httpx2.Request("POST", "https://x")), "timeout", "troppo"),
        (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")), "connessione", "raggiungere"),
        (errore_http(anthropic.RateLimitError, 429), "limite", "Troppe richieste"),
        (errore_http(anthropic.EnforcedSpendLimitReachedError, 429), "credito", "Credito"),
        (errore_http(anthropic.BadRequestError, 400, "Your credit balance is too low"), "credito", "Credito"),
        (errore_http(anthropic.BadRequestError, 400, "bad"), "richiesta_non_valida", "non valida"),
        (errore_http(anthropic.OverloadedError, 529), "sovraccarico", "sovraccarico"),
        (errore_http(anthropic.InternalServerError, 500), "errore_server", "problema"),
        (errore_http(anthropic.AuthenticationError, 401), "chiave_non_valida", "chiave"),
        (errore_http(anthropic.NotFoundError, 404), "modello_non_trovato", "ANTHROPIC_MODEL"),
        (ValueError("strano"), "errore", "imprevisto"),
    ],
)
def test_errori_dell_api(client_loggato, ai_attiva, errore, codice, testo):
    ai_attiva(ClientFinto(errore=errore))
    r = client_loggato.post("/api/ai/scheda", json={"nome": "pothos"})
    assert r.status_code == 503
    assert testo in r.json()["detail"]
    [chiamata] = chiamate_registrate()
    assert chiamata.esito == codice
    assert chiamata.costo_usd == 0


@pytest.mark.parametrize("stop_reason, codice", [("refusal", "rifiuto"), ("max_tokens", "troncata")])
def test_risposte_incomplete(client_loggato, ai_attiva, stop_reason, codice):
    ai_attiva(ClientFinto(risposta_ai(), stop_reason=stop_reason))
    r = client_loggato.post("/api/ai/scheda", json={"nome": "pothos"})
    assert r.status_code == 503
    [chiamata] = chiamate_registrate()
    assert chiamata.esito == codice
    assert chiamata.costo_usd > 0  # i token consumati si pagano comunque


def test_riepilogo_del_mese(client_loggato, ai_attiva, monkeypatch):
    monkeypatch.setattr(impostazioni, "cambio_usd_eur", 0.5)
    ai_attiva(ClientFinto(risposta_ai()))
    client_loggato.post("/api/ai/scheda", json={"nome": "pothos"})
    client_loggato.post("/api/ai/scheda", json={"nome": "monstera"})
    ai_attiva(ClientFinto(errore=errore_http(anthropic.OverloadedError, 529)))
    client_loggato.post("/api/ai/scheda", json={"nome": "ficus"})

    mese = client_loggato.get("/api/ai/stato").json()["mese"]
    assert mese["chiamate"] == 3
    assert mese["errori"] == 1
    assert mese["token_input"] == 2000
    assert mese["costo_usd"] == pytest.approx(0.028)
    assert mese["costo_eur"] == pytest.approx(0.014)
    assert mese["per_funzione"] == {"scheda": 3}
    assert mese["ultimo_errore"]["esito"] == "sovraccarico"
