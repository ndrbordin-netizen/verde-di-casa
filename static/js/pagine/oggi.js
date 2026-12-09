// Pagina "Oggi": attività in ritardo, di oggi e dei prossimi giorni, con il tasto "Fatto".

import { api } from "../api.js";
import { ICONE_STAGIONI, STAGIONI, TIPI, dataBreve, dataLunga, fotoUrl, quando } from "../utili.js";

export function paginaOggi() {
  return {
    STAGIONI,
    ICONE_STAGIONI,
    TIPI, fotoUrl, dataLunga, dataBreve, quando,
    caricamento: true,
    dati: null,

    async init() {
      await this.carica();
    },

    async carica() {
      try {
        this.dati = await api.get("/api/oggi");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    get niente() {
      return this.dati && !this.dati.in_ritardo.length && !this.dati.oggi.length && !this.ricontrolliDovuti;
    },

    // Ricontrolli suggeriti dalle diagnosi AI, già scaduti o di oggi
    get ricontrolliDovuti() {
      return this.dati ? this.dati.ricontrolli.filter((r) => r.stato !== "prossima").length : 0;
    },

    ricontrolliFatti: {}, // diagnosi_id → true

    testoRicontrollo(r) {
      if (r.stato === "oggi") return "oggi";
      if (r.stato === "in_ritardo") return r.giorni_ritardo === 1 ? "da ieri" : `da ${r.giorni_ritardo} giorni`;
      return quando(r.data);
    },

    async ricontrollata(r) {
      try {
        await api.post(`/api/diagnosi/${r.diagnosi_id}/ricontrollata`);
        this.ricontrolliFatti[r.diagnosi_id] = true;
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    get daFare() {
      return this.dati ? this.dati.in_ritardo.length + this.dati.oggi.length : 0;
    },

    // Stato dei tasti, tenuto nel componente e non dentro le voci: le voci arrivano dentro
    // x-for e x-if annidati, e modificarle direttamente non sempre aggiorna la pagina.
    fatti: {},     // chiave → id dell'attività registrata (per poterla annullare)
    inCorso: {},   // chiave → true mentre la richiesta è in corso

    chiave(voce) {
      return voce.pianta.id + "-" + voce.tipo;
    },

    // L'elemento resta in elenco come "fatto", con la possibilità di annullare
    async fatto(voce) {
      const k = this.chiave(voce);
      this.inCorso[k] = true;
      try {
        const a = await api.post(`/api/piante/${voce.pianta.id}/attivita`, { tipo: voce.tipo });
        this.fatti[k] = a.id;
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.inCorso[k] = false;
      }
    },

    async annulla(voce) {
      const k = this.chiave(voce);
      try {
        await api.delete(`/api/attivita/${this.fatti[k]}`);
        delete this.fatti[k];
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    testoScadenza(voce) {
      if (voce.stato === "in_ritardo") {
        return voce.giorni_ritardo === 1 ? "da ieri" : `in ritardo di ${voce.giorni_ritardo} giorni`;
      }
      if (voce.stato === "oggi") return "oggi";
      return quando(voce.data) + " · " + dataBreve(voce.data);
    },
  };
}
