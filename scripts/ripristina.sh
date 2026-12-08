#!/bin/sh
# Ripristina database e foto da un backup creato con scripts/backup.sh.
# ATTENZIONE: sostituisce i dati attuali con quelli del backup.
#
# Uso, dalla cartella del progetto sul server:
#   sh scripts/ripristina.sh backup/database-2026-12-08.sql.gz backup/foto-2026-12-08.tar.gz
set -eu
cd "$(dirname "$0")/.."
DATABASE="$1"
FOTO="$2"
[ -f "$DATABASE" ] && [ -f "$FOTO" ] || { echo "File di backup non trovati"; exit 1; }

printf "I dati attuali verranno sostituiti con quelli del backup. Continuare? [s/N] "
read -r risposta
[ "$risposta" = "s" ] || [ "$risposta" = "S" ] || { echo "Annullato"; exit 1; }

docker compose stop app
gunzip -c "$DATABASE" | docker compose exec -T db psql -q -U verde verde
docker compose run --rm -T --no-deps --entrypoint "" app sh -c "rm -rf /dati/foto/* && tar -C /dati -xz" < "$FOTO"
docker compose start app
echo "Ripristino completato"
