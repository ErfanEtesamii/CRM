#!/bin/sh
# Restore on a fresh server:  restore.sh <db-*.dump> [files-*.tar.gz]
# Needs PGHOST PGUSER PGPASSWORD PGDATABASE. DESTRUCTIVE for the target database: it is dropped and recreated, so it
# refuses to run unless CONFIRM_RESTORE=yes is set. Run the migrations afterwards (docker compose up does it).
set -eu
DUMP="${1:?usage: restore.sh <db.dump> [files.tar.gz]}"; FILES_TAR="${2:-}"; FILES="${FILES_DIR:-/data/files}"
[ "${CONFIRM_RESTORE:-}" = "yes" ] || { echo "Set CONFIRM_RESTORE=yes to drop and recreate ${PGDATABASE}" >&2; exit 2; }
SUM="$(dirname "$DUMP")/sums-$(basename "$DUMP" | sed 's/^db-//; s/\.dump$//').sha256"
if [ -f "$SUM" ]; then ( cd "$(dirname "$DUMP")" && sha256sum -c "$(basename "$SUM")" ); else echo "WARNING: no checksum file next to the dump" >&2; fi
ADMIN_DB="${ADMIN_DB:-postgres}"
psql -d "$ADMIN_DB" -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS \"$PGDATABASE\" WITH (FORCE)" -c "CREATE DATABASE \"$PGDATABASE\""
pg_restore --no-owner --no-privileges --exit-on-error -d "$PGDATABASE" "$DUMP"
if [ -n "$FILES_TAR" ]; then mkdir -p "$FILES" && tar -xzf "$FILES_TAR" -C "$FILES"; fi
echo "restore ok"
