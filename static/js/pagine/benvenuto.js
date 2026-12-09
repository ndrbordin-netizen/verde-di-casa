// Guida iniziale (#/benvenuto): 6 passi a schermo intero per configurare l'app.
// 1 benvenuto · 2 città (meteo) · 3 clima di casa · 4 stanze · 5 promemoria · 6 prima pianta.
// Ogni passo si può saltare; alla fine (o con "Salta") la guida non ricompare più da sola.

import { api } from "../api.js";
import { ILLUSTRAZIONI } from "../illustrazioni.js";
import * as notifiche from "../notifiche.js";
import { ESPOSIZIONI, ICONE_STAGIONI, STAGIONI } from "../utili.js";

const PASSI = ["benvenuto", "citta", "clima", "stanze", "promemoria", "pianta"];
const NOMI_STANZE = ["Soggiorno", "Cucina", "Camera", "Studio", "Bagno"];

// Campi del profilo casa da rimandare interi a ogni salvataggio (PUT /api/casa)
const CAMPI_CASA = ["citta", "latitudine", "longitudine",
  ...["inverno", "primavera", "estate", "autunno"].flatMap((s) => [`temperatura_${s}`, `umidita_${s}`])];

export function paginaBenvenuto() {
  return {
    ILLUSTRAZIONI, ESPOSIZIONI, STAGIONI, ICONE_STAGIONI, NOMI_STANZE,
    PASSI,
    passo: 0,
    caricamento: true,
    lavoro: false,
    casa: null,

    // Città
    ricerca: "",
    risultati: [],

    // Clima della stagione in corso
    temperatura: "",
    umidita: "",

    // Stanze
    stanze: [],
    nuovaStanza: { nome: "", esposizione: "" },

    // Promemoria
    push: null,
    supporto: notifiche.supporto(),
    permesso: notifiche.permesso(),
    notificheAttive: false,

    aiAttiva: false,

    async init() {
      try {
        const [casa, stanze] = await Promise.all([api.get("/api/casa"), api.get("/api/stanze")]);
        this.casa = casa;
        this.stanze = stanze;
        this.temperatura = casa[`temperatura_${casa.stagione_attuale}`];
        this.umidita = casa[`umidita_${casa.stagione_attuale}`];
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
      api.get("/api/push/stato").then(async (p) => {
        this.push = p;
        const iscrizione = await notifiche.iscrizioneAttuale();
        this.notificheAttive = !!iscrizione && p.dispositivi.some((d) => d.endpoint === iscrizione.endpoint);
      }).catch(() => {});
      api.get("/api/ai/stato").then((s) => { this.aiAttiva = s.configurata; }).catch(() => {});
    },

    get nomePasso() {
      return PASSI[this.passo];
    },

    indietro() {
      if (this.passo > 0) this.passo -= 1;
    },

    async avanti() {
      if (this.nomePasso === "clima" && !(await this.salvaClima())) return;
      if (this.nomePasso === "stanze" && this.nuovaStanza.nome.trim() && this.nuovaStanza.esposizione) {
        if (!(await this.aggiungiStanza())) return;
      }
      if (this.passo < PASSI.length - 1) {
        this.passo += 1;
        window.scrollTo(0, 0);
      }
    },

    async termina(destinazione = "#/oggi") {
      try {
        await api.put("/api/casa/guida", { completata: true });
      } catch {
        /* non blocca: al massimo la guida ricompare */
      }
      location.hash = destinazione;
    },

    // --- Città ---
    async salvaCasa(modifiche) {
      const dati = Object.fromEntries(CAMPI_CASA.map((c) => [c, this.casa[c]]));
      this.casa = await api.put("/api/casa", { ...dati, ...modifiche });
    },

    async cercaCitta() {
      if (this.ricerca.trim().length < 2) return;
      this.lavoro = true;
      try {
        this.risultati = await api.get("/api/casa/cerca-citta?q=" + encodeURIComponent(this.ricerca.trim()));
        if (!this.risultati.length) this.$store.avviso.mostra("Nessuna località trovata");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.lavoro = false;
      }
    },

    async scegliCitta(r) {
      try {
        await this.salvaCasa({ citta: r.nome, latitudine: r.latitudine, longitudine: r.longitudine });
        this.risultati = [];
        this.ricerca = "";
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    usaPosizione() {
      if (!navigator.geolocation) {
        this.$store.avviso.mostra("Il browser non permette di leggere la posizione", "errore");
        return;
      }
      this.lavoro = true;
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          try {
            await this.salvaCasa({
              citta: this.casa.citta || "Posizione attuale",
              latitudine: Math.round(pos.coords.latitude * 10000) / 10000,
              longitudine: Math.round(pos.coords.longitude * 10000) / 10000,
            });
          } catch (e) {
            this.$store.avviso.errore(e);
          } finally {
            this.lavoro = false;
          }
        },
        () => {
          this.lavoro = false;
          this.$store.avviso.mostra("Posizione non disponibile: cerca la città", "errore");
        },
        { timeout: 10000 }
      );
    },

    // --- Clima ---
    async salvaClima() {
      const t = Number(this.temperatura);
      const u = Number(this.umidita);
      if (this.temperatura === "" || this.umidita === "" || t < 0 || t > 40 || u < 5 || u > 100) {
        this.$store.avviso.mostra("Temperatura tra 0 e 40 °C, umidità tra 5 e 100 %", "errore");
        return false;
      }
      const s = this.casa.stagione_attuale;
      try {
        await this.salvaCasa({ [`temperatura_${s}`]: t, [`umidita_${s}`]: Math.round(u) });
        return true;
      } catch (e) {
        this.$store.avviso.errore(e);
        return false;
      }
    },

    // --- Stanze ---
    async aggiungiStanza() {
      const s = this.nuovaStanza;
      if (!s.nome.trim() || !s.esposizione) {
        this.$store.avviso.mostra("Scrivi il nome e scegli dove guarda la finestra", "errore");
        return false;
      }
      try {
        await api.post("/api/stanze", { nome: s.nome.trim(), esposizione: s.esposizione });
        this.stanze = await api.get("/api/stanze");
        this.nuovaStanza = { nome: "", esposizione: "" };
        return true;
      } catch (e) {
        this.$store.avviso.errore(e);
        return false;
      }
    },

    nomiSuggeriti() {
      const usati = new Set(this.stanze.map((s) => s.nome.toLowerCase()));
      return NOMI_STANZE.filter((n) => !usati.has(n.toLowerCase()));
    },

    // --- Promemoria ---
    async attivaNotifiche() {
      this.lavoro = true;
      try {
        await notifiche.attiva(this.push.chiave_pubblica);
        this.notificheAttive = true;
        this.$store.avviso.mostra("Promemoria attivi su questo telefono", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.permesso = notifiche.permesso();
        this.lavoro = false;
      }
    },
  };
}
