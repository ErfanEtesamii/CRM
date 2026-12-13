#!/bin/sh
# Daily backup: database (pg_dump custom format) + uploaded files (tar.gz) + sha256 sums. Retention: KEEP_DAYS (default 14).
# Env: PGHOST PGUSER PGPASSWORD PGDATABASE (standard libpq), BACKUP_OUT (default /backups), FILES_DIR (default /data/files)
set -eu
OUT="${BACKUP_OUT:-/backups}"; FILES="${FILES_DIR:-/data/files}"; KEEP="${KEEP_DAYS:-14}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
DB="$OUT/db-$STAMP.dump"; FL="$OUT/files-$STAMP.tar.gz"
pg_dump --format=custom --no-owner --no-privileges --file="$DB.partial" "${PGDATABASE}"
mv "$DB.partial" "$DB"
if [ -d "$FILES" ]; then tar -czf "$FL.partial" -C "$FILES" . && mv "$FL.partial" "$FL"; else FL=""; fi
( cd "$OUT" && sha256sum "$(basename "$DB")" ${FL:+"$(basename "$FL")"} > "sums-$STAMP.sha256" )
# a backup that cannot be listed is not a backup: verify the dump is readable before pruning anything
pg_restore --list "$DB" > /dev/null
find "$OUT" -maxdepth 1 -type f \( -name 'db-*.dump' -o -name 'files-*.tar.gz' -o -name 'sums-*.sha256' \) -mtime "+$KEEP" -delete
echo "backup ok: $DB ${FL:-(no files dir)}"
