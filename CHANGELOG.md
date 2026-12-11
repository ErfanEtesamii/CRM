# CHANGELOG

## [0.1.0] — 2026-12-11 — Part 1: setup, identity, shared engines

### Added
- Project skeleton: Docker Compose (postgres, redis, minio, backend, worker, frontend), `.env.example`, `.gitignore`, Alembic migration `0001`.
- **Module 1 — identity:** users, system roles (مالک / مدیر / کاربر), 29 permissions with Persian labels, teams with weights, visibility groups with 4 levels per entity, `visible()` query filter with masked rows, argon2 passwords, 15-min JWT + rotating refresh tokens with reuse detection, login guard (IP allow-list, 3 failures → 15-min lock + security notification), deactivation wizard with transfer, last-owner protection, audit log with readable Persian diffs (monthly partitions, append-only trigger), security notifications, secrets redaction in logs.
- **Module 2 — shared engines:** filter engine (field registry, all comparators, nested and/or, Jalali-aware dates, joins, validation, Persian chips), saved views, custom fields (runtime validation, reorder, delete/restore, safe type change, filter registration), Persian normalisation and phone normalisation, global search framework with ranking, Jalali utilities and business-day maths with holidays, per-tenant sequences, transactional outbox + dispatcher with retry and dead letter, arq worker with cron jobs, notifications with tabs, important flag, channel preferences and live SSE.
- **Frontend:** Next.js RTL app with Vazirmatn, login, app shell (right sidebar, global search with `/`, notification bell + red important flag), settings pages: users (invite, deactivation wizard), roles, visibility groups, teams, security (IP list with "test my IP", notifications, sessions), audit log; filter-builder component.
- Tests: 90 backend tests (pytest) and 2 Playwright e2e tests.
- Demo seed (`python -m app.seed`) and `docs/demo.md`.
