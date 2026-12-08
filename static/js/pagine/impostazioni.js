// Pagina Impostazioni: stato dell'AI con chiamate e costo stimato del mese, e uscita.
// (Le notifiche push arriveranno nel modulo 8.)

import { api } from "../api.js";
import { dataBreve } from "../utili.js";

const NOMI_FUNZIONI = { identifica: "Riconoscimenti da foto", scheda: "Schede da nome", diagnosi: "Diagnosi" };

export function paginaImpostazioni() {
  return {
    NOMI_FUNZIONI,
    ai: null,
    caricamentoAi: true,

    async init() {
      this.$dispatch("imposta-titolo", "Impostazioni");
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
