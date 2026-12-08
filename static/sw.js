// Service worker di Verde di Casa.
// - Interfaccia (HTML, CSS, JS, icone): "prima la rete, poi la cache", così gli
//   aggiornamenti arrivano subito ma l'app si apre anche senza connessione.
// - API e foto: sempre dalla rete (dati personali e sempre aggiornati).
// - Notifiche push: gestite qui (modulo 8).

const VERSIONE_CACHE = "verde-v1";
const RISORSE_BASE = [
  "/",
  "/static/css/app.css",
  "/static/js/app.js",
  "/static/js/api.js",
  "/static/js/vendor/alpine.min.js",
  "/static/icone/icona-192.png",
];

self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches.open(VERSIONE_CACHE).then((cache) => cache.addAll(RISORSE_BASE)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (evento) => {
  // Elimina le cache delle versioni precedenti
  evento.waitUntil(
    caches
      .keys()
      .then((nomi) => Promise.all(nomi.filter((n) => n !== VERSIONE_CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (evento) => {
  const richiesta = evento.request;
  const url = new URL(richiesta.url);

  // Solo GET della nostra origine; API e foto non passano dalla cache
  if (richiesta.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/health") return;

  evento.respondWith(
    fetch(richiesta)
      .then((risposta) => {
        if (risposta.ok) {
          const copia = risposta.clone();
          caches.open(VERSIONE_CACHE).then((cache) => cache.put(richiesta, copia));
        }
        return risposta;
      })
      .catch(() => caches.match(richiesta).then((r) => r || caches.match("/")))
  );
});
