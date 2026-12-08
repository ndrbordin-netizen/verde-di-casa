// Modulo per aggiungere una pianta (#/pianta-modulo) o modificarla (#/pianta-modulo/ID).
// Passo 1: scelta della specie (salvate + catalogo, oppure scheda scritta a mano).
// Passo 2: dati della pianta e foto.

import { api } from "../api.js";
import { LUCE, rimanda } from "../utili.js";

const PIANTA_VUOTA = () => ({
  nome: "",
  specie_id: null,
  stanza_id: null,
  data_acquisto: "",
  vaso_cm: "",
  terriccio: "",
  note: "",
  attiva: true,
});

export function paginaPiantaModulo() {
  return {
    LUCE,
    idPianta: null,
    passo: "specie", // specie | manuale | dati
    caricamento: true,
    salvataggio: false,

    // Passo 1
    ricerca: "",
    risultati: [],
    specieScelta: null, // { id, nome_comune, nome_scientifico }
    manuale: { nome_comune: "", nome_scientifico: "", luce: "media", acqua_estate_giorni: 7,
      acqua_inverno_giorni: 14, tossica_animali: "" },

    // Passo 2
    pianta: PIANTA_VUOTA(),
    stanze: [],
    fileFoto: null,
    anteprimaFoto: "",

    async init() {
      const id = this.$store.percorso.parametri[0];
      this.idPianta = id ? Number(id) : null;
      this.cercaRimandata = rimanda(() => this.cerca(), 250);
      try {
        this.stanze = await api.get("/api/stanze");
        if (this.idPianta) {
          const p = await api.get(`/api/piante/${this.idPianta}`);
          this.pianta = {
            nome: p.nome, specie_id: p.specie.id, stanza_id: p.stanza ? p.stanza.id : null,
            data_acquisto: p.data_acquisto || "", vaso_cm: p.vaso_cm ?? "", terriccio: p.terriccio || "",
            note: p.note || "", attiva: p.attiva,
          };
          this.specieScelta = p.specie;
          this.passo = "dati";
          this.$dispatch("imposta-titolo", "Modifica " + p.nome);
        } else {
          this.$dispatch("imposta-titolo", "Nuova pianta");
        }
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.caricamento = false;
      }
    },

    // --- Passo 1: specie ---
    async cerca() {
      const q = this.ricerca.trim();
      if (!q) {
        this.risultati = [];
        return;
      }
      try {
        this.risultati = await api.get("/api/specie/cerca?q=" + encodeURIComponent(q));
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    async scegli(r) {
      try {
        const specie = r.tipo === "catalogo"
          ? await api.post("/api/specie/da-catalogo", { chiave: r.chiave })
          : await api.get(`/api/specie/${r.specie_id}`);
        this.impostaSpecie(specie);
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    impostaSpecie(specie) {
      this.specieScelta = specie;
      this.pianta.specie_id = specie.id;
      if (!this.pianta.nome) this.pianta.nome = specie.nome_comune;
      this.passo = "dati";
    },

    scriviAMano() {
      this.manuale.nome_comune = this.ricerca.trim();
      this.passo = "manuale";
    },

    async salvaManuale() {
      const m = this.manuale;
      try {
        const specie = await api.post("/api/specie", {
          nome_comune: m.nome_comune,
          nome_scientifico: m.nome_scientifico || null,
          luce: m.luce,
          acqua_estate_giorni: Number(m.acqua_estate_giorni),
          acqua_inverno_giorni: Number(m.acqua_inverno_giorni),
          tossica_animali: m.tossica_animali === "" ? null : m.tossica_animali === "si",
        });
        this.impostaSpecie(specie);
        this.$store.avviso.mostra("Scheda creata: potrai completarla dalla pagina della pianta", "successo", 4000);
      } catch (e) {
        this.$store.avviso.errore(e);
      }
    },

    // --- Passo 2: dati e foto ---
    sceltaFoto(evento) {
      const file = evento.target.files[0];
      if (!file) return;
      this.fileFoto = file;
      if (this.anteprimaFoto) URL.revokeObjectURL(this.anteprimaFoto);
      this.anteprimaFoto = URL.createObjectURL(file);
    },

    async salva() {
      this.salvataggio = true;
      const p = this.pianta;
      const dati = {
        nome: p.nome,
        specie_id: p.specie_id,
        stanza_id: p.stanza_id ? Number(p.stanza_id) : null,
        data_acquisto: p.data_acquisto || null,
        vaso_cm: p.vaso_cm === "" || p.vaso_cm === null ? null : Number(p.vaso_cm),
        terriccio: p.terriccio || null,
        note: p.note || null,
        attiva: p.attiva,
      };
      try {
        const salvata = this.idPianta
          ? await api.put(`/api/piante/${this.idPianta}`, dati)
          : await api.post("/api/piante", dati);
        if (this.fileFoto) {
          const modulo = new FormData();
          modulo.append("file", this.fileFoto);
          try {
            await api.post(`/api/piante/${salvata.id}/foto`, modulo);
          } catch (e) {
            // La pianta è salvata comunque: segnaliamo solo il problema della foto
            this.$store.avviso.mostra("Pianta salvata, ma la foto no: " + e.message, "errore", 6000);
          }
        }
        location.hash = `#/pianta/${salvata.id}`;
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.salvataggio = false;
      }
    },

    annulla() {
      location.hash = this.idPianta ? `#/pianta/${this.idPianta}` : "#/piante";
    },
  };
}
