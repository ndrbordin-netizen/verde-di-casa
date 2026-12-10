# Verde di Casa

Web app personale (PWA) per gestire le piante di casa con **cure adattate all'ambiente reale**:
stanze, esposizione, temperatura e umidità di casa, stagione e meteo. Si installa su iPhone e Android come
un'app, ha un solo utente protetto da password e manda un promemoria alle 8:00 nei giorni
in cui c'è qualcosa da fare.

## Cosa fa

- **Casa e stanze**: città (per il meteo), temperatura media e umidità di casa per ognuna delle 4 stagioni e, per ogni stanza,
  esposizione, distanza dalla finestra, termosifone vicino, umidità.
- **Piante**: aggiunte da una foto (l'AI riconosce la specie e propone la scheda, che confermi
  o correggi) oppure a mano, da un catalogo di 30 specie comuni o da zero.
- **Schede specie complete**: luce, acqua estate/inverno, umidità, temperatura minima,
  concime, rinvaso, tossicità per gli animali, ciclo di vita ed eventi stagionali.
- **Cure adattive**: annaffiatura, concimazione, controllo e rinvaso calcolati con regole
  scritte nel codice e testate, senza AI. Partono dalla scheda e si correggono per stagione,
  temperatura e umidità di casa, esposizione, termosifone, umidità, vaso e meteo dei giorni precedenti.
  Ogni correzione ha una spiegazione leggibile nell'app.
- **Quanta acqua dare**: per ogni annaffiatura una quantità indicativa (es. "circa 450 ml,
  2 bicchieri") calcolata da diametro del vaso, tipo di pianta e stagione, con il metodo giusto.
- **Luce nel punto della pianta**: stimata da esposizione, distanza dalla finestra e tende o
  ostacoli davanti, oppure misurata con una foto di un foglio bianco (l'app legge i dati di
  scatto e calcola i lux, senza AI e senza salvare la foto). Confronto con la luce che vuole
  la specie e consiglio su dove spostarla.
- **Guida iniziale** al primo accesso: 6 passi a schermo intero (benvenuto, città per il meteo,
  clima di casa, stanze, promemoria con le istruzioni per iPhone, prima pianta). Si può saltare
  e rivedere da Impostazioni. Prima di ogni foto (riconoscimento, diagnosi, misura della luce)
  un riquadro "Come scattare" mostra esempi di foto giuste e sbagliate.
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
- SQLite in locale, PostgreSQL sul server
- Server: Docker Compose con Caddy (HTTPS automatico), pensato per una VPS Aruba Cloud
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
- **Notifiche**: genera le chiavi VAPID con `.venv/bin/python scripts/genera_vapid.py`, mettile nel `.env` con
  `SCHEDULER_ATTIVO=true`. Il browser del computer accetta le notifiche su `http://localhost`;
  sul telefono serve HTTPS, quindi conviene provarle direttamente sul server.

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

## Installazione con Coolify (consigliata se sul server c'è Coolify)

Coolify costruisce l'app dal `Dockerfile`, gestisce l'HTTPS e fa i backup del database.
In questo caso **non** si usano `docker-compose.yml` e `Caddyfile`.

1. **Database**: nel progetto di Coolify, *+ New* → *PostgreSQL* → *Start*. Copia il
   **Postgres URL (internal)**.
2. **App**: *+ New* → *Private Repository (with GitHub App)* → repository `verde-di-casa`,
   branch `claude/wizardly-dirac-zmvlwd`, Build Pack **Dockerfile**, porta esposta **8000**.
   In *Domains* metti `https://piante.tuodominio.it` (record DNS A verso l'IP del server).
3. **Persistent Storage** dell'app: *+ Add* → *Volume Mount*, destinazione `/dati/foto`.
4. **Environment Variables** dell'app:
   ```
   DATABASE_URL=<Postgres URL (internal) del passo 1>
   APP_PASSWORD=<password per entrare>
   SECRET_KEY=<stringa casuale lunga>
   COOKIE_SICURO=true
   SCHEDULER_ATTIVO=true
   CARTELLA_FOTO=/dati/foto
   ANTHROPIC_API_KEY=<chiave Anthropic, facoltativa>
   ANTHROPIC_MODEL=claude-haiku-5-5
   AI_PREZZO_INPUT_MTOK=0.10
   AI_PREZZO_OUTPUT_MTOK=0.50
   VAPID_SUBJECT=mailto:<tuo indirizzo>
   ```
5. **Deploy**. Poi dal *Terminal* dell'app: `python scripts/genera_vapid.py`, copia le due righe
   tra le variabili (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`) e fai **Redeploy**.
6. **Backup**: nella risorsa PostgreSQL, scheda *Backups*, attiva un backup giornaliero.
   Le foto stanno nel volume del passo 3: copialo ogni tanto (vedi la sezione Backup qui sotto).

Verifica, installazione sul telefono e prima configurazione sono uguali ai passi 5–7 della
procedura senza Coolify.

## Installazione su Aruba Cloud (VPS) senza Coolify, passo per passo

Sul server girano tre container gestiti da Docker Compose (`docker-compose.yml`):

- **app**: Verde di Casa (immagine costruita dal `Dockerfile`);
- **db**: PostgreSQL 16, raggiungibile solo dall'app;
- **caddy**: riceve il traffico sulle porte 80 e 443, ottiene e rinnova da solo il certificato
  HTTPS gratuito (Let's Encrypt) e inoltra le richieste all'app.

Database, foto e certificati stanno in volumi Docker e restano al loro posto tra un
aggiornamento e l'altro. L'HTTPS è indispensabile: senza, il telefono non installa l'app e
non riceve notifiche.

### Cosa serve

- Una **Cloud VPS** di Aruba Cloud con **Ubuntu 24.04 LTS** (o 22.04). Basta il taglio più
  piccolo con almeno 1 GB di RAM; 2 GB danno più margine.
- Un **dominio o sottodominio** (es. `piante.tuodominio.it`), anche registrato su Aruba.
- La chiave API di Anthropic, se vuoi le funzioni AI (console.anthropic.com → *API Keys*).

### 1. Crea la VPS e collega il dominio

1. Dal pannello di Aruba Cloud crea la Cloud VPS con Ubuntu e annota il suo **indirizzo IP
   pubblico** e la password di `root` (oppure carica la tua chiave SSH, più sicura).
2. Nella gestione DNS del dominio aggiungi un **record A**: nome `piante` (o quello che
   preferisci), valore l'IP della VPS. La propagazione richiede da pochi minuti a qualche ora;
   controlla con `ping piante.tuodominio.it` che risponda l'IP giusto prima del passo 4.

### 2. Prepara il server

Collegati dal tuo computer:

```bash
ssh root@IP-DELLA-VPS
```

Aggiorna il sistema, installa Docker e apri solo le porte necessarie (SSH, HTTP, HTTPS):

```bash
apt update && apt -y upgrade
```

```bash
curl -fsSL https://get.docker.com | sh
```

```bash
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443 && ufw --force enable
```

### 3. Scarica il progetto e compila il file `.env`

```bash
git clone https://github.com/ndrbordin-netizen/verde-di-casa.git /opt/verde-di-casa
```

Se il repository è privato, git chiede utente e password: come password usa un *token* di
GitHub (GitHub → *Settings* → *Developer settings* → *Personal access tokens*, con permesso di
sola lettura sul repository).

```bash
cd /opt/verde-di-casa && cp .env.example .env
```

Genera i valori casuali che ti servono (ogni comando stampa una stringa da copiare):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

```bash
python3 -c "import secrets; print(secrets.token_hex(24))"
```

Apri il file con `nano .env` e compila:

| Variabile | Valore |
| --- | --- |
| `DOMINIO` | il dominio del passo 1, senza `https://` (es. `piante.tuodominio.it`) |
| `POSTGRES_PASSWORD` | la stringa del secondo comando (solo lettere e numeri) |
| `APP_PASSWORD` | la password per entrare nell'app |
| `SECRET_KEY` | la stringa del primo comando |
| `ANTHROPIC_API_KEY` | la chiave di Anthropic (puoi lasciarla vuota e aggiungerla dopo) |
| `VAPID_SUBJECT` | `mailto:` seguito da un tuo indirizzo email |
| `CRON_TOKEN` | facoltativo, solo se userai il cron esterno (un'altra stringa del primo comando) |

Salva con Ctrl+O, Invio, e esci con Ctrl+X. Poi costruisci l'immagine e genera le chiavi
delle notifiche:

```bash
docker compose build
```

```bash
docker compose run --rm --no-deps app python scripts/genera_vapid.py
```

Copia le due righe stampate (`VAPID_PUBLIC_KEY=...` e `VAPID_PRIVATE_KEY=...`) nel file `.env`
al posto di quelle vuote. Generale **una volta sola**: se in futuro le cambi, ogni telefono
dovrà riattivare le notifiche. Il file `.env` contiene tutti i segreti: resta solo sul server.

### 4. Avvia

```bash
docker compose up -d
```

Al primo avvio vengono create le tabelle del database e Caddy chiede il certificato HTTPS
(servono il record DNS già attivo e le porte 80 e 443 aperte).

### 5. Verifica

```bash
docker compose ps
```

I tre servizi devono risultare `Up`, con `app` e `db` in stato `healthy`. Poi:

- `https://piante.tuodominio.it/health` deve rispondere `{"stato":"ok","database":true}`;
- aprendo il dominio nel browser compare la schermata di accesso, con il lucchetto;
- `docker compose logs app | grep Scheduler` deve mostrare
  `Scheduler dei promemoria attivo (ore 8:00, Europe/Rome)`, e nei log non deve esserci
  l'avviso su `VAPID_SUBJECT`.

Se il certificato non arriva, guarda `docker compose logs caddy`: quasi sempre il dominio non
punta ancora all'IP della VPS o una porta è chiusa.

### 6. Installa l'app sul telefono

- **iPhone (iOS 16.4 o successivo)**: apri il dominio in **Safari**, tocca *Condividi* →
  *Aggiungi alla schermata Home*. Apri Verde di Casa **dall'icona**, entra, tocca **Impostazioni** in
  basso e, nella sezione *Notifiche*, **Attiva le notifiche**. Su iPhone le notifiche funzionano
  solo dall'app aggiunta alla schermata Home, non da Safari.
- **Android**: apri il dominio in Chrome, menu ⋮ → *Installa app* (o *Aggiungi a schermata
  Home*), poi attiva le notifiche da **Impostazioni** come sopra.

Con **Invia una prova** controlli subito che le notifiche arrivino. Ogni dispositivo va
attivato una volta; l'elenco dei dispositivi iscritti è nella stessa sezione.

### 7. Prima configurazione

1. **Casa**: città (per il meteo) e temperatura media e umidità di casa per stagione (l'app riconosce da sola la stagione in corso).
2. **Stanze**: una per ogni ambiente con piante, con esposizione e termosifone.
3. **Piante**: **+ Pianta** → da una foto (AI) oppure a mano, e scegli la stanza.

### Comandi utili

Tutti dalla cartella `/opt/verde-di-casa`:

| Cosa | Comando |
| --- | --- |
| Aggiornare l'app all'ultima versione | `git pull && docker compose up -d --build` |
| Vedere i log dell'app | `docker compose logs -f app` |
| Riavviare | `docker compose restart app` |
| Cambiare una variabile | modifica `.env`, poi `docker compose up -d` |
| Fermare tutto | `docker compose down` (i dati restano nei volumi) |

All'avvio le migrazioni del database vengono applicate da sole. Se un riavvio avviene dopo le
8:00, il promemoria del giorno parte subito (fino alle 12), e mai due volte. I container
ripartono da soli anche dopo un riavvio della VPS.

### Backup

Lo script `scripts/backup.sh` salva il database (dump SQL) e tutte le foto nella cartella
`backup/`, tenendo gli ultimi 14 giorni:

```bash
sh scripts/backup.sh
```

Per farlo ogni notte alle 3, apri `crontab -e` e aggiungi la riga:

```
0 3 * * * cd /opt/verde-di-casa && sh scripts/backup.sh >> backup.log 2>&1
```

I backup stanno sulla stessa VPS: ogni tanto copiane uno sul tuo computer, per esempio con

```bash
scp -r root@IP-DELLA-VPS:/opt/verde-di-casa/backup ./backup-verde
```

oppure attiva anche i backup o gli snapshot della VPS offerti da Aruba Cloud.

Per ripristinare (sostituisce i dati attuali con quelli del backup):

```bash
sh scripts/ripristina.sh backup/database-AAAA-MM-GG.sql.gz backup/foto-AAAA-MM-GG.tar.gz
```

### Cron esterno di riserva (facoltativo)

Lo scheduler interno basta. Se vuoi una garanzia in più, imposta `CRON_TOKEN` nel `.env` e
crea un cron gratuito (es. cron-job.org) ogni giorno alle 8:05 ora italiana che chiama:

```
POST https://piante.tuodominio.it/api/cron/promemoria
X-Cron-Token: <valore di CRON_TOKEN>
```

Se il servizio non permette header personalizzati, usa `GET .../api/cron/promemoria?token=...`.
Il promemoria non parte mai due volte nello stesso giorno, chiunque lo avvii per primo.

## Variabili d'ambiente

L'elenco completo e commentato è in [`.env.example`](.env.example). Le principali:

| Variabile | A cosa serve | Predefinito |
| --- | --- | --- |
| `APP_PASSWORD` | password dell'unico utente | nessuno (obbligatoria) |
| `SECRET_KEY` | firma del cookie di sessione | valore di sviluppo; in produzione l'app non parte senza |
| `DOMINIO` | dominio del server, per HTTPS | solo server |
| `POSTGRES_PASSWORD` | password del database sul server | solo server |
| `COOKIE_SICURO` | cookie solo su HTTPS | `false` (sul server `true`) |
| `DATABASE_URL` | database | SQLite in `dati/verde.db` (sul server PostgreSQL) |
| `CARTELLA_FOTO` | dove salvare le foto | `dati/foto` (sul server il volume `/dati/foto`) |
| `ANTHROPIC_API_KEY` | chiave API, **solo sul server** | vuota = AI spenta |
| `ANTHROPIC_MODEL` | nome del modello con visione | vuoto = AI spenta |
| `AI_PREZZO_INPUT_MTOK` / `AI_PREZZO_OUTPUT_MTOK` | prezzi per il costo stimato | `0.10` / `0.50` dollari per milione di token (Haiku 5.5) |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | chiavi per le notifiche | vuote = notifiche spente |
| `VAPID_SUBJECT` | contatto richiesto dai servizi push | da cambiare con un tuo `mailto:` |
| `ORA_PROMEMORIA` / `FUSO_ORARIO` | orario del promemoria | `8` / `Europe/Rome` |
| `SCHEDULER_ATTIVO` | scheduler interno dei promemoria | `false` (sul server `true`) |
| `CRON_TOKEN` | protegge `/api/cron/promemoria` | vuoto = endpoint spento |

### Modello AI e costi

Il modello predefinito è **Claude Haiku 5.5** (`claude-haiku-5-5`), il più economico: meno di un
centesimo per riconoscimento o diagnosi. Se i riconoscimenti non ti convincono, cambia
`ANTHROPIC_MODEL` nel `.env` e aggiorna i due prezzi, poi `docker compose up -d`:

| Modello | `ANTHROPIC_MODEL` | Prezzi (`AI_PREZZO_INPUT_MTOK` / `AI_PREZZO_OUTPUT_MTOK`) | Costo indicativo per chiamata |
| --- | --- | --- | --- |
| Haiku 5.5 | `claude-haiku-5-5` | `0.10` / `0.50` | meno di 1 centesimo |
| Sonnet 5.5 | `claude-sonnet-5-5` | `2` / `10` | 3–4 centesimi |
| Opus 5.5 | `claude-opus-5-5` | `4` / `20` | 6–7 centesimi |

I prezzi servono solo per la stima mostrata in Impostazioni; il costo reale è nella console di
Anthropic, dove conviene anche impostare un limite di spesa mensile. L'API è a consumo con
crediti prepagati (l'abbonamento a Claude non la include).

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
scripts/             chiavi VAPID, icone, backup e ripristino
tests/               test automatici (pytest)
Dockerfile           immagine dell'app
docker-compose.yml   app + PostgreSQL + Caddy sul server
Caddyfile            configurazione di Caddy (HTTPS)
```

Le regole delle cure sono in `app/cure/motore.py`: ogni correzione è un fattore che allunga
o accorcia l'intervallo, con la sua spiegazione. Per cambiare il comportamento dell'app basta
modificare le costanti all'inizio del file; i test in `tests/test_motore_cure.py` mostrano
l'effetto di ogni regola.

## Problemi comuni

| Problema | Soluzione |
| --- | --- |
| "Password non configurata" all'accesso | imposta `APP_PASSWORD` nel `.env` e rilancia `docker compose up -d` |
| L'app non parte: "SECRET_KEY non impostata" | imposta `SECRET_KEY` nel file `.env` e rilancia `docker compose up -d` |
| Il sito non si apre in HTTPS | controlla che il record DNS punti all'IP della VPS e che le porte 80 e 443 siano aperte; dettagli in `docker compose logs caddy` |
| In Impostazioni l'AI risulta "Non attiva" | mancano `ANTHROPIC_API_KEY` o `ANTHROPIC_MODEL` |
| Errori AI su "modello non disponibile" | controlla il nome in `ANTHROPIC_MODEL`; con un modello non Haiku che non supporta il fallback metti `AI_FALLBACK_RIFIUTO=false` |
| Su iPhone manca il tasto per attivare le notifiche | apri l'app dall'icona sulla schermata Home, non da Safari (iOS 16.4+) |
| Notifiche bloccate | riabilitale nelle impostazioni del telefono (Notifiche → Verde di Casa), poi *Attiva* |
| La notifica di prova non arriva su iPhone | imposta `VAPID_SUBJECT` con un tuo `mailto:` vero, poi disattiva e riattiva |
| Il meteo non compare | controlla la città in *Casa*; senza meteo le cure usano solo stagione e stanza |
