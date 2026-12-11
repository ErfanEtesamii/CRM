# CHANGELOG

## [0.3.0] — 2026-12-11 — Part 3: pipelines, deals and cases

### Added
- **Module 4:** pipelines and stages (emoji, probability, stagnant/rotten days, final stage), one shared `pipeline_items` core for deals and cases, numbering (deals from 7465), people/links/pins per item, deal lines and amount.
- `move_stage` as the single stage-change path with stage history and time-in-stage; won/lost (reason)/close/reopen rules with permissions; confirmation for planned activities; case → deal conversion; duplicate; soft delete.
- Pipeline editor (add/reorder/delete stages with item move, delete pipeline with move or archive), lookups for tags, sources and lost reasons.
- Kanban (drag and drop, per-column count and sum, load more), list with summary, forecast by Jalali month with a column for items with no date, quick filter, saved views and advanced filter on deal/case.
- Item detail page: fields, lines, people, links, stage times, timeline (audit + stage moves).
- Health flag columns + nightly job (stub rules); extension points for Module 5.
- Filter fields, search providers, export, merge children and customer-360 provider for deals/cases.
- Migration 0003 (only creates tables); seed for demo pipelines and 19 demo items.

## [0.2.0] — 2026-12-11 — Part 2: people and companies

### Added
- **Module 3 — people and companies:** people and companies with auto code (people from 10146) and manual code, several phones (mobile/phone/fax/WhatsApp, SMS opt-out, shared flag), emails, addresses with postal code, person ↔ company links with role, groups, VIP, birthday, custom fields, owner + related users, visibility.
- Duplicate check on every create (phone 100, national ID 100, email 90, similar name in the same city/company 60): UI blocks with "open existing" / "add anyway" (new permission `people.create_duplicate`), API/sync upsert returns the existing person, lower scores create merge candidates; nightly duplicate scan.
- Merge (one transaction): field choices, union of phones/emails/addresses/groups/company links, re-points registered children, merge hooks (club points), audit on both, redirect of the old URL.
- Finglish → Persian name conversion with the raw name kept and staff correction locked; placeholder person «سفارشات انبار دیجی‌کالا»; SMS opt-out lookup for every SMS path.
- Periodic follow-up rules (weekly … yearly, Jalali months) emitting events for Module 5.
- Customer 360 table refreshed by events and nightly.
- Shared import/export framework: XLSX/CSV, header-row detection, auto mapping by Persian/English names, last mapping remembered, dedupe key and on-match options, default owner and group, dry run identical to the real run, background run with progress, error file, undo per import; exports with columns and filter, 30-day files, audit + security event.
- Filter fields for person and company (Didar's list), global search providers, deactivation wizard registration.
- Frontend: people/companies list (tabs, search, group filter, advanced filter, saved views, columns, bulk actions, pagination), create/edit form with live duplicate warning, person and company profile pages, merge screen, duplicates queue, groups, import wizard, exports.
- Docs: `docs/DIDAR_FEATURES.md` (Didar parity reference); `docs/SPEC.md` updated.
- Tests: 18 new backend tests (108 total) and 3 new Playwright tests (5 total).

### Changed
- Audit diffs ignore `search_name`, `display_name_locked`, `import_job_id`; new audit verb «ادغام کرد».
- Filter-field, describe and saved-view endpoints refresh custom-field filters first.

## [0.1.0] — 2026-12-11 — Part 1: setup, identity, shared engines

### Added
- Project skeleton: Docker Compose (postgres, redis, minio, backend, worker, frontend), `.env.example`, `.gitignore`, Alembic migration `0001`.
- **Module 1 — identity:** users, system roles (مالک / مدیر / کاربر), 29 permissions with Persian labels, teams with weights, visibility groups with 4 levels per entity, `visible()` query filter with masked rows, argon2 passwords, 15-min JWT + rotating refresh tokens with reuse detection, login guard (IP allow-list, 3 failures → 15-min lock + security notification), deactivation wizard with transfer, last-owner protection, audit log with readable Persian diffs (monthly partitions, append-only trigger), security notifications, secrets redaction in logs.
- **Module 2 — shared engines:** filter engine (field registry, all comparators, nested and/or, Jalali-aware dates, joins, validation, Persian chips), saved views, custom fields (runtime validation, reorder, delete/restore, safe type change, filter registration), Persian normalisation and phone normalisation, global search framework with ranking, Jalali utilities and business-day maths with holidays, per-tenant sequences, transactional outbox + dispatcher with retry and dead letter, arq worker with cron jobs, notifications with tabs, important flag, channel preferences and live SSE.
- **Frontend:** Next.js RTL app with Vazirmatn, login, app shell (right sidebar, global search with `/`, notification bell + red important flag), settings pages: users (invite, deactivation wizard), roles, visibility groups, teams, security (IP list with "test my IP", notifications, sessions), audit log; filter-builder component.
- Tests: 90 backend tests (pytest) and 2 Playwright e2e tests.
- Demo seed (`python -m app.seed`) and `docs/demo.md`.
