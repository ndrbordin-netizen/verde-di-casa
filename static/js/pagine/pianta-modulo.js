// Modulo per aggiungere una pianta (#/pianta-modulo) o modificarla (#/pianta-modulo/ID).
// Passo 1: scelta della specie (salvate + catalogo, da foto con l'AI, oppure scheda a mano).
// Passo 1-AI: l'AI propone la specie e la scheda, la persona conferma o corregge.
// Passo 2: dati della pianta e foto (la foto usata per riconoscerla viene riproposta).

import { api } from "../api.js";
import { DISTANZE, LUCE, SCHERMATURE, STAGIONI, UMIDITA_SPECIE, rimanda } from "../utili.js";

const PIANTA_VUOTA = () => ({
  nome: "",
  specie_id: null,
  stanza_id: null,
  data_acquisto: "",
  vaso_cm: "",
  terriccio: "",
  note: "",
  attiva: true,
  distanza_finestra: "",   // "" = come la stanza
  schermatura: "nessuna",
});

export function paginaPiantaModulo() {
  return {
    LUCE,
    UMIDITA_SPECIE,
    DISTANZE,
    SCHERMATURE,
    idPianta: null,
    passo: "specie", // specie | manuale | ai-attesa | proposta | dati
    caricamento: true,
    salvataggio: false,

    // Passo 1
    ricerca: "",
    risultati: [],
    specieScelta: null, // { id, nome_comune, nome_scientifico }
    manuale: { nome_comune: "", nome_scientifico: "", luce: "media", acqua_estate_giorni: 7,
      acqua_inverno_giorni: 14, tossica_animali: "" },

    // Passo 1-AI
    aiAttiva: false,
    attesaTesto: "",
    proposta: null, // risposta di /api/ai/identifica o /api/ai/scheda
    tossica: "", // "si" | "no" | "" per il menu della proposta
    notaFoto: "",
    confermaInCorso: false,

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
        // Lo stato dell'AI non deve bloccare la pagina: se fallisce, l'AI resta nascosta
        api.get("/api/ai/stato").then((s) => { this.aiAttiva = s.configurata; }).catch(() => {});
        if (this.idPianta) {
          const p = await api.get(`/api/piante/${this.idPianta}`);
          this.pianta = {
            nome: p.nome, specie_id: p.specie.id, stanza_id: p.stanza ? p.stanza.id : null,
            data_acquisto: p.data_acquisto || "", vaso_cm: p.vaso_cm ?? "", terriccio: p.terriccio || "",
            note: p.note || "", attiva: p.attiva,
            distanza_finestra: p.distanza_finestra || "", schermatura: p.schermatura || "nessuna",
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

    // --- Passo 1-AI: riconoscimento da foto o scheda da nome ---
    async fotoDaRiconoscere(evento) {
      const file = evento.target.files[0];
      evento.target.value = ""; // permette di riscegliere la stessa foto
      if (!file) return;
      this.impostaFoto(file); // la stessa foto diventerà quella della pianta
      const modulo = new FormData();
      modulo.append("file", file);
      if (this.notaFoto.trim()) modulo.append("nota", this.notaFoto.trim());
      await this.chiediAllAi("Sto riconoscendo la pianta…", () => api.post("/api/ai/identifica", modulo));
    },

    async schedaDaNome() {
      const nome = this.ricerca.trim();
      if (nome.length < 2) return;
      await this.chiediAllAi(`Preparo la scheda di «${nome}»…`, () => api.post("/api/ai/scheda", { nome }));
    },

    async chiediAllAi(testo, chiamata) {
      this.attesaTesto = testo;
      this.passo = "ai-attesa";
      try {
        const proposta = await chiamata();
        this.proposta = proposta;
        const t = proposta.scheda && proposta.scheda.tossica_animali;
        this.tossica = t === true ? "si" : t === false ? "no" : "";
        this.passo = "proposta";
      } catch (e) {
        // Con l'AI non disponibile si torna alla ricerca: l'app resta usabile
        this.passo = "specie";
        this.$store.avviso.mostra(e.message, "errore", 6000);
      }
    },

    testoStagioni(lista) {
      return lista.length ? lista.map((s) => STAGIONI[s].toLowerCase()).join(", ") : "mai";
    },

    async usaCorrispondenza() {
      const c = this.proposta.corrispondenza;
      await this.scegli({ tipo: c.tipo, specie_id: c.specie_id, chiave: c.chiave });
    },

    async confermaProposta() {
      this.confermaInCorso = true;
      const scheda = { ...this.proposta.scheda, origine: "ai" };
      scheda.nome_scientifico = scheda.nome_scientifico || null;
      scheda.acqua_estate_giorni = Number(scheda.acqua_estate_giorni);
      scheda.acqua_inverno_giorni = Number(scheda.acqua_inverno_giorni);
      scheda.tossica_animali = this.tossica === "" ? null : this.tossica === "si";
      try {
        const specie = await api.post("/api/specie", scheda);
        this.impostaSpecie(specie);
        this.$store.avviso.mostra("Scheda salvata: puoi rivederla quando vuoi", "successo", 3000);
      } catch (e) {
        this.$store.avviso.errore(e);
      } finally {
        this.confermaInCorso = false;
      }
    },

    lasciaPerdereProposta() {
      this.proposta = null;
      this.passo = "specie";
    },

    // --- Passo 2: dati e foto ---
    sceltaFoto(evento) {
      const file = evento.target.files[0];
      if (file) this.impostaFoto(file);
    },

    // Distanza tipica delle piante nella stanza scelta, per l'opzione "come la stanza"
    distanzaStanza() {
      const s = this.stanze.find((x) => x.id == this.pianta.stanza_id);
      return s ? DISTANZE[s.distanza_finestra].toLowerCase() : "";
    },

    impostaFoto(file) {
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
        distanza_finestra: p.distanza_finestra || null,
        schermatura: p.schermatura,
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
