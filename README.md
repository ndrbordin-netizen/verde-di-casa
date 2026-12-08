# Verde di Casa

Web app personale (PWA) per gestire le piante di casa con **cure adattate all'ambiente reale**:
stanze, esposizione, riscaldamento, stagione e meteo. Si installa su iPhone e Android come
un'app, ha un solo utente protetto da password e manda un promemoria alle 8:00 nei giorni
in cui c'è qualcosa da fare.

## Cosa fa

- **Casa e stanze**: città (per il meteo), periodo del riscaldamento e, per ogni stanza,
  esposizione, distanza dalla finestra, termosifone vicino, umidità.
- **Piante**: aggiunte da una foto (l'AI riconosce la specie e propone la scheda, che confermi
  o correggi) oppure a mano, da un catalogo di 30 specie comuni o da zero.
- **Schede specie complete**: luce, acqua estate/inverno, umidità, temperatura minima,
  concime, rinvaso, tossicità per gli animali, ciclo di vita ed eventi stagionali.
- **Cure adattive**: annaffiatura, concimazione, controllo e rinvaso calcolati con regole
  scritte nel codice e testate, senza AI. Partono dalla scheda e si correggono per stagione,
  riscaldamento, esposizione, termosifone, umidità, vaso e meteo dei giorni precedenti.
  Ogni correzione ha una spiegazione leggibile nell'app.
- **Pagina Oggi**: cure in ritardo, di oggi e dei prossimi giorni, con il tasto *Fatto*
  (annullabile) e i ricontrolli dopo una diagnosi.
- **Notifiche push** alle 8:00 ora italiana, solo se ci sono cure da fare.
- **Diario fotografico** di ogni pianta: griglia, timeline per mese con i giorni tra
  una foto e l'altra, visualizzatore a schermo intero.
- **Diagnosi AI su richiesta**: foto e/o descrizione. L'AI può fare fino a 3 domande prima di
  rispondere, dice quando la foto non basta e cosa servirebbe, propone cause, cosa fare subito,
  cosa evitare e quando ricontrollare. Tutto resta nello storico della pianta.
- **Costi AI sotto controllo**: in Impostazioni il numero di chiamate e il costo stimato del mese.

Senza chiave AI l'app funziona lo stesso: le piante si aggiungono a mano, e cure, pagina Oggi,
diario e notifiche restano attivi.

## Tecnologie

- Python 3.12+ con FastAPI, SQLAlchemy 2 e Alembic (migrazioni del database)
- SQLite in locale, PostgreSQL su Render
- Interfaccia HTML + JavaScript + Alpine.js, senza passaggi di build
- AI: API di Anthropic con visione (risposte in JSON strutturato)
- Meteo: [Open-Meteo](https://open-meteo.com) (gratuito, senza chiave)
- Notifiche: Web Push standard (VAPID) con `pywebpush`, scheduler interno con APScheduler
- Foto: ridimensionate a 1600 px (più una miniatura) e salvate su disco; le foto HEIC
  dell'iPhone vengono convertite in JPEG

## Avvio in locale

Serve Python 3.12 o successivo.

```bash
git clone https://github.com/ndrbordin-netizen/verde-di-casa.git
cd verde-di-casa
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Apri `.env` e imposta almeno `APP_PASSWORD`. Poi crea il database e avvia:

```bash
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```

Apri http://localhost:8000 ed entra con la password scelta. Database e foto finiscono nella
cartella `dati/`, esclusa da git.

Facoltativo in locale:
- **AI**: imposta `ANTHROPIC_API_KEY` nel `.env` (`ANTHROPIC_MODEL` è già compilato).
- **Notifiche**: genera le chiavi VAPID (vedi il passo 1 del deploy), mettile nel `.env` con
  `SCHEDULER_ATTIVO=true`. Il browser del computer accetta le notifiche su `http://localhost`;
  sul telefono serve HTTPS, quindi conviene provarle direttamente su Render.

Per aprire l'app dal telefono sulla rete di casa avvia con `--host 0.0.0.0` e apri
`http://IP-DEL-COMPUTER:8000`. Senza HTTPS però non si installa come app e non riceve notifiche.

## Test

```bash
.venv/bin/pytest
```

I test usano un database SQLite temporaneo e un client AI finto: nessuna chiamata a pagamento,
nessuna notifica vera. Per eseguirli su PostgreSQL (il database indicato viene svuotato):

```bash
TEST_DATABASE_URL=postgresql://utente@localhost/verde_test .venv/bin/pytest
```

## Deploy su Render, passo per passo

Il file `render.yaml` descrive tutto: servizio web, database PostgreSQL e disco persistente
per le foto. Il disco richiede un piano a pagamento per il servizio web (*Starter*), e anche il
database ha un piano a pagamento: controlla i prezzi aggiornati su render.com prima di confermare.

### 1. Prepara le chiavi

Sul tuo computer, nella cartella del progetto:

```bash
.venv/bin/python scripts/genera_vapid.py
```

Lo script stampa due righe, `VAPID_PUBLIC_KEY=...` e `VAPID_PRIVATE_KEY=...`: tienile da parte.
Generale **una volta sola**: se in futuro le cambi, ogni telefono dovrà riattivare le notifiche.
La chiave privata è un segreto: non metterla nel repository.

Ti servono anche:
- una password lunga per entrare nell'app;
- la chiave API di Anthropic (console.anthropic.com → *API Keys*), se vuoi le funzioni AI.

### 2. Crea il Blueprint

1. Accedi a [dashboard.render.com](https://dashboard.render.com) e collega il tuo account GitHub.
2. **New → Blueprint**, scegli il repository `verde-di-casa` e il branch da pubblicare.
3. Render legge `render.yaml` e mostra cosa creerà: il servizio `verde-di-casa`,
   il database `verde-di-casa-db` e il disco `dati-verde`.
4. Ti chiede i valori delle variabili segrete (quelle con `sync: false` nel file):

   | Variabile | Valore |
   | --- | --- |
   | `APP_PASSWORD` | la password per entrare |
   | `ANTHROPIC_API_KEY` | la chiave di Anthropic (puoi lasciarla vuota e aggiungerla dopo) |
   | `VAPID_PUBLIC_KEY` | la prima riga stampata dallo script |
   | `VAPID_PRIVATE_KEY` | la seconda riga |
   | `VAPID_SUBJECT` | `mailto:` seguito da un tuo indirizzo email |

   `SECRET_KEY` e `CRON_TOKEN` le genera Render; `DATABASE_URL` arriva dal database.
5. Conferma con **Apply**. Il primo deploy richiede qualche minuto: a ogni avvio vengono
   applicate le migrazioni del database (`alembic upgrade head`) e poi parte l'app.

Per cambiare una variabile in seguito: servizio `verde-di-casa` → scheda **Environment** →
modifica → **Save Changes** (il servizio si riavvia da solo).

### 3. Verifica

- Apri l'indirizzo del servizio (`https://verde-di-casa-xxxx.onrender.com`): deve comparire
  la schermata di accesso.
- `https://.../health` deve rispondere `{"stato":"ok","database":true}`.
- Nella scheda **Logs** deve esserci `Scheduler dei promemoria attivo (ore 8:00, Europe/Rome)`
  e **non** l'avviso su `VAPID_SUBJECT`.

### 4. Installa l'app sul telefono

- **iPhone (iOS 16.4 o successivo)**: apri l'indirizzo in **Safari**, tocca *Condividi* →
  *Aggiungi alla schermata Home*. Apri Verde di Casa **dall'icona**, entra, tocca **Altro** in
  basso e, nella sezione *Notifiche*, **Attiva le notifiche**. Su iPhone le notifiche funzionano
  solo dall'app aggiunta alla schermata Home, non da Safari.
- **Android**: apri l'indirizzo in Chrome, menu ⋮ → *Installa app* (o *Aggiungi a schermata
  Home*), poi attiva le notifiche da **Altro** come sopra.

Con **Invia una prova** controlli subito che le notifiche arrivino. Ogni dispositivo va
attivato una volta; l'elenco dei dispositivi iscritti è nella stessa sezione.

### 5. Prima configurazione

1. **Casa**: città (per il meteo) e periodo del riscaldamento.
2. **Stanze**: una per ogni ambiente con piante, con esposizione e termosifone.
3. **Piante**: **+ Pianta** → da una foto (AI) oppure a mano, e scegli la stanza.

### Aggiornamenti

Ogni push sul branch collegato fa partire un nuovo deploy (*Auto-Deploy* di Render). Le
migrazioni del database vengono applicate da sole all'avvio. Se un riavvio avviene dopo le
8:00, il promemoria del giorno parte subito all'avvio (fino alle 12), e mai due volte.

### Cron esterno di riserva (facoltativo)

Lo scheduler interno basta. Se vuoi una garanzia in più, crea un cron gratuito
(es. cron-job.org) ogni giorno alle 8:05 ora italiana che chiama:

```
POST https://TUO-INDIRIZZO/api/cron/promemoria
X-Cron-Token: <valore di CRON_TOKEN, nella scheda Environment di Render>
```

Se il servizio non permette header personalizzati, usa `GET .../api/cron/promemoria?token=...`.
Il promemoria non parte mai due volte nello stesso giorno, chiunque lo avvii per primo.

### Backup

- Il database PostgreSQL di Render ha backup automatici, con durata che dipende dal piano.
- Le foto stanno sul disco persistente (`/var/data/foto`), di cui Render conserva snapshot
  periodici; puoi anche copiarle dalla *Shell* del servizio.

## Variabili d'ambiente

L'elenco completo e commentato è in [`.env.example`](.env.example). Le principali:

| Variabile | A cosa serve | Predefinito |
| --- | --- | --- |
| `APP_PASSWORD` | password dell'unico utente | nessuno (obbligatoria) |
| `SECRET_KEY` | firma del cookie di sessione | valore di sviluppo; in produzione l'app non parte senza |
| `COOKIE_SICURO` | cookie solo su HTTPS | `false` (su Render `true`) |
| `DATABASE_URL` | database | SQLite in `dati/verde.db` |
| `CARTELLA_FOTO` | dove salvare le foto | `dati/foto` (su Render `/var/data/foto`) |
| `ANTHROPIC_API_KEY` | chiave API, **solo sul server** | vuota = AI spenta |
| `ANTHROPIC_MODEL` | nome del modello con visione | vuoto = AI spenta |
| `AI_PREZZO_INPUT_MTOK` / `AI_PREZZO_OUTPUT_MTOK` | prezzi per il costo stimato | `4` / `20` dollari per milione di token |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | chiavi per le notifiche | vuote = notifiche spente |
| `VAPID_SUBJECT` | contatto richiesto dai servizi push | da cambiare con un tuo `mailto:` |
| `ORA_PROMEMORIA` / `FUSO_ORARIO` | orario del promemoria | `8` / `Europe/Rome` |
| `SCHEDULER_ATTIVO` | scheduler interno dei promemoria | `false` (su Render `true`) |
| `CRON_TOKEN` | protegge `/api/cron/promemoria` | vuoto = endpoint spento |

Se cambi modello AI, aggiorna anche i due prezzi: servono solo per la stima mostrata in
Impostazioni (il costo reale è nella console di Anthropic).

## Sicurezza e privacy

- La chiave di Anthropic e la chiave VAPID privata stanno solo nelle variabili d'ambiente
  del server: mai nel codice, nel repository o nel browser.
- Tutte le API e le foto richiedono il login. Dopo 5 password sbagliate dallo stesso
  indirizzo, o 30 in tutto, l'accesso si blocca per 15 minuti.
- Il contenuto delle notifiche è cifrato per il singolo dispositivo: i servizi push di
  Apple e Google non possono leggerlo.
- Ad Anthropic vengono inviati solo le foto e i dati della pianta che servono alla singola
  richiesta (riconoscimento o diagnosi), e solo quando la chiedi tu.

## Struttura del progetto

```
app/
  main.py            avvio dell'app, scheduler, file statici
  config.py          impostazioni lette dalle variabili d'ambiente
  auth.py            login con password unica
  modelli.py         tabelle del database
  schemi.py          formati dei dati delle API
  api/               endpoint REST (casa, specie, piante, cure, diario, diagnosi, ai, push)
  cure/              motore delle cure adattive (regole pure e testabili) e pianificatore
  ai/                client Anthropic, prompt, identificazione e diagnosi
  servizi/           foto, meteo, catalogo, push, promemoria, data e ora italiana
  dati/              catalogo iniziale delle specie
alembic/             migrazioni del database
static/              PWA: index.html, pagine, JavaScript, CSS, icone, service worker
scripts/             generazione delle chiavi VAPID e delle icone
tests/               test automatici (pytest)
render.yaml          configurazione di Render
```

Le regole delle cure sono in `app/cure/motore.py`: ogni correzione è un fattore che allunga
o accorcia l'intervallo, con la sua spiegazione. Per cambiare il comportamento dell'app basta
modificare le costanti all'inizio del file; i test in `tests/test_motore_cure.py` mostrano
l'effetto di ogni regola.

## Problemi comuni

| Problema | Soluzione |
| --- | --- |
| "Password non configurata" all'accesso | imposta `APP_PASSWORD` e riavvia |
| Su Render l'app non parte: "SECRET_KEY non impostata" | controlla che `SECRET_KEY` sia nella scheda *Environment* |
| In Impostazioni l'AI risulta "Non attiva" | mancano `ANTHROPIC_API_KEY` o `ANTHROPIC_MODEL` |
| Errori AI su "modello non disponibile" | controlla il nome in `ANTHROPIC_MODEL`; se il modello non supporta il fallback metti `AI_FALLBACK_RIFIUTO=false` |
| Su iPhone manca il tasto per attivare le notifiche | apri l'app dall'icona sulla schermata Home, non da Safari (iOS 16.4+) |
| Notifiche bloccate | riabilitale nelle impostazioni del telefono (Notifiche → Verde di Casa), poi *Attiva* |
| La notifica di prova non arriva su iPhone | imposta `VAPID_SUBJECT` con un tuo `mailto:` vero, poi disattiva e riattiva |
| Il meteo non compare | controlla la città in *Casa*; senza meteo le cure usano solo stagione e stanza |
