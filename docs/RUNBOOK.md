# Runbook — Faraz CRM (production)

All commands run on the server in the project folder with `--env-file .env.production -f docker-compose.prod.yml`
(shortened here to `dc`):  `alias dc='docker compose --env-file .env.production -f docker-compose.prod.yml'`

## 1. First install
1. `cp .env.production.example .env.production` and fill **every** value. `JWT_SECRET`: `openssl rand -hex 32`.
2. `dc up -d --build`. The backend runs `alembic upgrade head`, then `python -m app.bootstrap` (creates the tenant, roles, sequences, holidays, activity types and the **owner** from `SEED_OWNER_*` — no demo data), then starts.
3. Open `https://<CRM_DOMAIN>`, log in as the owner and **change the password immediately**.
4. The backend refuses to start when a secret is weak/default, CORS has localhost or `*`, `PUBLIC_BASE_URL` is not https, or `JOBS_INLINE` is true. Read `dc logs backend` — the message lists every problem.

## 2. Health
- `GET /api/health/live` — the process is up. `GET /api/health/ready` — database reachable, migrations at head, Redis reachable (503 + which check failed).
- `dc ps` shows healthchecks. Only Caddy publishes ports (80/443).

## 3. Restart / update
- Restart one service: `dc restart backend` (or `worker`, `frontend`).
- Update: `git pull` (or copy the new zip), `dc up -d --build`. Migrations run on start. **Take a backup first** (section 6). Never run a migration that drops columns without asking the owner and without a fresh backup.

## 4. Rotate keys
| Secret | How | Effect |
|---|---|---|
| `JWT_SECRET` | edit `.env.production`, `dc up -d backend worker` | everyone is logged out once |
| Open API tokens | Settings → API → revoke, create a new one | old token fails immediately; update the caller |
| Webhook secret | Settings → API → webhook → regenerate | update the receiver; deliveries signed with the old one stop verifying |
| Telegram/Bale bot token, `BOT_WEBHOOK_SECRET` | edit env, `dc up -d backend worker`, re-register the webhook from bot settings | |
| DB password | change in Postgres (`ALTER USER`) **and** `.env.production`, then `dc up -d` | brief downtime |
| Owner password | profile → change password | |
Secrets are redacted in logs (`app/core/logging.py`); never paste `.env.production` into a chat, ticket or commit.

## 5. Re-run a sync / rebuild analytics
- Marketplace sync runs from the worker on schedule. A manual run is **Settings → Sync → run now** per channel. Ask the owner before re-running against production; a re-run is idempotent (orders are keyed by channel + external id) but it sends status changes through automation.
- Analytics facts are rebuilt nightly (23:50). Manual: `dc exec backend python -c "import asyncio;from app.core.db import sessionmaker;from app.modules.analytics.facts import rebuild_all\nasync def m():\n  async with sessionmaker()() as s: print(await rebuild_all(s)); await s.commit()\nasyncio.run(m())"` (about 9 s at 20k deals / 100k activities).
- Webhook deliveries that kept failing: Settings → API → deliveries → replay.

## 6. Backups
- The `backup` service writes `BACKUP_DIR` daily at 23:30 UTC: `db-<stamp>.dump` (pg_dump custom), `files-<stamp>.tar.gz`, `sums-<stamp>.sha256`; it verifies each dump with `pg_restore --list` and prunes after `BACKUP_KEEP_DAYS`.
- Manual: `dc exec backup /deploy/backup.sh`. **Copy `BACKUP_DIR` to another machine** — a backup on the same disk is not a backup.
- Restore (destructive for the target database — confirm with the owner first): see `docs/BACKUP_DRILL.md`.

## 7. Common problems
- 502 from Caddy: `dc logs backend` (usually a start-up guard message or a failed migration).
- Login works but pages are empty: Redis/worker down → `dc ps`, `dc logs worker`.
- SMS not sent: SMS settings → gateway status and the failed message list; the gateway phone must be online.
- Disk full: `docker system df`; backups and `crmfiles` volume are the big ones.
