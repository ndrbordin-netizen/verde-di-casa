// Notifiche push nel browser: permesso, iscrizione al servizio push e registrazione sul server.

import { api, ErroreApi } from "./api.js";

const IOS = /iphone|ipad|ipod/i.test(navigator.userAgent) ||
  (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const INSTALLATA = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;

// ok | ios_da_installare | non_supportate
export function supporto() {
  const api = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  // Su iPhone e iPad le notifiche funzionano solo dall'app aggiunta alla schermata Home (iOS 16.4+)
  if (IOS && !INSTALLATA) return "ios_da_installare";
  return api ? "ok" : "non_supportate";
}

// granted | denied | default | non_disponibile
export function permesso() {
  return "Notification" in window ? Notification.permission : "non_disponibile";
}

async function registrazione() {
  return navigator.serviceWorker.ready;
}

export async function iscrizioneAttuale() {
  if (supporto() !== "ok") return null;
  const reg = await navigator.serviceWorker.getRegistration();
  return reg ? reg.pushManager.getSubscription() : null;
}

function chiaveInByte(base64url) {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

function nomeDispositivo() {
  const ua = navigator.userAgent;
  if (/iphone/i.test(ua)) return "iPhone";
  if (/ipad/i.test(ua) || (IOS && /macintosh/i.test(ua))) return "iPad";
  if (/android/i.test(ua)) return "Android";
  if (/macintosh/i.test(ua)) return "Mac";
  if (/windows/i.test(ua)) return "Windows";
  return "Browser";
}

export async function attiva(chiavePubblica) {
  if (!chiavePubblica) throw new ErroreApi("Notifiche non configurate sul server", 503);
  // Il permesso va chiesto in risposta a un tocco (su iOS è obbligatorio)
  const risposta = await Notification.requestPermission();
  if (risposta !== "granted") {
    throw new ErroreApi("Permesso negato: abilita le notifiche per Verde di Casa nelle impostazioni del telefono", 0);
  }
  const reg = await registrazione();
  let iscrizione = await reg.pushManager.getSubscription();
  // Un'iscrizione fatta con chiavi VAPID diverse va rifatta
  if (iscrizione) {
    const chiave = iscrizione.options && iscrizione.options.applicationServerKey;
    const attesa = chiaveInByte(chiavePubblica);
    if (chiave && new Uint8Array(chiave).join() !== attesa.join()) {
      await iscrizione.unsubscribe();
      iscrizione = null;
    }
  }
  if (!iscrizione) {
    iscrizione = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: chiaveInByte(chiavePubblica) });
  }
  await api.post("/api/push/iscrizione", { ...iscrizione.toJSON(), dispositivo: nomeDispositivo() });
  return iscrizione;
}

export async function disattiva() {
  const iscrizione = await iscrizioneAttuale();
  if (!iscrizione) return;
  await api.delete("/api/push/iscrizione", { endpoint: iscrizione.endpoint });
  await iscrizione.unsubscribe();
}
