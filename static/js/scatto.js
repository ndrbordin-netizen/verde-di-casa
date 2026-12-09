// Riquadro "Come scattare": prima di aprire la fotocamera mostra esempi di foto giuste e
// sbagliate. Si usa sull'etichetta che contiene l'<input type="file">:
//
//   <label class="bottone" @click="$store.scatto.prima($event, 'pianta')">
//     📷 Scatta <input type="file" accept="image/*" @change="...">
//   </label>
//
// Con "Non mostrarlo più" la scelta resta salvata su questo dispositivo.

import { ESEMPI_SCATTO } from "./illustrazioni.js";

const CHIAVE = (tipo) => `verde-scatto-nascosto-${tipo}`;

export function storeScatto() {
  return {
    aperto: false,
    tipo: "pianta",
    nonPiu: false,
    _input: null,
    _bypass: false,

    get esempi() {
      return ESEMPI_SCATTO[this.tipo];
    },

    // Chiamata al tocco sull'etichetta: se serve, ferma l'apertura e mostra gli esempi
    prima(evento, tipo) {
      if (this._bypass) return;
      const etichetta = evento.currentTarget;
      const input = etichetta.querySelector('input[type="file"]');
      if (!input || input.disabled) return;
      let nascosto = false;
      try { nascosto = localStorage.getItem(CHIAVE(tipo)) === "1"; } catch { /* privato */ }
      if (nascosto) return;
      evento.preventDefault();
      this.tipo = tipo;
      this._input = input;
      this.nonPiu = false;
      this.aperto = true;
    },

    // Mostra gli esempi senza aprire la fotocamera (es. link "come si fa?")
    mostra(tipo) {
      this.tipo = tipo;
      this._input = null;
      this.nonPiu = false;
      this.aperto = true;
    },

    capito() {
      if (this.nonPiu) {
        try { localStorage.setItem(CHIAVE(this.tipo), "1"); } catch { /* privato */ }
      }
      this.aperto = false;
      const input = this._input;
      this._input = null;
      if (input) {
        // Ancora dentro il tocco su "Capito": il browser permette di aprire la fotocamera
        this._bypass = true;
        try { input.click(); } finally { this._bypass = false; }
      }
    },

    chiudi() {
      this.aperto = false;
      this._input = null;
    },
  };
}

// Per "Rivedi la guida iniziale": fa ricomparire anche i riquadri nascosti
export function ripristinaConsigliScatto() {
  for (const tipo of Object.keys(ESEMPI_SCATTO)) {
    try { localStorage.removeItem(CHIAVE(tipo)); } catch { /* privato */ }
  }
}
