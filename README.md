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
| 8 | Notifiche push | |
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

## Test

```bash
.venv/bin/pytest
```
