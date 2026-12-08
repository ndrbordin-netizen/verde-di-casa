# Immagine dell'app Verde di Casa (usata da docker-compose.yml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# L'app gira con un utente senza privilegi; /dati/foto è il volume delle foto
RUN useradd --create-home --uid 1000 verde && mkdir -p /dati/foto && chown -R verde:verde /dati
USER verde

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"

# Prima le migrazioni del database, poi l'app. Un solo processo: lo scheduler dei
# promemoria è interno e non deve partire due volte.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
