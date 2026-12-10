// Service worker di Verde di Casa.
// - Interfaccia (HTML, CSS, JS, icone): "prima la rete, poi la cache", così gli
//   aggiornamenti arrivano subito ma l'app si apre anche senza connessione.
// - API e foto: sempre dalla rete (dati personali e sempre aggiornati).
// - Notifiche push: mostrate qui anche ad app chiusa; il tocco apre la pagina Oggi.

const VERSIONE_CACHE = "verde-v7";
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
    caches
      .open(VERSIONE_CACHE)
      // cache: "reload" scavalca la cache del browser: si salvano sempre i file appena pubblicati
      .then((cache) => cache.addAll(RISORSE_BASE.map((u) => new Request(u, { cache: "reload" }))))
      .then(() => self.skipWaiting())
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

  // I file statici vanno sempre ricontrollati col server (304 se non sono cambiati)
  const daScaricare = url.pathname.startsWith("/static/") ? new Request(richiesta, { cache: "no-cache" }) : richiesta;
  evento.respondWith(
    fetch(daScaricare)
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

// --- Notifiche push ---
self.addEventListener("push", (evento) => {
  let dati = {};
  try {
    dati = evento.data ? evento.data.json() : {};
  } catch {
    dati = { testo: evento.data ? evento.data.text() : "" };
  }
  const titolo = dati.titolo || "Verde di Casa";
  evento.waitUntil(
    self.registration.showNotification(titolo, {
      body: dati.testo || "Ci sono cure da fare oggi.",
      icon: "/static/icone/icona-192.png",
      badge: "/static/icone/icona-192.png",
      tag: dati.tag || "promemoria", // una nuova notifica sostituisce la precedente
      renotify: true,
      lang: "it",
      data: { url: dati.url || "/#/oggi" },
    })
  );
});

self.addEventListener("notificationclick", (evento) => {
  evento.notification.close();
  const destinazione = new URL(evento.notification.data?.url || "/#/oggi", self.location.origin).href;
  evento.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((finestre) => {
      // Se l'app è già aperta la porta in primo piano, altrimenti la apre
      for (const finestra of finestre) {
        if (new URL(finestra.url).origin === self.location.origin && "focus" in finestra) {
          return finestra.focus().then((f) => (f && "navigate" in f ? f.navigate(destinazione) : f));
        }
      }
      return self.clients.openWindow(destinazione);
    })
  );
});

// Il browser può rinnovare l'iscrizione da solo: la ri-registriamo sul server
self.addEventListener("pushsubscriptionchange", (evento) => {
  const vecchia = evento.oldSubscription;
  evento.waitUntil(
    (async () => {
      const stato = await fetch("/api/push/stato", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null));
      if (!stato || !stato.chiave_pubblica) return;
      const nuova = evento.newSubscription || (await self.registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: chiaveInByte(stato.chiave_pubblica),
      }));
      await fetch("/api/push/iscrizione", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...nuova.toJSON(), dispositivo: "rinnovata" }),
      });
      if (vecchia) {
        await fetch("/api/push/iscrizione", {
          method: "DELETE",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ endpoint: vecchia.endpoint }),
        });
      }
    })().catch(() => {})
  );
});

function chiaveInByte(base64url) {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}
