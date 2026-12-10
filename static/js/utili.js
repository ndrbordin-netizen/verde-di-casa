// Funzioni di supporto condivise dalle pagine: etichette in italiano e formati di data.

export const ESPOSIZIONI = { N: "Nord", S: "Sud", E: "Est", O: "Ovest" };
export const DISTANZE = { vicino: "Vicino alla finestra", medio: "A media distanza", lontano: "Lontano dalla finestra" };
export const SCHERMATURE = { nessuna: "Niente", tenda: "Tenda chiara", ostacolo: "Palazzo, balcone o alberi" };
export const UMIDITA = { secca: "Più secca del resto della casa", normale: "Come il resto della casa", umida: "Più umida del resto della casa" };

const GIORNI = ["dom", "lun", "mar", "mer", "gio", "ven", "sab"];
const MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
export const MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
  "agosto", "settembre", "ottobre", "novembre", "dicembre"];

// "2026-12-08" → Date locale (senza slittamenti di fuso orario)
export function daIso(iso) {
  const [a, m, g] = iso.slice(0, 10).split("-").map(Number);
  return new Date(a, m - 1, g);
}

// Date → "2026-12-08"
export function aIso(data) {
  const m = String(data.getMonth() + 1).padStart(2, "0");
  const g = String(data.getDate()).padStart(2, "0");
  return `${data.getFullYear()}-${m}-${g}`;
}

export const oggiIso = () => aIso(new Date());

// "2026-12-08" → "mar 8 dic"
export function dataBreve(iso) {
  if (!iso) return "";
  const d = daIso(iso);
  return `${GIORNI[d.getDay()]} ${d.getDate()} ${MESI[d.getMonth()]}`;
}

// "2026-12-08" → "8 dicembre 2026"
export function dataLunga(iso) {
  if (!iso) return "";
  const d = daIso(iso);
  return `${d.getDate()} ${MESI_LUNGHI[d.getMonth()]} ${d.getFullYear()}`;
}

// "10-15" → "15 ottobre"
// Giorni tra oggi e una data ISO (negativo = nel passato)
export function giorniDaOggi(iso) {
  const oggi = daIso(oggiIso());
  return Math.round((daIso(iso) - oggi) / 86400000);
}

// "tra 3 giorni", "oggi", "in ritardo di 2 giorni"
export function quando(iso) {
  const n = giorniDaOggi(iso);
  if (n === 0) return "oggi";
  if (n === 1) return "domani";
  if (n === -1) return "da ieri";
  if (n > 1) return `tra ${n} giorni`;
  return `in ritardo di ${-n} giorni`;
}

export const LUCE = {
  diretta: "Sole diretto",
  intensa: "Molta luce indiretta",
  media: "Luce media",
  bassa: "Poca luce",
};
export const UMIDITA_SPECIE = { bassa: "Bassa", media: "Media", alta: "Alta" };
export const STAGIONI = { primavera: "Primavera", estate: "Estate", autunno: "Autunno", inverno: "Inverno" };
export const ICONE_STAGIONI = { primavera: "🌱", estate: "☀️", autunno: "🍂", inverno: "❄️" };

// URL di una foto protetta; mini = miniatura per elenchi e griglie
export function fotoUrl(nome, mini = false) {
  if (!nome) return "";
  return "/api/foto/" + (mini ? nome.replace(".jpg", "_mini.jpg") : nome);
}

// Attende `ms` dall'ultima chiamata prima di eseguire (per le ricerche mentre si scrive)
export function rimanda(funzione, ms = 300) {
  let timer;
  return function (...argomenti) {
    clearTimeout(timer);
    timer = setTimeout(() => funzione.apply(this, argomenti), ms);
  };
}

// Testo per la tossicità
export function testoTossicita(valore) {
  if (valore === true) return "Tossica per cani e gatti";
  if (valore === false) return "Non tossica per cani e gatti";
  return "Tossicità non nota";
}

// Tipi di attività: etichette e icone
export const TIPI = {
  annaffiatura: { nome: "Annaffiatura", azione: "Annaffiare", icona: "💧" },
  concimazione: { nome: "Concimazione", azione: "Concimare", icona: "🧪" },
  controllo: { nome: "Controllo", azione: "Controllare", icona: "🔍" },
  rinvaso: { nome: "Rinvaso", azione: "Rinvasare", icona: "🪴" },
};

// "2026-12-08" → "dicembre 2026" (titoli dei mesi nella timeline del diario)
export function meseAnno(iso) {
  if (!iso) return "";
  const d = daIso(iso);
  return `${MESI_LUNGHI[d.getMonth()]} ${d.getFullYear()}`;
}

// Giorni tra due date ISO (b - a)
export function giorniTra(a, b) {
  return Math.round((daIso(b) - daIso(a)) / 86400000);
}

// Pianta disegnata, al posto della foto quando la pianta non ne ha una
export const PIANTA_SVG =
  '<svg width="64" height="70" viewBox="0 0 44 48" aria-hidden="true"><path d="M22 30C20 18 10 10 4 12c2 10 10 16 18 18z" fill="#4FBF73"/>' +
  '<path d="M22 30c2-14 12-22 18-20-2 12-10 18-18 20z" fill="#8EE29E"/><path d="M22 30c-2-12 2-22 6-26 4 8 2 18-6 26z" fill="#2F9A55"/>' +
  '<path d="M12 32h20l-3 16H15z" fill="#EBC2A6"/></svg>';
