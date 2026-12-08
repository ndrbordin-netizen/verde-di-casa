// Modifica completa della scheda di una specie (#/specie/ID).
// Attenzione: la scheda è condivisa da tutte le piante della stessa specie.

import { api } from "../api.js";
import { LUCE, STAGIONI, UMIDITA_SPECIE } from "../utili.js";

export function paginaSpecie() {
  return {
    LUCE, UMIDITA_SPECIE, STAGIONI,
    caricamento: true,
    salvataggio: false,
    s: null,
    tossica: "", // "si" | "no" | "" (non so)
    senzaRinvaso: false,
    senzaConcime: false,

    async init() {
      const id = Number(this.$store.percorso.parametri[0]);
      try {
        this.s = await api.get(`/api/specie/${id}`);
        this.tossica = this.s.tossica_animali === true ? "si" : this.s.tossica_animali === false ? "no" : "";
        this.senzaRinvaso = this.s.rinvaso_mesi === null;
        this.senzaConcime = this.s.concime_giorni === null;
        this.$dispatch("imposta-titolo", "Scheda: " + this.s.nome_comune);
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    aggiungiEvento() {
      this.s.eventi_speciali.push({ titolo: "", descrizione: "" });
    },

    rimuoviEvento(i) {
      this.s.eventi_speciali.splice(i, 1);
    },

    numeroONull(v) {
      return v === "" || v === null || v === undefined ? null : Number(v);
    },

    async salva() {
      this.salvataggio = true;
      const s = this.s;
      const dati = {
        nome_comune: s.nome_comune,
        nome_scientifico: s.nome_scientifico || null,
        luce: s.luce, luce_note: s.luce_note || null,
        acqua_estate_giorni: Number(s.acqua_estate_giorni),
        acqua_inverno_giorni: Number(s.acqua_inverno_giorni),
        acqua_note: s.acqua_note || null,
        umidita: s.umidita, umidita_note: s.umidita_note || null,
        temperatura_minima: this.numeroONull(s.temperatura_minima),
        concime_giorni: this.senzaConcime ? null : this.numeroONull(s.concime_giorni),
        concime_stagioni: s.concime_stagioni,
        concime_note: s.concime_note || null,
        rinvaso_mesi: this.senzaRinvaso ? null : this.numeroONull(s.rinvaso_mesi),
        rinvaso_note: s.rinvaso_note || null,
        controllo_giorni: Number(s.controllo_giorni),
        tossica_animali: this.tossica === "" ? null : this.tossica === "si",
        tossicita_note: s.tossicita_note || null,
        ciclo_vita: s.ciclo_vita || null,
        eventi_speciali: s.eventi_speciali.filter((e) => e.titolo.trim()),
      };
      try {
        await api.put(`/api/specie/${s.id}`, dati);
        this.$store.avviso.mostra("Scheda salvata", "successo");
        history.back();
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.salvataggio = false;
      }
    },
  };
}
