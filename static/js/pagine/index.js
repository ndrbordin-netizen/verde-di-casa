// Registra i componenti Alpine di tutte le pagine.
// Ogni pagina esporta una funzione che restituisce l'oggetto del componente.

import { paginaBenvenuto } from "./benvenuto.js";
import { paginaCasa } from "./casa.js";
import { paginaDiagnosi } from "./diagnosi.js";
import { paginaDiario } from "./diario.js";
import { paginaImpostazioni } from "./impostazioni.js";
import { paginaOggi } from "./oggi.js";
import { paginaPianta } from "./pianta.js";
import { paginaPiantaModulo } from "./pianta-modulo.js";
import { paginaPiante } from "./piante.js";
import { paginaSpecie } from "./specie.js";

export function registraPagine(Alpine) {
  Alpine.data("paginaBenvenuto", paginaBenvenuto);
  Alpine.data("paginaCasa", paginaCasa);
  Alpine.data("paginaDiagnosi", paginaDiagnosi);
  Alpine.data("paginaDiario", paginaDiario);
  Alpine.data("paginaImpostazioni", paginaImpostazioni);
  Alpine.data("paginaOggi", paginaOggi);
  Alpine.data("paginaPiante", paginaPiante);
  Alpine.data("paginaPiantaModulo", paginaPiantaModulo);
  Alpine.data("paginaPianta", paginaPianta);
  Alpine.data("paginaSpecie", paginaSpecie);
}
