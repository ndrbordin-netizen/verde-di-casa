// Diagnosi AI (#/diagnosi/PIANTA_ID per una nuova, #/diagnosi/PIANTA_ID/DIAGNOSI_ID per vederne una).
// Passi: richiesta (foto e/o descrizione) → eventuali domande (max 3) → risultato.

import { api } from "../api.js";
import { dataLunga, fotoUrl } from "../utili.js";

export const STATI_SALUTE = {
  buono: { nome: "Sta bene", classe: "" },
  attenzione: { nome: "Attenzione", classe: "attenzione" },
  grave: { nome: "Grave", classe: "grave" },
};

const PROBABILITA = { alta: "molto probabile", media: "possibile", bassa: "meno probabile" };

export function paginaDiagnosi() {
  return {
    STATI_SALUTE,
    PROBABILITA,
    dataLunga,
    fotoUrl,
    caricamento: true,
    pianta: null,
    aiAttiva: true,
    passo: "richiesta", // richiesta | attesa | domande | risultato
    attesaTesto: "",

    // Richiesta
    fileFoto: null,
    anteprima: "",
    descrizione: "",
    nelDiario: true,

    // Domande e risultato
    diagnosi: null,
    risposte: [],

    async init() {
      const [idPianta, idDiagnosi] = this.$store.percorso.parametri.map(Number);
      try {
        this.pianta = await api.get(`/api/piante/${idPianta}`);
        this.$dispatch("imposta-titolo", "Diagnosi · " + this.pianta.nome);
        if (idDiagnosi) {
          this.mostra(await api.get(`/api/diagnosi/${idDiagnosi}`));
        } else {
          const stato = await api.get("/api/ai/stato");
          this.aiAttiva = stato.configurata;
        }
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    mostra(diagnosi) {
      this.diagnosi = diagnosi;
      if (diagnosi.stato_richiesta === "domande") {
        this.risposte = diagnosi.domande.map((_, i) => diagnosi.risposte[i] || "");
        this.passo = "domande";
      } else {
        this.passo = "risultato";
      }
    },

    // --- Richiesta ---
    sceltaFoto(evento) {
      const file = evento.target.files[0];
      evento.target.value = "";
      if (!file) return;
      if (this.anteprima) URL.revokeObjectURL(this.anteprima);
      this.fileFoto = file;
      this.anteprima = URL.createObjectURL(file);
    },

    togliFoto() {
      URL.revokeObjectURL(this.anteprima);
      this.fileFoto = null;
      this.anteprima = "";
    },

    get puoInviare() {
      return !!this.fileFoto || this.descrizione.trim().length > 0;
    },

    async invia() {
      const modulo = new FormData();
      if (this.fileFoto) modulo.append("file", this.fileFoto);
      if (this.descrizione.trim()) modulo.append("descrizione", this.descrizione.trim());
      modulo.append("aggiungi_al_diario", this.nelDiario ? "true" : "false");
      await this.attendi("Sto esaminando la pianta…", "richiesta",
        () => api.post(`/api/piante/${this.pianta.id}/diagnosi`, modulo));
    },

    async inviaRisposte(vuote = false) {
      const risposte = vuote ? this.risposte.map(() => "") : this.risposte;
      await this.attendi("Preparo la diagnosi…", "domande",
        () => api.post(`/api/diagnosi/${this.diagnosi.id}/risposte`, { risposte }));
    },

    async attendi(testo, passoSeErrore, chiamata) {
      this.attesaTesto = testo;
      this.passo = "attesa";
      try {
        const diagnosi = await chiamata();
        this.mostra(diagnosi);
        // L'indirizzo punta alla diagnosi salvata: ricaricando la pagina la si ritrova
        history.replaceState(null, "", `#/diagnosi/${this.pianta.id}/${diagnosi.id}`);
        window.scrollTo(0, 0);
      } catch (e) {
        this.passo = passoSeErrore;
        this.$store.avviso.mostra(e.message, "errore", 6000);
      }
    },

    // --- Risultato ---
    get r() {
      return this.diagnosi && this.diagnosi.risultato;
    },

    async ricontrollata() {
      try {
        this.diagnosi = await api.post(`/api/diagnosi/${this.diagnosi.id}/ricontrollata`);
        this.$store.avviso.mostra("Ricontrollo segnato come fatto", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async elimina() {
      if (!confirm("Eliminare questa diagnosi dallo storico?")) return;
      try {
        await api.delete(`/api/diagnosi/${this.diagnosi.id}`);
        location.hash = `#/pianta/${this.pianta.id}`;
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },
  };
}
