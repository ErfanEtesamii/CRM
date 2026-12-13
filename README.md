# Faraz CRM

Persian (RTL) CRM for Farazhonar. The full specification is in `docs/SPEC.md`; progress in `docs/PROGRESS.md`; design choices in `DECISIONS.md`.

## Fast local start (recommended)

Double-click `start.bat`. It starts the stack from `docker-compose.dev.yml`, waits for the site and opens http://localhost:3000. No image rebuild: your code folders are mounted, so edits show up by themselves. `stop.bat` stops it (data is kept), `logs.bat` shows logs. After changing `backend/requirements.txt` run `start.bat rebuild`.

## Start (one command, full build)

```powershell
copy .env.example .env
docker compose up --build
```

- App: http://localhost:3000 — API docs: http://localhost:8000/api/docs — MinIO console: http://localhost:9001
- The backend container runs migrations and the demo seed on start. Demo users: `docs/demo.md`.

## Tests

```powershell
docker compose exec backend pytest -q
cd frontend; npx playwright install chromium; npm run test:e2e   # needs the stack running
```

## Without Docker (development)

Backend (Python 3.12+, PostgreSQL 16 with pg_trgm, Redis):

```powershell
cd backend
pip install -r requirements-dev.txt
$env:DATABASE_URL="postgresql+asyncpg://crm:crm@localhost:5432/crm"
alembic upgrade head; python -m app.seed
uvicorn app.main:app --reload
arq app.workers.main.WorkerSettings      # in another terminal
```

Frontend: `cd frontend; npm install; npm run dev`
