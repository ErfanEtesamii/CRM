# Backup and restore drill

Performed on 2026-12-13 against a seeded database (124 tables) in the build sandbox, using the same scripts the production `backup` service uses.

## Steps (repeat on the real server before go-live)
1. Backup: `dc exec backup /deploy/backup.sh` → produces `db-*.dump`, `files-*.tar.gz`, `sums-*.sha256`; the script itself verifies with `pg_restore --list`.
2. Copy the three files to a **different** machine.
3. On the target (a fresh server or a scratch database), with `PGHOST PGUSER PGPASSWORD PGDATABASE` set:
   `CONFIRM_RESTORE=yes ./deploy/restore.sh db-<stamp>.dump files-<stamp>.tar.gz`
   (verifies the checksum, drops and recreates the database, restores, extracts files).
4. Start the stack (`dc up -d`): migrations are a no-op at head.
5. Check: `alembic current` = head and `alembic check` is clean; `/api/health/ready` is 200; log in as the owner; open the dashboard; open a person with an attachment.
6. Compare row counts of every table between source and restored database.

## Result of the drill
- Restore into a new database succeeded; files restored; alembic version 0012; `alembic check` clean; owner login 200; dashboard 200.
- Row counts over all 124 tables matched except `audit_logs` (+1) and `sessions` (+1) — both caused by the login done *after* the restore.
- `/api/health/ready` returned 503 in the sandbox only because it has no Redis (expected; the check works).
- Not covered by the drill (needs the real server): timing of a restore at production size, and the off-site copy.
