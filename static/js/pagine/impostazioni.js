// Pagina Impostazioni: per ora solo l'uscita. Nei prossimi moduli: costi AI e notifiche.

import { api } from "../api.js";

export function paginaImpostazioni() {
  return {
    async esci() {
      try {
        await api.post("/api/auth/logout");
      } finally {
        location.hash = "";
        location.reload();
      }
    },
  };
}
