#!/bin/sh
# Backup di database e foto di Verde di Casa (installazione con Docker Compose).
#
# Uso, dalla cartella del progetto sul server:
#   sh scripts/backup.sh               # salva in ./backup
#   sh scripts/backup.sh /percorso     # salva altrove
# Tiene gli ultimi 14 giorni. Per farlo ogni notte alle 3, con "crontab -e":
#   0 3 * * * cd /opt/verde-di-casa && sh scripts/backup.sh >> backup.log 2>&1
set -eu
cd "$(dirname "$0")/.."
DESTINAZIONE="${1:-backup}"
GIORNO="$(date +%F)"
mkdir -p "$DESTINAZIONE"

docker compose exec -T db pg_dump -U verde --clean --if-exists verde | gzip > "$DESTINAZIONE/database-$GIORNO.sql.gz"
docker compose exec -T app tar -C /dati -cz foto > "$DESTINAZIONE/foto-$GIORNO.tar.gz"
find "$DESTINAZIONE" -name '*.gz' -mtime +14 -delete

echo "Backup del $GIORNO completato in $DESTINAZIONE"
