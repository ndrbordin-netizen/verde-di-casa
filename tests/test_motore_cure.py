"""Test del motore delle cure adattive (app/cure/motore.py).

Il motore è puro: questi test non usano database né rete.
Le date usate: 15 gennaio = inverno, 15 luglio = estate, 15 aprile = primavera, 15 ottobre = autunno.
"""

from datetime import date, timedelta

import pytest

from app.cure import motore as m
from app.cure.motore import (
    Contesto, DatiSpecie, DatiStanza, GiornoPrevisto, TipoAttivita,
    calcola_piano, consigli, data_rinvaso, intervallo_annaffiatura,
    intervallo_concimazione, intervallo_controllo,
)

INVERNO = date(2027, 1, 15)
ESTATE = date(2026, 7, 15)
PRIMAVERA = date(2026, 4, 15)
AUTUNNO = date(2026, 10, 15)

# Specie "media": 7 giorni in estate, 14 in inverno
SPECIE = DatiSpecie(acqua_estate_giorni=7, acqua_inverno_giorni=14)
# Stanza "neutra": nessuna regola si attiva (est, media distanza, umidità normale, senza termosifone)
NEUTRA = DatiStanza(esposizione="E", distanza_finestra="medio", termosifone_vicino=False, umidita="normale")


def previsioni(giorno, massime, minime=None):
    minime = minime or [None] * len(massime)
    return [GiornoPrevisto(giorno + timedelta(days=i), t_max=t, t_min=mn)
            for i, (t, mn) in enumerate(zip(massime, minime))]


def motivi(intervallo):
    return " | ".join(c.motivo for c in intervallo.correzioni)


# ---------------------------------------------------------------------------
# Annaffiatura: valore di base per stagione
# ---------------------------------------------------------------------------

class TestBaseStagionale:
    def test_estate_usa_valore_estivo(self):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(ESTATE))
        assert i.giorni_base == 7 and i.giorni == 7 and i.correzioni == []

    def test_inverno_usa_valore_invernale(self):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(INVERNO))
        assert i.giorni_base == 14 and i.giorni == 14

    @pytest.mark.parametrize("giorno", [PRIMAVERA, AUTUNNO])
    def test_mezze_stagioni_usano_la_media(self, giorno):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(giorno))
        assert i.giorni_base == round((7 + 14) / 2)
        assert "media" in i.nota_base

    def test_specie_con_ciclo_invertito(self):
        """Il ciclamino va a riposo d'estate: annaffiature più rade in estate che in inverno."""
        ciclamino = DatiSpecie(acqua_estate_giorni=14, acqua_inverno_giorni=5)
        assert intervallo_annaffiatura(ciclamino, NEUTRA, Contesto(ESTATE)).giorni == 14
        assert intervallo_annaffiatura(ciclamino, NEUTRA, Contesto(INVERNO)).giorni == 5


# ---------------------------------------------------------------------------
# Annaffiatura: le singole regole
# ---------------------------------------------------------------------------

class TestRegoleAnnaffiatura:
    @pytest.mark.parametrize("temperatura, atteso", [
        (17.5, [1.15]),   # casa fresca
        (18.0, []),       # da 18 a 23 °C nessuna correzione
        (22.5, []),
        (23.0, [0.95]),   # tiepida
        (26.0, [0.85]),   # calda
        (29.0, [0.85]),
    ])
    def test_temperatura_della_casa(self, temperatura, atteso):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(ESTATE, temperatura_casa=temperatura))
        assert [c.fattore for c in i.correzioni] == atteso

    @pytest.mark.parametrize("umidita, atteso", [(30, [0.85]), (39, [0.85]), (40, []), (60, []), (61, [1.15])])
    def test_umidita_della_casa(self, umidita, atteso):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(ESTATE, umidita_casa=umidita))
        assert [c.fattore for c in i.correzioni] == atteso

    def test_clima_non_indicato_nessuna_correzione(self):
        assert intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(INVERNO)).correzioni == []

    def test_casa_calda_e_secca(self):
        i = intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(ESTATE, temperatura_casa=27, umidita_casa=35))
        assert [c.fattore for c in i.correzioni] == [m.FATTORE_CASA_CALDA, m.FATTORE_ARIA_SECCA]
        assert "27 °C" in motivi(i) and "35 %" in motivi(i)
        assert i.giorni == round(7 * 0.85 * 0.85)  # 5

    def test_termosifone_vicino_conta_solo_in_inverno(self):
        stanza = DatiStanza(esposizione="E", termosifone_vicino=True)
        for giorno in (ESTATE, PRIMAVERA, AUTUNNO):
            assert intervallo_annaffiatura(SPECIE, stanza, Contesto(giorno)).correzioni == []
        inverno = intervallo_annaffiatura(SPECIE, stanza, Contesto(INVERNO))
        assert [c.fattore for c in inverno.correzioni] == [m.FATTORE_TERMOSIFONE]
        assert inverno.giorni == round(14 * 0.80)  # 11

    @pytest.mark.parametrize("esposizione, atteso", [("S", 0.90), ("O", 0.95), ("E", 1.00), ("N", 1.10)])
    def test_esposizione(self, esposizione, atteso):
        stanza = DatiStanza(esposizione=esposizione)
        i = intervallo_annaffiatura(SPECIE, stanza, Contesto(INVERNO))
        fattori = [c.fattore for c in i.correzioni]
        assert fattori == ([] if atteso == 1.0 else [atteso])

    @pytest.mark.parametrize("distanza, atteso", [("vicino", 0.95), ("medio", 1.00), ("lontano", 1.10)])
    def test_distanza_dalla_finestra(self, distanza, atteso):
        stanza = DatiStanza(esposizione="E", distanza_finestra=distanza)
        fattori = [c.fattore for c in intervallo_annaffiatura(SPECIE, stanza, Contesto(INVERNO)).correzioni]
        assert fattori == ([] if atteso == 1.0 else [atteso])

    @pytest.mark.parametrize("umidita, atteso", [("secca", 0.90), ("normale", 1.00), ("umida", 1.10)])
    def test_umidita_della_stanza(self, umidita, atteso):
        stanza = DatiStanza(esposizione="E", umidita=umidita)
        fattori = [c.fattore for c in intervallo_annaffiatura(SPECIE, stanza, Contesto(INVERNO)).correzioni]
        assert fattori == ([] if atteso == 1.0 else [atteso])

    @pytest.mark.parametrize("vaso, atteso", [(10, 0.90), (12, None), (20, None), (30, 1.10), (None, None)])
    def test_dimensione_del_vaso(self, vaso, atteso):
        fattori = [c.fattore for c in intervallo_annaffiatura(SPECIE, NEUTRA, Contesto(INVERNO), vaso).correzioni]
        assert fattori == ([] if atteso is None else [atteso])

    def test_senza_stanza_nessuna_correzione_di_posizione(self):
        i = intervallo_annaffiatura(SPECIE, None, Contesto(INVERNO))
        assert i.giorni == 14 and i.correzioni == []


# ---------------------------------------------------------------------------
# Annaffiatura: meteo
# ---------------------------------------------------------------------------

class TestMeteo:
    @pytest.mark.parametrize("massime, atteso", [
        ([33, 34, 32], m.FATTORE_CALDO_FORTE),
        ([29, 28, 30], m.FATTORE_CALDO),
        ([24, 25, 26], None),
        ([12, 14, 13], m.FATTORE_FRESCO),
    ])
    def test_temperature_previste(self, massime, atteso):
        c = Contesto(ESTATE, previsioni=previsioni(ESTATE, massime))
        fattori = [x.fattore for x in intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni]
        assert fattori == ([] if atteso is None else [atteso])

    def test_usa_solo_i_prossimi_tre_giorni(self):
        # Oggi e i 2 giorni dopo miti, poi caldo forte: non deve contare
        c = Contesto(ESTATE, previsioni=previsioni(ESTATE, [25, 25, 25, 35, 35, 35, 35]))
        assert intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni == []

    def test_ignora_giorni_passati(self):
        # Previsioni scaricate due giorni fa: i primi due giorni (caldissimi) sono nel passato
        ieri_l_altro = ESTATE - timedelta(days=2)
        c = Contesto(ESTATE, previsioni=previsioni(ieri_l_altro, [40, 40, 25, 25, 25]))
        assert intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni == []

    def test_meteo_ignorato_in_inverno(self):
        c = Contesto(INVERNO, previsioni=previsioni(INVERNO, [5, 4, 6]))
        assert intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni == []  # niente "giornate fresche"

    def test_meteo_conta_in_autunno(self):
        c = Contesto(AUTUNNO, previsioni=previsioni(AUTUNNO, [12, 13, 14]))
        assert [x.fattore for x in intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni] == [m.FATTORE_FRESCO]

    def test_meteo_non_disponibile(self):
        for prev in (None, []):
            c = Contesto(ESTATE, previsioni=prev)
            assert intervallo_annaffiatura(SPECIE, NEUTRA, c).giorni == 7

    def test_valori_mancanti_nelle_previsioni(self):
        c = Contesto(ESTATE, previsioni=previsioni(ESTATE, [None, 33, None]))
        fattori = [x.fattore for x in intervallo_annaffiatura(SPECIE, NEUTRA, c).correzioni]
        assert fattori == [m.FATTORE_CALDO_FORTE]  # media calcolata solo sul valore presente


# ---------------------------------------------------------------------------
# Annaffiatura: combinazione, limiti, arrotondamento
# ---------------------------------------------------------------------------

class TestCombinazione:
    def test_caso_reale_soggiorno_in_inverno(self):
        """Pothos in soggiorno a sud, vicino alla finestra e al termosifone, stanza secca,
        casa a 21 °C con aria secca (35 %), inverno."""
        pothos = DatiSpecie(acqua_estate_giorni=7, acqua_inverno_giorni=12)
        soggiorno = DatiStanza(esposizione="S", distanza_finestra="vicino", termosifone_vicino=True, umidita="secca")
        i = intervallo_annaffiatura(pothos, soggiorno, Contesto(INVERNO, temperatura_casa=21, umidita_casa=35))
        # aria secca 0.85 * termosifone 0.80 * sud 0.90 * vicino 0.95 * stanza secca 0.90 = 0.523 → 12 * 0.523 = 6
        assert i.limitato is False
        assert i.giorni == 6
        assert len(i.correzioni) == 5

    def test_limite_massimo(self):
        """Tutte le regole che allungano: il fattore non supera FATTORE_MASSIMO."""
        stanza = DatiStanza(esposizione="N", distanza_finestra="lontano", umidita="umida")
        c = Contesto(ESTATE, previsioni=previsioni(ESTATE, [12, 12, 12]))
        i = intervallo_annaffiatura(SPECIE, stanza, c, vaso_cm=40)
        # 1.10 * 1.10 * 1.10 * 1.10 * 1.10 = 1.61 → sotto il limite 2.0
        assert i.limitato is False and i.giorni == round(7 * 1.10 ** 5)
        # Con un limite più basso viene contenuto
        try:
            m.FATTORE_MASSIMO = 1.5
            i = intervallo_annaffiatura(SPECIE, stanza, c, vaso_cm=40)
            assert i.limitato is True and i.giorni == round(7 * 1.5)
        finally:
            m.FATTORE_MASSIMO = 2.0

    def test_mai_meno_di_un_giorno(self):
        specie = DatiSpecie(acqua_estate_giorni=1, acqua_inverno_giorni=1)
        stanza = DatiStanza(esposizione="S", distanza_finestra="vicino", umidita="secca")
        i = intervallo_annaffiatura(specie, stanza, Contesto(ESTATE, previsioni=previsioni(ESTATE, [35, 35, 35])))
        assert i.giorni == 1

    def test_ogni_correzione_ha_un_motivo(self):
        stanza = DatiStanza(esposizione="S", distanza_finestra="vicino", termosifone_vicino=True, umidita="secca")
        i = intervallo_annaffiatura(SPECIE, stanza, Contesto(INVERNO, umidita_casa=30), vaso_cm=8)
        assert all(c.motivo for c in i.correzioni)
        assert "aria secca in casa" in motivi(i) and "termosifone" in motivi(i) and "vaso piccolo" in motivi(i)

    def test_percentuale_leggibile(self):
        assert m.Correzione(0.85, "x").percentuale == -15
        assert m.Correzione(1.10, "x").percentuale == 10


# ---------------------------------------------------------------------------
# Concimazione
# ---------------------------------------------------------------------------

class TestConcimazione:
    def test_in_stagione(self):
        i = intervallo_concimazione(DatiSpecie(concime_giorni=21), NEUTRA, Contesto(ESTATE))
        assert i.sospeso is False and i.giorni == 21

    def test_sospeso_fuori_stagione_con_data_di_ripresa(self):
        i = intervallo_concimazione(DatiSpecie(concime_giorni=21), NEUTRA, Contesto(INVERNO))
        assert i.sospeso is True
        assert "inverno" in i.motivo_sospensione and "primavera" in i.motivo_sospensione

    def test_specie_che_si_concima_in_inverno(self):
        ciclamino = DatiSpecie(concime_giorni=15, concime_stagioni=["autunno", "inverno"])
        assert intervallo_concimazione(ciclamino, NEUTRA, Contesto(INVERNO)).sospeso is False
        assert intervallo_concimazione(ciclamino, NEUTRA, Contesto(ESTATE)).sospeso is True

    def test_nessun_concime(self):
        assert intervallo_concimazione(DatiSpecie(concime_giorni=None), NEUTRA, Contesto(ESTATE)) is None

    @pytest.mark.parametrize("stanza", [DatiStanza(esposizione="N"), DatiStanza(esposizione="S", distanza_finestra="lontano")])
    def test_poca_luce_allunga(self, stanza):
        i = intervallo_concimazione(DatiSpecie(concime_giorni=20), stanza, Contesto(ESTATE))
        assert i.giorni == 25

    def test_livello_di_luce_calcolato_prevale(self):
        # Stanza a nord ma luce misurata media: niente correzione; a sud ma luce bassa: sì
        nord_luminosa = DatiStanza(esposizione="N", luce="media")
        sud_buia = DatiStanza(esposizione="S", luce="bassa")
        assert intervallo_concimazione(DatiSpecie(concime_giorni=20), nord_luminosa, Contesto(ESTATE)).giorni == 20
        assert intervallo_concimazione(DatiSpecie(concime_giorni=20), sud_buia, Contesto(ESTATE)).giorni == 25

    def test_prossimo_inizio_stagione(self):
        assert m.prossimo_inizio_stagione(date(2026, 12, 8), ["primavera", "estate"]) == date(2027, 3, 1)
        assert m.prossimo_inizio_stagione(date(2026, 7, 1), ["primavera"]) == date(2027, 3, 1)
        assert m.prossimo_inizio_stagione(date(2026, 7, 1), ["autunno", "inverno"]) == date(2026, 9, 1)


# ---------------------------------------------------------------------------
# Controllo
# ---------------------------------------------------------------------------

class TestControllo:
    def test_valore_della_specie(self):
        assert intervallo_controllo(DatiSpecie(controllo_giorni=14), NEUTRA, Contesto(ESTATE)).giorni == 14

    def test_piu_frequente_con_termosifone_acceso(self):
        stanza = DatiStanza(esposizione="E", termosifone_vicino=True)
        assert intervallo_controllo(DatiSpecie(controllo_giorni=14), stanza, Contesto(INVERNO)).giorni == round(14 * 0.75)
        assert intervallo_controllo(DatiSpecie(controllo_giorni=14), stanza, Contesto(ESTATE)).giorni == 14

    def test_piu_frequente_con_aria_secca(self):
        specie = DatiSpecie(controllo_giorni=14)
        assert intervallo_controllo(specie, NEUTRA, Contesto(ESTATE, umidita_casa=35)).giorni == round(14 * 0.75)
        assert intervallo_controllo(specie, NEUTRA, Contesto(ESTATE, umidita_casa=50)).giorni == 14


# ---------------------------------------------------------------------------
# Rinvaso
# ---------------------------------------------------------------------------

class TestRinvaso:
    def test_scadenza_in_primavera_resta(self):
        assert data_rinvaso(DatiSpecie(rinvaso_mesi=24), date(2026, 4, 10)) == date(2028, 4, 10)

    def test_scadenza_in_estate_va_alla_primavera_successiva(self):
        assert data_rinvaso(DatiSpecie(rinvaso_mesi=12), date(2026, 7, 20)) == date(2028, 3, 1)

    def test_scadenza_a_gennaio_va_a_marzo_stesso_anno(self):
        assert data_rinvaso(DatiSpecie(rinvaso_mesi=12), date(2026, 1, 20)) == date(2027, 3, 1)

    def test_scadenza_passata_fuori_primavera_va_alla_prossima(self):
        # Acquistata nel 2023, rinvaso ogni 24 mesi → marzo 2025, ormai passato.
        # A dicembre 2026 non si segnala "in ritardo": si propone marzo 2027.
        specie = DatiSpecie(rinvaso_mesi=24)
        assert data_rinvaso(specie, date(2023, 3, 10), oggi=date(2026, 12, 8)) == date(2027, 3, 1)
        # In primavera invece resta in ritardo, così compare tra le cose da fare
        assert data_rinvaso(specie, date(2023, 3, 10), oggi=date(2026, 4, 2)) == date(2025, 3, 10)

    def test_specie_senza_rinvaso(self):
        assert data_rinvaso(DatiSpecie(rinvaso_mesi=None), date(2026, 4, 1)) is None

    def test_fine_mese(self):
        assert m.aggiungi_mesi(date(2026, 1, 31), 1) == date(2026, 2, 28)
        assert m.aggiungi_mesi(date(2026, 3, 31), 1) == date(2026, 4, 30)
        assert m.aggiungi_mesi(date(2026, 11, 15), 3) == date(2027, 2, 15)


# ---------------------------------------------------------------------------
# Consigli
# ---------------------------------------------------------------------------

class TestConsigli:
    def test_senza_stanza(self):
        assert "stanza" in consigli(SPECIE, None, Contesto(ESTATE))[0]

    def test_la_luce_non_e_tra_i_consigli(self):
        # La luce ha una sezione sua nella scheda (app/cure/luce.py)
        assert consigli(DatiSpecie(luce="diretta"), DatiStanza(esposizione="N"), Contesto(ESTATE)) == []

    def test_umidita_alta_e_termosifone(self):
        stanza = DatiStanza(esposizione="E", termosifone_vicino=True)
        testo = " ".join(consigli(DatiSpecie(umidita="alta"), stanza, Contesto(INVERNO)))
        assert "aria umida" in testo and "termosifone" in testo

    def test_umidita_alta_in_casa_poco_umida(self):
        specie = DatiSpecie(umidita="alta")
        assert any("aria umida" in c for c in consigli(specie, NEUTRA, Contesto(ESTATE, umidita_casa=45)))
        assert not any("aria umida" in c for c in consigli(specie, NEUTRA, Contesto(ESTATE, umidita_casa=55)))

    def test_casa_troppo_fredda_per_la_specie(self):
        specie = DatiSpecie(temperatura_minima=16)
        testo = " ".join(consigli(specie, NEUTRA, Contesto(INVERNO, temperatura_casa=14)))
        assert "14 °C" in testo and "16 °C" in testo
        assert consigli(specie, NEUTRA, Contesto(INVERNO, temperatura_casa=20)) == []

    def test_notti_fredde_vicino_al_vetro(self):
        stanza = DatiStanza(esposizione="N", distanza_finestra="vicino")
        c = Contesto(INVERNO, previsioni=previsioni(INVERNO, [3, 4, 5], [-3, 0, 1]))
        assert any("-3°C" in x for x in consigli(DatiSpecie(temperatura_minima=12), stanza, c))

    def test_nessun_consiglio_in_condizioni_ideali(self):
        assert consigli(SPECIE, NEUTRA, Contesto(ESTATE)) == []


def test_calcola_piano_completo():
    piano = calcola_piano(DatiSpecie(concime_giorni=21), NEUTRA, Contesto(ESTATE))
    assert set(piano.intervalli) == {TipoAttivita.ANNAFFIATURA, TipoAttivita.CONTROLLO, TipoAttivita.CONCIMAZIONE}
    piano = calcola_piano(DatiSpecie(concime_giorni=None), NEUTRA, Contesto(ESTATE))
    assert TipoAttivita.CONCIMAZIONE not in piano.intervalli
