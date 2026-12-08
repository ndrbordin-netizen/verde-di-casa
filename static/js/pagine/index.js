// Registra i componenti Alpine di tutte le pagine.
// Ogni pagina esporta una funzione che restituisce l'oggetto del componente.

import { paginaCasa } from "./casa.js";
import { paginaImpostazioni } from "./impostazioni.js";

export function registraPagine(Alpine) {
  Alpine.data("paginaCasa", paginaCasa);
  Alpine.data("paginaImpostazioni", paginaImpostazioni);
}
