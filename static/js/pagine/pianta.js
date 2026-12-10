// Scheda di una pianta (#/pianta/ID): foto, dati, scheda della specie.
// Cure adattive, storico, anteprima del diario fotografico e diagnosi AI.

import { api } from "../api.js";
import { STATI_SALUTE } from "./diagnosi.js";

// Livelli di luce dal più scuro al più luminoso (come in app/cure/luce.py)
const LIVELLI_LUCE = ["bassa", "media", "intensa", "diretta"];
import {
  DISTANZE, ESPOSIZIONI, LUCE, PIANTA_SVG, SCHERMATURE, STAGIONI, TIPI, UMIDITA_SPECIE,
  dataBreve, dataLunga, fotoUrl, oggiIso, quando, testoTossicita,
} from "../utili.js";

export function paginaPianta() {
  return {
    STATI_SALUTE, LUCE, UMIDITA_SPECIE, STAGIONI, ESPOSIZIONI, DISTANZE, SCHERMATURE, TIPI, LIVELLI_LUCE,
    PIANTA_SVG, fotoUrl, dataLunga, dataBreve, quando, testoTossicita, oggiIso,
    caricamento: true,
    pianta: null,
    specie: null,
    caricamentoFoto: false,
    cure: null,
    storico: [],
    diario: [],          // foto del diario, dalla più recente
    diagnosi: [],        // diagnosi AI, dalla più recente
    aperto: null,        // tipo di attività di cui mostrare il "perché"
    altroGiorno: null,   // tipo di attività per cui scegliere una data diversa da oggi
    dataScelta: "",
    apertoMetodo: false,      // come annaffiare
    misuraInCorso: false,
    istruzioniLuce: false,
    avvisiLuce: [],           // avvisi dell'ultima misura (ora, foto troppo scura...)

    async init() {
      const id = Number(this.$store.percorso.parametri[0]);
      try {
        this.pianta = await api.get(`/api/piante/${id}`);
        this.specie = await api.get(`/api/specie/${this.pianta.specie.id}`);
        this.$dispatch("imposta-titolo", this.pianta.nome);
        await Promise.all([this.caricaCure(), this.caricaDiario(), this.caricaDiagnosi()]);
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    async caricaDiagnosi() {
      this.diagnosi = await api.get(`/api/piante/${this.pianta.id}/diagnosi`);
    },

    async caricaDiario() {
      this.diario = await api.get(`/api/piante/${this.pianta.id}/diario`);
    },

    async caricaCure() {
      const [cure, storico] = await Promise.all([
        api.get(`/api/piante/${this.pianta.id}/cure`),
        api.get(`/api/piante/${this.pianta.id}/attivita?limite=30`),
      ]);
      this.cure = cure;
      this.storico = storico;
    },

    // Registra un'attività fatta oggi (o nel giorno scelto con "altro giorno")
    async fatto(tipo, data = null) {
      try {
        await api.post(`/api/piante/${this.pianta.id}/attivita`, data ? { tipo, data } : { tipo });
        this.altroGiorno = null;
        this.$store.avviso.mostra(TIPI[tipo].nome + " registrata", "successo");
        await this.caricaCure();
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    scegliAltroGiorno(tipo) {
      this.altroGiorno = this.altroGiorno === tipo ? null : tipo;
      this.dataScelta = oggiIso();
    },

    async annullaAttivita(a) {
      if (!confirm(`Annullare "${TIPI[a.tipo].nome}" del ${dataLunga(a.data)}?`)) return;
      try {
        await api.delete(`/api/attivita/${a.id}`);
        await this.caricaCure();
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    testoScadenza(s) {
      if (s.stato === "sospesa") return "Sospesa";
      if (s.stato === "in_ritardo") return s.giorni_ritardo === 1 ? "Da ieri" : `In ritardo di ${s.giorni_ritardo} giorni`;
      if (s.stato === "oggi") return "Oggi";
      return quando(s.data).replace(/^./, (c) => c.toUpperCase()) + " · " + dataBreve(s.data);
    },

    testoPercentuale(c) {
      // Percentuale sull'intervallo: negativo = più spesso
      return (c.percentuale > 0 ? "+" : "") + c.percentuale + "%";
    },

    async cambiaFoto(evento) {
      const file = evento.target.files[0];
      if (!file) return;
      this.caricamentoFoto = true;
      const modulo = new FormData();
      modulo.append("file", file);
      try {
        this.pianta = await api.post(`/api/piante/${this.pianta.id}/foto`, modulo);
        this.$store.avviso.mostra("Foto aggiornata e aggiunta al diario", "successo");
        await this.caricaDiario();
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
          attiva: nuovo, distanza_finestra: p.distanza_finestra, schermatura: p.schermatura,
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

    // Distanza dalla finestra della pianta (sua o della stanza)
    testoPosizione() {
      const p = this.pianta;
      if (!p.stanza) return "";
      const distanza = DISTANZE[p.distanza_finestra || p.stanza.distanza_finestra];
      const schermo = p.schermatura && p.schermatura !== "nessuna" ? " · " + SCHERMATURE[p.schermatura].toLowerCase() + " davanti" : "";
      return distanza + schermo;
    },

    // Posizione (0-3) di un livello di luce sulla barra
    indiceLuce(livello) {
      return LIVELLI_LUCE.indexOf(livello);
    },

    async misuraLuce(evento) {
      const file = evento.target.files[0];
      if (!file) return;
      this.misuraInCorso = true;
      const modulo = new FormData();
      modulo.append("file", file);
      try {
        const risultato = await api.post(`/api/piante/${this.pianta.id}/luce`, modulo);
        this.avvisiLuce = risultato.avvisi || [];
        this.istruzioniLuce = false;
        this.$store.avviso.mostra(`Luce misurata: circa ${risultato.lux.toLocaleString("it-IT")} lux`, "successo");
        await this.caricaCure();
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.misuraInCorso = false;
        evento.target.value = "";
      }
    },

    async cancellaMisura() {
      if (!confirm("Cancellare la misura e tornare alla stima dalla posizione?")) return;
      try {
        await api.delete(`/api/piante/${this.pianta.id}/luce`);
        this.avvisiLuce = [];
        await this.caricaCure();
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    testoStagioni(lista) {
      return (lista || []).map((s) => STAGIONI[s].toLowerCase()).join(", ");
    },
  };
}
