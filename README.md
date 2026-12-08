# Verde di Casa

Web app personale (PWA) per gestire le piante di casa con **cure adattate all'ambiente reale**:
stanze, esposizione, riscaldamento, stagione e meteo.

Stack: Python + FastAPI, SQLAlchemy + Alembic (SQLite in locale, PostgreSQL su Render),
interfaccia HTML + JavaScript + Alpine.js senza build, AI con l'API di Anthropic, meteo da Open-Meteo.

## Stato dei lavori

| Modulo | Contenuto | Stato |
| --- | --- | --- |
| 1 | Base: configurazione, database, login, scheletro della PWA, render.yaml | ✅ |
| 2 | Profilo casa e meteo | ✅ |
| 3 | Piante e schede specie | ✅ |
| 4 | Cure adattive, pagina Oggi, storico | ✅ |
| 5 | AI: identificazione da foto, contatore costi | ✅ |
| 6 | Diario fotografico | ✅ |
| 7 | Diagnosi AI | ✅ |
| 8 | Notifiche push | ✅ |
| 9 | Rifinitura, README completo e deploy | |

## Avvio in locale

Serve Python 3.12 o successivo.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # poi imposta almeno APP_PASSWORD
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```

Apri http://localhost:8000 ed entra con la password di `APP_PASSWORD`.

## Notifiche push (in breve)

Genera una volta le chiavi VAPID e copiale nel `.env` (o nelle variabili d'ambiente su Render):

```bash
.venv/bin/python scripts/genera_vapid.py
```

Imposta anche `VAPID_SUBJECT` con un tuo indirizzo (`mailto:...`) e `SCHEDULER_ATTIVO=true`.
Poi, dal telefono: Impostazioni → Notifiche → Attiva. Su iPhone l'app va prima aggiunta alla
schermata Home (iOS 16.4+). Il promemoria parte alle 8:00 ora italiana, una sola volta al giorno,
solo se ci sono cure. Come riserva si può chiamare `/api/cron/promemoria` con l'header
`X-Cron-Token` uguale a `CRON_TOKEN`. La guida completa arriverà nel modulo 9.

## Test

```bash
.venv/bin/pytest
```
