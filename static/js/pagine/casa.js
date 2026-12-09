// Pagina "La mia casa": posizione per il meteo, clima di casa per stagione, stanze, previsioni.

import { api } from "../api.js";
import { DISTANZE, ESPOSIZIONI, ICONE_STAGIONI, STAGIONI, UMIDITA, dataBreve } from "../utili.js";

// Ordine delle stagioni nelle schede del clima
const ORDINE_STAGIONI = ["inverno", "primavera", "estate", "autunno"];
const CAMPI_CLIMA = ORDINE_STAGIONI.flatMap((s) => [`temperatura_${s}`, `umidita_${s}`]);

const STANZA_VUOTA = () => ({
  id: null,
  nome: "",
  esposizione: "S",
  distanza_finestra: "medio",
  termosifone_vicino: false,
  umidita: "normale",
  note: "",
});

export function paginaCasa() {
  return {
    ESPOSIZIONI,
    DISTANZE,
    UMIDITA,
    dataBreve,
    STAGIONI,
    ICONE_STAGIONI,
    ORDINE_STAGIONI,

    caricamento: true,
    casa: null,
    stanze: [],
    meteo: null,

    // Ricerca della città
    ricerca: "",
    risultati: [],
    ricercaInCorso: false,
    mostraCoordinate: false,

    // Copia modificabile del clima per stagione
    clima: {},

    // Modulo stanza (null = chiuso)
    stanzaInModifica: null,

    async init() {
      try {
        const [casa, stanze] = await Promise.all([api.get("/api/casa"), api.get("/api/stanze")]);
        this.casa = casa;
        this.stanze = stanze;
        this.copiaClima();
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
      this.caricaMeteo();
    },

    async caricaMeteo() {
      try {
        this.meteo = await api.get("/api/meteo");
      } catch {
        this.meteo = { disponibile: false, motivo: "Meteo non raggiungibile" };
      }
    },

    // --- Posizione ---
    async cercaCitta() {
      if (this.ricerca.trim().length < 2) return;
      this.ricercaInCorso = true;
      try {
        this.risultati = await api.get("/api/casa/cerca-citta?q=" + encodeURIComponent(this.ricerca.trim()));
        if (!this.risultati.length) this.$store.avviso.mostra("Nessuna località trovata");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.ricercaInCorso = false;
      }
    },

    async scegliCitta(r) {
      this.casa.citta = r.nome;
      this.casa.latitudine = r.latitudine;
      this.casa.longitudine = r.longitudine;
      this.risultati = [];
      this.ricerca = "";
      await this.salvaCasa("Posizione salvata");
      this.caricaMeteo();
    },

    usaPosizioneAttuale() {
      if (!navigator.geolocation) {
        this.$store.avviso.mostra("Il browser non permette di leggere la posizione", "errore");
        return;
      }
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          this.casa.latitudine = Math.round(pos.coords.latitude * 10000) / 10000;
          this.casa.longitudine = Math.round(pos.coords.longitude * 10000) / 10000;
          if (!this.casa.citta) this.casa.citta = "Posizione attuale";
          await this.salvaCasa("Posizione salvata");
          this.caricaMeteo();
        },
        () => this.$store.avviso.mostra("Posizione non disponibile: controlla i permessi", "errore"),
        { timeout: 10000 }
      );
    },

    async salvaCoordinate() {
      await this.salvaCasa("Coordinate salvate");
      this.caricaMeteo();
    },

    // --- Clima per stagione ---
    copiaClima() {
      this.clima = Object.fromEntries(CAMPI_CLIMA.map((c) => [c, this.casa[c]]));
    },

    climaValido() {
      return ORDINE_STAGIONI.every((s) => {
        const t = Number(this.clima[`temperatura_${s}`]);
        const u = Number(this.clima[`umidita_${s}`]);
        return this.clima[`temperatura_${s}`] !== "" && this.clima[`umidita_${s}`] !== ""
          && t >= 0 && t <= 40 && u >= 5 && u <= 100;
      });
    },

    async salvaClima() {
      if (!this.climaValido()) {
        this.$store.avviso.mostra("Controlla i valori: temperatura tra 0 e 40 °C, umidità tra 5 e 100 %", "errore");
        return;
      }
      for (const c of CAMPI_CLIMA) {
        this.casa[c] = c.startsWith("umidita_") ? Math.round(Number(this.clima[c])) : Number(this.clima[c]);
      }
      await this.salvaCasa("Clima di casa salvato");
      this.copiaClima();
    },

    async salvaCasa(messaggio) {
      try {
        const dati = {
          citta: this.casa.citta || null,
          latitudine: this.casa.latitudine === "" ? null : this.casa.latitudine,
          longitudine: this.casa.longitudine === "" ? null : this.casa.longitudine,
          ...Object.fromEntries(CAMPI_CLIMA.map((c) => [c, this.casa[c]])),
        };
        this.casa = await api.put("/api/casa", dati);
        this.$store.avviso.mostra(messaggio, "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    // --- Stanze ---
    nuovaStanza() {
      this.stanzaInModifica = STANZA_VUOTA();
    },

    modificaStanza(s) {
      this.stanzaInModifica = { ...s, note: s.note || "" };
    },

    async salvaStanza() {
      const s = this.stanzaInModifica;
      const dati = {
        nome: s.nome,
        esposizione: s.esposizione,
        distanza_finestra: s.distanza_finestra,
        termosifone_vicino: s.termosifone_vicino,
        umidita: s.umidita,
        note: s.note || null,
      };
      try {
        if (s.id) await api.put(`/api/stanze/${s.id}`, dati);
        else await api.post("/api/stanze", dati);
        this.stanze = await api.get("/api/stanze");
        this.stanzaInModifica = null;
        this.$store.avviso.mostra("Stanza salvata", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async eliminaStanza(s) {
      if (!confirm(`Eliminare la stanza "${s.nome}"?`)) return;
      try {
        await api.delete(`/api/stanze/${s.id}`);
        this.stanze = this.stanze.filter((x) => x.id !== s.id);
        this.stanzaInModifica = null;
        this.$store.avviso.mostra("Stanza eliminata");
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    descriviStanza(s) {
      const parti = [`Esposta a ${ESPOSIZIONI[s.esposizione]}`, DISTANZE[s.distanza_finestra].toLowerCase()];
      if (s.termosifone_vicino) parti.push("termosifone vicino");
      if (s.umidita !== "normale") parti.push(UMIDITA[s.umidita].toLowerCase());
      return parti.join(" · ");
    },
  };
}
