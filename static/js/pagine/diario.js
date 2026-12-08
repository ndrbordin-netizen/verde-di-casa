// Diario fotografico di una pianta (#/diario/ID): griglia o timeline, più un visualizzatore
// a tutto schermo per sfogliare le foto, correggere data e nota, eliminarle o usarle
// come foto principale.

import { api } from "../api.js";
import { dataLunga, fotoUrl, giorniTra, meseAnno, oggiIso } from "../utili.js";

export function paginaDiario() {
  return {
    dataLunga,
    fotoUrl,
    oggiIso,
    pianta: null,
    foto: [], // dalla più recente
    caricamento: true,
    vista: localStorage.getItem("vista-diario") || "griglia", // griglia | timeline

    // Nuova foto in attesa di conferma
    nuova: null, // { file, anteprima, data, nota }
    invio: false,

    // Visualizzatore
    aperta: null, // indice in `foto`
    modifica: null, // { data, nota } mentre si corregge
    _toccoX: null,

    async init() {
      const id = Number(this.$store.percorso.parametri[0]);
      try {
        const [pianta, foto] = await Promise.all([
          api.get(`/api/piante/${id}`),
          api.get(`/api/piante/${id}/diario`),
        ]);
        this.pianta = pianta;
        this.foto = foto;
        this.$dispatch("imposta-titolo", "Diario di " + pianta.nome);
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    scegliVista(vista) {
      this.vista = vista;
      localStorage.setItem("vista-diario", vista);
    },

    // --- Timeline: foto raggruppate per mese ---
    get mesi() {
      const gruppi = [];
      for (const f of this.foto) {
        const titolo = meseAnno(f.data);
        if (!gruppi.length || gruppi[gruppi.length - 1].titolo !== titolo) gruppi.push({ titolo, foto: [] });
        gruppi[gruppi.length - 1].foto.push(f);
      }
      return gruppi;
    },

    // "12 giorni dopo la foto precedente" (la precedente in ordine di tempo è la successiva nella lista)
    distanza(f) {
      const i = this.foto.indexOf(f);
      const precedente = this.foto[i + 1];
      if (!precedente) return "La prima foto del diario";
      const giorni = giorniTra(precedente.data, f.data);
      if (giorni === 0) return "Lo stesso giorno della precedente";
      if (giorni === 1) return "Il giorno dopo la precedente";
      return `${giorni} giorni dopo la precedente`;
    },

    // --- Aggiunta ---
    sceltaFile(evento) {
      const file = evento.target.files[0];
      evento.target.value = "";
      if (!file) return;
      if (this.nuova) URL.revokeObjectURL(this.nuova.anteprima);
      // Data vuota = la prende il server dalla foto (EXIF) o usa oggi
      this.nuova = { file, anteprima: URL.createObjectURL(file), data: "", nota: "" };
    },

    annullaNuova() {
      URL.revokeObjectURL(this.nuova.anteprima);
      this.nuova = null;
    },

    async inviaNuova() {
      this.invio = true;
      const modulo = new FormData();
      modulo.append("file", this.nuova.file);
      if (this.nuova.data) modulo.append("data", this.nuova.data);
      if (this.nuova.nota.trim()) modulo.append("nota", this.nuova.nota.trim());
      try {
        await api.post(`/api/piante/${this.pianta.id}/diario`, modulo);
        this.annullaNuova();
        await this.ricarica();
        this.$store.avviso.mostra("Foto aggiunta al diario", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.invio = false;
      }
    },

    async ricarica() {
      [this.foto, this.pianta] = await Promise.all([
        api.get(`/api/piante/${this.pianta.id}/diario`),
        api.get(`/api/piante/${this.pianta.id}`),
      ]);
    },

    // --- Visualizzatore ---
    get corrente() {
      return this.aperta === null ? null : this.foto[this.aperta];
    },

    apri(f) {
      this.aperta = this.foto.indexOf(f);
      this.modifica = null;
    },

    chiudi() {
      this.aperta = null;
      this.modifica = null;
    },

    // Avanti = foto più recente, indietro = più vecchia (come scorrere il tempo)
    vai(passo) {
      const nuovo = this.aperta - passo;
      if (nuovo >= 0 && nuovo < this.foto.length) {
        this.aperta = nuovo;
        this.modifica = null;
      }
    },

    tasto(evento) {
      if (this.aperta === null || this.modifica) return;
      if (evento.key === "ArrowRight") this.vai(1);
      else if (evento.key === "ArrowLeft") this.vai(-1);
      else if (evento.key === "Escape") this.chiudi();
    },

    inizioTocco(evento) {
      this._toccoX = evento.touches[0].clientX;
    },

    fineTocco(evento) {
      if (this._toccoX === null) return;
      const delta = evento.changedTouches[0].clientX - this._toccoX;
      this._toccoX = null;
      if (Math.abs(delta) > 50) this.vai(delta < 0 ? 1 : -1);
    },

    iniziaModifica() {
      this.modifica = { data: this.corrente.data, nota: this.corrente.nota || "" };
    },

    async salvaModifica() {
      const id = this.corrente.id;
      try {
        await api.put(`/api/diario/${id}`, { data: this.modifica.data, nota: this.modifica.nota });
        await this.ricarica();
        // La data può essere cambiata: ritrova la foto nella nuova posizione
        this.aperta = this.foto.findIndex((f) => f.id === id);
        this.modifica = null;
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async usaComePrincipale() {
      try {
        this.pianta = await api.post(`/api/diario/${this.corrente.id}/principale`);
        this.$store.avviso.mostra("Ora è la foto principale", "successo");
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async elimina() {
      if (!confirm("Eliminare questa foto dal diario?")) return;
      try {
        await api.delete(`/api/diario/${this.corrente.id}`);
        const indice = this.aperta;
        await this.ricarica();
        if (!this.foto.length) this.chiudi();
        else this.aperta = Math.min(indice, this.foto.length - 1);
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },
  };
}
