// Pagina "Le mie piante": elenco a schede con filtro per stanza.

import { api } from "../api.js";
import { PIANTA_SVG, fotoUrl } from "../utili.js";

export function paginaPiante() {
  return {
    PIANTA_SVG,
    fotoUrl,
    caricamento: true,
    piante: [],
    stanze: [],
    filtroStanza: "tutte", // "tutte" | "senza" | id della stanza
    mostraTutte: false, // anche le piante non più in casa

    async init() {
      await this.carica();
    },

    async carica() {
      this.caricamento = true;
      try {
        const [piante, stanze] = await Promise.all([
          api.get("/api/piante" + (this.mostraTutte ? "?tutte=true" : "")),
          api.get("/api/stanze"),
        ]);
        this.piante = piante;
        this.stanze = stanze;
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    get pianteFiltrate() {
      if (this.filtroStanza === "tutte") return this.piante;
      if (this.filtroStanza === "senza") return this.piante.filter((p) => !p.stanza);
      return this.piante.filter((p) => p.stanza && p.stanza.id === this.filtroStanza);
    },
  };
}
