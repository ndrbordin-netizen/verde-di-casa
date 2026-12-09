// Illustrazioni dell'app (guida iniziale e "Come scattare"): SVG semplici, disegnati a mano,
// nei colori dell'app. Si inseriscono con x-html.

const FOGLIA = "#3f8a4c";
const FOGLIA_CHIARA = "#6fb27b";
const FOGLIA_SCURA = "#2f6b3a";
const VASO = "#d9825b";
const VASO_SCURO = "#b9653f";
const TERRA = "#6b4a34";

// Pianta in vaso centrata in (cx, base): base = fondo del vaso. s = scala.
function pianta(cx, base, s = 1) {
  const t = (x, y) => `${cx + x * s},${base + y * s}`;
  return `
  <g>
    <path d="M${t(0, -46)} C${t(-4, -70)} ${t(-30, -88)} ${t(-44, -84)} C${t(-40, -66)} ${t(-20, -52)} ${t(0, -46)}Z" fill="${FOGLIA}"/>
    <path d="M${t(0, -46)} C${t(6, -76)} ${t(34, -92)} ${t(46, -86)} C${t(40, -64)} ${t(20, -50)} ${t(0, -46)}Z" fill="${FOGLIA_CHIARA}"/>
    <path d="M${t(0, -44)} C${t(-2, -84)} ${t(6, -104)} ${t(12, -112)} C${t(20, -94)} ${t(12, -62)} ${t(0, -44)}Z" fill="${FOGLIA_SCURA}"/>
    <path d="M${t(0, -44)} C${t(-14, -60)} ${t(-36, -62)} ${t(-50, -54)} C${t(-36, -42)} ${t(-16, -40)} ${t(0, -44)}Z" fill="${FOGLIA_CHIARA}"/>
    <path d="M${t(0, -44)} C${t(14, -58)} ${t(36, -60)} ${t(50, -50)} C${t(36, -40)} ${t(16, -40)} ${t(0, -44)}Z" fill="${FOGLIA}"/>
    <rect x="${cx - 26 * s}" y="${base - 46 * s}" width="${52 * s}" height="${10 * s}" rx="${3 * s}" fill="${VASO_SCURO}"/>
    <ellipse cx="${cx}" cy="${base - 44 * s}" rx="${20 * s}" ry="${3 * s}" fill="${TERRA}"/>
    <path d="M${t(-23, -36)} L${t(23, -36)} L${t(18, 0)} L${t(-18, 0)}Z" fill="${VASO}"/>
  </g>`;
}

// Angoli del mirino della fotocamera
function mirino(x, y, l, a, colore = "#2f6b3a") {
  const d = 18;
  return `<g fill="none" stroke="${colore}" stroke-width="4" stroke-linecap="round">
    <path d="M${x} ${y + d}V${y}H${x + d}"/><path d="M${x + l - d} ${y}H${x + l}V${y + d}"/>
    <path d="M${x} ${y + a - d}V${y + a}H${x + d}"/><path d="M${x + l - d} ${y + a}H${x + l}V${y + a - d}"/>
  </g>`;
}

function svg(contenuto, vista = "0 0 240 200") {
  return `<svg viewBox="${vista}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${contenuto}</svg>`;
}

const SFONDO_TONDO = `<circle cx="120" cy="104" r="84" fill="#e6f0e3"/>`;

export const ILLUSTRAZIONI = {
  benvenuto: svg(`
    ${SFONDO_TONDO}
    <circle cx="178" cy="46" r="18" fill="#f2cd5c"/>
    <g stroke="#f2cd5c" stroke-width="4" stroke-linecap="round">
      <path d="M178 16v-8M178 84v-8M148 46h-8M216 46h-8M157 25l-5-5M204 72l-5-5M157 67l-5 5M204 20l-5 5"/>
    </g>
    <path d="M56 110l40-32 40 32" fill="none" stroke="#2f6b3a" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"/>
    ${pianta(120, 178, 1)}
    <path d="M40 178h160" stroke="#c9d6c4" stroke-width="4" stroke-linecap="round"/>
  `),

  meteo: svg(`
    ${SFONDO_TONDO}
    <path d="M30 70 C70 72 90 130 140 132 S200 150 214 154" fill="none" stroke="#6fb27b" stroke-width="4" stroke-dasharray="2 8" stroke-linecap="round"/>
    <g transform="translate(36 34)">
      <rect width="86" height="34" rx="10" fill="#fff" stroke="#dfe3dc"/>
      <circle cx="18" cy="17" r="9" fill="#f2cd5c"/>
      <text x="34" y="14" font-size="8" fill="#5d665f" font-family="sans-serif">Caldo</text>
      <text x="34" y="26" font-size="10" font-weight="700" fill="#1f2420" font-family="sans-serif">più acqua</text>
    </g>
    <g transform="translate(128 96)">
      <rect width="92" height="34" rx="10" fill="#fff" stroke="#dfe3dc"/>
      <path d="M12 23h18a6 6 0 0 0 0-12 9 9 0 0 0-17 1 5.5 5.5 0 0 0-1 11z" fill="#9cc7e8"/>
      <text x="38" y="14" font-size="8" fill="#5d665f" font-family="sans-serif">Fresco</text>
      <text x="38" y="26" font-size="10" font-weight="700" fill="#1f2420" font-family="sans-serif">meno acqua</text>
    </g>
    ${pianta(84, 182, 0.85)}
  `),

  clima: svg(`
    ${SFONDO_TONDO}
    <g transform="translate(62 36)">
      <rect x="0" y="0" width="22" height="100" rx="11" fill="#fff" stroke="#c9d6c4" stroke-width="3"/>
      <rect x="7" y="40" width="8" height="56" rx="4" fill="#e0794f"/>
      <circle cx="11" cy="112" r="18" fill="#e0794f"/>
      <g stroke="#c9d6c4" stroke-width="2"><path d="M26 20h8M26 40h8M26 60h8M26 80h8"/></g>
    </g>
    <g transform="translate(140 52)">
      <path d="M26 0 C26 0 0 34 0 54 a26 26 0 0 0 52 0 C52 34 26 0 26 0z" fill="#9cc7e8"/>
      <path d="M14 56 a12 12 0 0 0 12 12" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>
      <text x="26" y="104" text-anchor="middle" font-size="14" font-weight="700" fill="#2f6b3a" font-family="sans-serif">%</text>
    </g>
  `),

  stanze: svg(`
    ${SFONDO_TONDO}
    <rect x="58" y="34" width="124" height="96" rx="8" fill="#dff0fb" stroke="#2f6b3a" stroke-width="5"/>
    <path d="M120 34v96M58 82h124" stroke="#2f6b3a" stroke-width="4"/>
    <circle cx="156" cy="58" r="11" fill="#f2cd5c"/>
    <path d="M50 134h140" stroke="#b9653f" stroke-width="8" stroke-linecap="round"/>
    ${pianta(92, 182, 0.55)}
    ${pianta(150, 182, 0.45)}
    <g transform="translate(196 150)" font-family="sans-serif" font-size="9" font-weight="700" fill="#2f6b3a" text-anchor="middle">
      <circle r="18" fill="#fff" stroke="#c9d6c4" stroke-width="2"/>
      <text y="-7">N</text><text y="14">S</text><text x="-11" y="4">O</text><text x="11" y="4">E</text>
    </g>
  `),

  prima_pianta: svg(`
    ${SFONDO_TONDO}
    ${mirino(56, 30, 128, 150)}
    ${pianta(120, 166, 0.95)}
    <g transform="translate(160 64)">
      <circle r="16" fill="#2f6b3a"/>
      <path d="M-7 0h14M0 -7v14" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>
    </g>
  `),
};

// --- Esempi per "Come scattare" (miniature tonde) ---

const TONDO = (contenuto, sfondo = "#f6f5f0") => svg(`
  <defs><clipPath id="c"><circle cx="60" cy="60" r="58"/></clipPath></defs>
  <circle cx="60" cy="60" r="58" fill="${sfondo}"/>
  <g clip-path="url(#c)">${contenuto}</g>`, "0 0 120 120");

function foglia(cx, cy, s, colore = FOGLIA, angolo = 0) {
  return `<g transform="translate(${cx} ${cy}) rotate(${angolo}) scale(${s})">
    <path d="M0 40 C-30 10 -24 -30 0 -44 C24 -30 30 10 0 40Z" fill="${colore}"/>
    <path d="M0 38V-40" stroke="${FOGLIA_SCURA}" stroke-width="2"/>
  </g>`;
}

export const ESEMPI_SCATTO = {
  pianta: {
    titolo: "Come fotografare la pianta",
    buono: { svg: TONDO(pianta(60, 104, 0.82)), testo: "Pianta intera, al centro" },
    errori: [
      { svg: TONDO(`${foglia(40, 70, 1.6, FOGLIA)}${foglia(92, 52, 1.4, FOGLIA_CHIARA, 30)}`), testo: "Troppo vicino" },
      { svg: TONDO(pianta(60, 78, 0.28)), testo: "Troppo lontano" },
      { svg: TONDO(`${pianta(30, 100, 0.4)}${pianta(62, 92, 0.48)}${pianta(94, 102, 0.38)}`), testo: "Più piante" },
    ],
    nota: "Luce naturale, senza flash. Se la pianta ha fiori o foglie particolari, includili.",
  },
  diagnosi: {
    titolo: "Come fotografare il problema",
    buono: {
      svg: TONDO(`${foglia(60, 62, 1.25, FOGLIA)}<circle cx="52" cy="54" r="7" fill="#c9a24a"/><circle cx="66" cy="74" r="5" fill="#a37b2c"/>`),
      testo: "Il problema da vicino, a fuoco",
    },
    errori: [
      { svg: TONDO(`<g filter="url(#sf)">${foglia(60, 62, 1.25, FOGLIA)}</g><defs><filter id="sf"><feGaussianBlur stdDeviation="5"/></filter></defs>`), testo: "Sfocata" },
      { svg: TONDO(`${foglia(60, 62, 1.25, "#24402a")}`, "#3a3f3b"), testo: "Al buio" },
      { svg: TONDO(pianta(60, 78, 0.28)), testo: "Troppo lontano" },
    ],
    nota: "Se puoi, aggiungi anche una foto della pianta intera e del retro delle foglie.",
  },
  luce: {
    titolo: "Come misurare la luce",
    buono: {
      svg: TONDO(`<rect x="14" y="20" width="92" height="80" rx="3" fill="#fff" stroke="#dfe3dc" stroke-width="2"/>`, "#e8e2d4"),
      testo: "Solo il foglio bianco, che riempie la foto",
    },
    errori: [
      { svg: TONDO(`<rect x="20" y="16" width="80" height="64" fill="#dff0fb" stroke="#5d665f" stroke-width="4"/><path d="M60 16v64M20 48h80" stroke="#5d665f" stroke-width="3"/><rect x="30" y="86" width="60" height="24" fill="#fff"/>`, "#cfc8b8"), testo: "Finestra nella foto" },
      { svg: TONDO(`<rect x="14" y="20" width="92" height="80" rx="3" fill="#fff"/><path d="M14 20 L70 20 L40 100 L14 100Z" fill="#8a8a84" opacity="0.6"/>`, "#e8e2d4"), testo: "Con la tua ombra" },
      { svg: TONDO(`<rect x="14" y="20" width="92" height="80" rx="3" fill="#fff"/><circle cx="60" cy="60" r="34" fill="#fff6c8"/><path d="M60 14v14M60 92v14M14 60h14M92 60h14" stroke="#f2cd5c" stroke-width="5" stroke-linecap="round"/>`, "#e8e2d4"), testo: "Con il flash" },
    ],
    nota: "Verso mezzogiorno, con il foglio dove sta la pianta e rivolto verso la finestra. La foto non viene salvata.",
  },
};
