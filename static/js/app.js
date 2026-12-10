// Avvio dell'interfaccia: shell (accesso + navigazione), router a hash e registrazione
// dei componenti delle pagine. Le pagine sono frammenti HTML in /static/pagine/ e
// i loro componenti Alpine in /static/js/pagine/.

import { api } from "./api.js";
import { registraPagine } from "./pagine/index.js";
import { storeScatto } from "./scatto.js";

// Icone della barra in basso (SVG semplici, colore dal CSS)
const ICONE = {
  oggi: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
  piante: '<svg viewBox="0 0 24 24"><path d="M12 21v-9"/><path d="M12 12c0-4 3-7 8-7 0 5-3 8-8 7z"/><path d="M12 14c0-3-2-6-7-6 0 4 2 7 7 6z"/></svg>',
  casa: '<svg viewBox="0 0 24 24"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></svg>',
  altro: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>',
};

// Sezioni principali: percorso (dopo #/), etichetta, titolo della barra in alto
const MENU = [
  { percorso: "oggi", etichetta: "Oggi", titolo: "Oggi", icona: ICONE.oggi },
  { percorso: "piante", etichetta: "Piante", titolo: "Le mie piante", icona: ICONE.piante },
  { percorso: "casa", etichetta: "Casa", titolo: "La mia casa", icona: ICONE.casa },
  { percorso: "impostazioni", etichetta: "Impostazioni", titolo: "Impostazioni", icona: ICONE.altro },
];

// Sotto-pagine: quale voce del menu resta evidenziata
const SEZIONE_PADRE = { pianta: "piante", "pianta-modulo": "piante", specie: "piante", diario: "piante", diagnosi: "piante" };

// Legge l'hash: "#/piante/12" → { sezione: "piante", parametri: ["12"] }
function leggiPercorso() {
  const parti = (location.hash.replace(/^#\/?/, "") || "oggi").split("/").filter(Boolean);
  return { sezione: parti[0], parametri: parti.slice(1) };
}

document.addEventListener("alpine:init", () => {
  const Alpine = window.Alpine;

  // Messaggi brevi in basso: $store.avviso.mostra("Salvato")
  // "visibile" è separato da "testo": così il messaggio resta leggibile mentre sfuma.
  Alpine.store("avviso", {
    testo: "",
    tipo: "info",
    visibile: false,
    _timer: null,
    mostra(testo, tipo = "info", durata = 3000) {
      this.testo = testo;
      this.tipo = tipo;
      this.visibile = true;
      clearTimeout(this._timer);
      this._timer = setTimeout(() => (this.visibile = false), durata);
    },
    errore(e) {
      this.mostra(e?.message || String(e), "errore", 5000);
    },
  });

  // Parametri del percorso corrente, leggibili dai componenti delle pagine
  Alpine.store("percorso", { sezione: "oggi", parametri: [] });

  // Riquadro "Come scattare" (vedi scatto.js), comune a tutte le pagine
  Alpine.store("scatto", storeScatto());

  registraPagine(Alpine);

  Alpine.data("appShell", () => ({
    stato: "avvio", // avvio | login | app
    password: "",
    erroreLogin: "",
    invioInCorso: false,
    menu: MENU,
    sezione: "oggi",
    titolo: "Oggi",

    async init() {
      window.addEventListener("hashchange", () => this.naviga());
      // Le pagine di dettaglio possono cambiare il titolo: $dispatch("imposta-titolo", "Monstera")
      window.addEventListener("imposta-titolo", (e) => (this.titolo = e.detail));
      window.addEventListener("sessione-scaduta", () => {
        this.stato = "login";
        this.erroreLogin = "Sessione scaduta: accedi di nuovo";
      });
      try {
        const s = await api.get("/api/auth/stato");
        if (!s.password_configurata) this.erroreLogin = "Password non configurata sul server (APP_PASSWORD)";
        this.stato = s.loggato ? "app" : "login";
      } catch (e) {
        this.stato = "login";
        this.erroreLogin = e.message;
      }
      if (this.stato === "app") await this.avviaApp();
    },

    // Dopo l'accesso: al primo utilizzo parte la guida iniziale, poi la pagina richiesta
    async avviaApp() {
      try {
        const casa = await api.get("/api/casa");
        const pagina = leggiPercorso().sezione;
        if (!casa.guida_completata && (pagina === "oggi" || !location.hash)) location.hash = "#/benvenuto";
      } catch {
        /* senza profilo casa si apre comunque l'app */
      }
      this.$nextTick(() => this.naviga());
    },

    async accedi() {
      this.invioInCorso = true;
      this.erroreLogin = "";
      try {
        await api.post("/api/auth/login", { password: this.password });
        this.password = "";
        this.stato = "app";
        await this.avviaApp();
      } catch (e) {
        this.erroreLogin = e.message;
      } finally {
        this.invioInCorso = false;
      }
    },

    // Carica il frammento HTML della pagina nel contenitore: Alpine inizializza da solo
    // i componenti x-data che trova nel nuovo contenuto.
    async naviga() {
      const contenitore = document.getElementById("contenuto");
      if (!contenitore) return;
      const { sezione, parametri } = leggiPercorso();
      const voce = MENU.find((m) => m.percorso === sezione);
      this.sezione = voce ? sezione : SEZIONE_PADRE[sezione] || sezione;
      this.titolo = voce ? voce.titolo : "Verde di Casa";
      Alpine.store("percorso").sezione = sezione;
      Alpine.store("percorso").parametri = parametri;

      // Ogni sezione ha il suo file; le sotto-pagine (es. #/pianta/12) usano il file "pianta"
      try {
        const risposta = await fetch(`/static/pagine/${encodeURIComponent(sezione)}.html`, { cache: "no-cache" });
        if (!risposta.ok) throw new Error("Pagina non trovata");
        contenitore.innerHTML = await risposta.text();
      } catch {
        contenitore.innerHTML = '<div class="vuoto"><p>Pagina non disponibile.</p><a href="#/oggi">Torna a Oggi</a></div>';
      }
      window.scrollTo(0, 0);
    },
  }));
});

// Service worker: rende l'app installabile e veloce da riaprire
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      /* senza service worker l'app funziona comunque */
    });
  });
}
