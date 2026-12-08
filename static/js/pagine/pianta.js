// Scheda di una pianta (#/pianta/ID): foto, dati, scheda della specie.
// I moduli successivi aggiungono cure, diario fotografico e diagnosi.

import { api } from "../api.js";
import { DISTANZE, ESPOSIZIONI, LUCE, STAGIONI, UMIDITA_SPECIE, dataLunga, fotoUrl, testoTossicita } from "../utili.js";

export function paginaPianta() {
  return {
    LUCE, UMIDITA_SPECIE, STAGIONI, ESPOSIZIONI, DISTANZE,
    fotoUrl, dataLunga, testoTossicita,
    caricamento: true,
    pianta: null,
    specie: null,
    caricamentoFoto: false,

    async init() {
      const id = Number(this.$store.percorso.parametri[0]);
      try {
        this.pianta = await api.get(`/api/piante/${id}`);
        this.specie = await api.get(`/api/specie/${this.pianta.specie.id}`);
        this.$dispatch("imposta-titolo", this.pianta.nome);
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    async cambiaFoto(evento) {
      const file = evento.target.files[0];
      if (!file) return;
      this.caricamentoFoto = true;
      const modulo = new FormData();
      modulo.append("file", file);
      try {
        this.pianta = await api.post(`/api/piante/${this.pianta.id}/foto`, modulo);
        this.$store.avviso.mostra("Foto aggiornata", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamentoFoto = false;
        evento.target.value = "";
      }
    },

    async cambiaStato() {
      const nuovo = !this.pianta.attiva;
      const domanda = nuovo
        ? "Rimettere la pianta tra quelle in casa?"
        : "Segnare la pianta come non più in casa? Resterà nello storico, senza promemoria.";
      if (!confirm(domanda)) return;
      try {
        const p = this.pianta;
        this.pianta = await api.put(`/api/piante/${p.id}`, {
          nome: p.nome, specie_id: p.specie.id, stanza_id: p.stanza ? p.stanza.id : null,
          data_acquisto: p.data_acquisto, vaso_cm: p.vaso_cm, terriccio: p.terriccio, note: p.note,
          attiva: nuovo,
        });
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async elimina() {
      if (!confirm(`Eliminare definitivamente "${this.pianta.nome}" con tutte le sue foto e lo storico?`)) return;
      try {
        await api.delete(`/api/piante/${this.pianta.id}`);
        this.$store.avviso.mostra("Pianta eliminata");
        location.hash = "#/piante";
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    testoStagioni(lista) {
      return (lista || []).map((s) => STAGIONI[s].toLowerCase()).join(", ");
    },
  };
}
