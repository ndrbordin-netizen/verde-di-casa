// Funzioni di supporto condivise dalle pagine: etichette in italiano e formati di data.

export const ESPOSIZIONI = { N: "Nord", S: "Sud", E: "Est", O: "Ovest" };
export const DISTANZE = { vicino: "Vicino alla finestra", medio: "A media distanza", lontano: "Lontano dalla finestra" };
export const UMIDITA = { secca: "Aria secca", normale: "Umidità normale", umida: "Aria umida" };

const GIORNI = ["dom", "lun", "mar", "mer", "gio", "ven", "sab"];
const MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
const MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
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
export function meseGiorno(testo) {
  if (!testo) return "";
  const [m, g] = testo.split("-").map(Number);
  return `${g} ${MESI_LUNGHI[m - 1]}`;
}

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
