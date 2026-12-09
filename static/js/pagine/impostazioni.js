// Pagina Impostazioni: notifiche push su questo dispositivo, stato dell'AI con chiamate
// e costo stimato del mese, e uscita.

import { api } from "../api.js";
import { dataBreve } from "../utili.js";
import * as notifiche from "../notifiche.js";
import { ripristinaConsigliScatto } from "../scatto.js";

const NOMI_FUNZIONI = { identifica: "Riconoscimenti da foto", scheda: "Schede da nome", diagnosi: "Diagnosi" };

export function paginaImpostazioni() {
  return {
    NOMI_FUNZIONI,
    ai: null,
    caricamentoAi: true,
    push: null, // stato dal server
    supporto: notifiche.supporto(), // ok | ios_da_installare | non_supportate
    permesso: notifiche.permesso(),
    attiveQui: false,
    endpointQui: null,
    lavoroPush: false,

    async init() {
      this.$dispatch("imposta-titolo", "Impostazioni");
      this.caricaPush();
      try {
        this.ai = await api.get("/api/ai/stato");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamentoAi = false;
      }
    },

    euro(valore) {
      return valore.toLocaleString("it-IT", { style: "currency", currency: "EUR", minimumFractionDigits: 2, maximumFractionDigits: 3 });
    },

    dollari(valore) {
      return valore.toLocaleString("it-IT", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 3 });
    },

    numero(valore) {
      return valore.toLocaleString("it-IT");
    },

    nomeMese() {
      return new Date().toLocaleDateString("it-IT", { month: "long", year: "numeric" });
    },

    giorno(iso) {
      return dataBreve(iso.slice(0, 10));
    },

    async caricaPush() {
      try {
        this.push = await api.get("/api/push/stato");
        const iscrizione = await notifiche.iscrizioneAttuale();
        this.endpointQui = iscrizione ? iscrizione.endpoint : null;
        this.attiveQui = !!iscrizione && this.push.dispositivi.some((d) => d.endpoint === iscrizione.endpoint);
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async attivaNotifiche() {
      this.lavoroPush = true;
      try {
        await notifiche.attiva(this.push.chiave_pubblica);
        this.permesso = notifiche.permesso();
        await this.caricaPush();
        this.$store.avviso.mostra("Notifiche attive su questo dispositivo");
      } catch (e) {
        this.permesso = notifiche.permesso();
        this.$store.avviso.errore(e);
      } finally {
        this.lavoroPush = false;
      }
    },

    async disattivaNotifiche() {
      this.lavoroPush = true;
      try {
        await notifiche.disattiva();
        await this.caricaPush();
        this.$store.avviso.mostra("Notifiche disattivate su questo dispositivo");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.lavoroPush = false;
      }
    },

    async provaNotifica() {
      this.lavoroPush = true;
      try {
        await api.post("/api/push/prova", { endpoint: this.endpointQui });
        this.$store.avviso.mostra("Notifica di prova inviata: dovrebbe arrivare tra pochi secondi");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.lavoroPush = false;
      }
    },

    async rimuoviDispositivo(d) {
      if (!confirm(`Rimuovere "${d.dispositivo || "dispositivo"}"? Non riceverà più le notifiche.`)) return;
      try {
        await api.delete(`/api/push/iscrizione/${d.id}`);
        await this.caricaPush();
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    ESITI: { inviato: "inviato", niente: "niente da fare, nessuna notifica", errore: "non riuscito", in_corso: "in corso" },

    rivediGuida() {
      ripristinaConsigliScatto();
      location.hash = "#/benvenuto";
    },

    async esci() {
      try {
        await api.post("/api/auth/logout");
      } finally {
        location.hash = "";
        location.reload();
      }
    },
  };
}
