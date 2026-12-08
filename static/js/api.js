// Piccolo client per le API del backend.
// Tutte le chiamate passano da qui: gestione uniforme di errori e sessione scaduta.

export class ErroreApi extends Error {
  constructor(messaggio, stato) {
    super(messaggio);
    this.stato = stato;
  }
}

async function richiesta(metodo, percorso, corpo) {
  const opzioni = { method: metodo, headers: {}, credentials: "same-origin" };
  if (corpo instanceof FormData) {
    opzioni.body = corpo; // il browser imposta da solo il Content-Type multipart
  } else if (corpo !== undefined) {
    opzioni.headers["Content-Type"] = "application/json";
    opzioni.body = JSON.stringify(corpo);
  }

  let risposta;
  try {
    risposta = await fetch(percorso, opzioni);
  } catch {
    throw new ErroreApi("Connessione assente: riprova tra poco", 0);
  }

  // Sessione scaduta: avvisa la shell, che torna alla schermata di accesso
  if (risposta.status === 401 && !percorso.startsWith("/api/auth/")) {
    window.dispatchEvent(new CustomEvent("sessione-scaduta"));
  }

  // Le risposte 204 (es. eliminazioni) non hanno corpo, anche se dichiarate JSON
  const tipo = risposta.headers.get("content-type") || "";
  const testo = risposta.status === 204 ? "" : await risposta.text();
  let dati = null;
  if (testo && tipo.includes("application/json")) {
    try {
      dati = JSON.parse(testo);
    } catch {
      dati = null;
    }
  }

  if (!risposta.ok) {
    throw new ErroreApi(messaggioErrore(dati, risposta.status), risposta.status);
  }
  return dati;
}

// FastAPI restituisce { detail: "..." } oppure { detail: [ {msg, loc}, ... ] } per i dati non validi
function messaggioErrore(dati, stato) {
  const dettaglio = dati && dati.detail;
  if (typeof dettaglio === "string") return dettaglio;
  if (Array.isArray(dettaglio) && dettaglio.length) {
    return "Dati non validi: " + dettaglio.map((d) => d.msg).join("; ");
  }
  return `Errore del server (${stato})`;
}

export const api = {
  get: (p) => richiesta("GET", p),
  post: (p, corpo) => richiesta("POST", p, corpo),
  put: (p, corpo) => richiesta("PUT", p, corpo),
  patch: (p, corpo) => richiesta("PATCH", p, corpo),
  delete: (p, corpo) => richiesta("DELETE", p, corpo),
};
