// Registra i componenti Alpine di tutte le pagine.
// Ogni pagina esporta una funzione che restituisce l'oggetto del componente.

import { paginaImpostazioni } from "./impostazioni.js";

export function registraPagine(Alpine) {
  Alpine.data("paginaImpostazioni", paginaImpostazioni);
}
