# Faraz CRM — Build prompt (module specs)

این تب دو بخش دارد: اول **۱۲ پرامپت کوتاه، یکی برای هر بخش کار**، و بعد مشخصات کامل فنی (Part 0 تا Part 13) که ایجنت به آن مراجعه می‌کند.

## نحوه استفاده: بخش به بخش

1. این تب و تب اول (فهرست امکانات دیدار) را هر کدام جدا به Markdown اکسپورت کنید؛ تب اول در پروژه به نام docs\\DIDAR\_FEATURES.md ذخیره می‌شود (منوی سند) تا یک فایل `.md` داشته باشید.
2. در یک جلسه جدید Claude Code، پرامپت **بخش ۱** را بفرستید و فایل اکسپورت‌شده را ضمیمه کنید. ایجنت پوشه `C:\Users\OMEN\Desktop\Git\CRM` را می‌سازد و مشخصات را در `docs\SPEC.md` ذخیره می‌کند.
3. برای هر بخش بعدی فقط پرامپت همان بخش را بفرستید (بهتر است در جلسه جدید). ایجنت خودش بخش مربوط را از `docs\SPEC.md` می‌خواند.
4. هر بخش با گزارش تست، لیست کارهای انجام‌شده/نشده و دستورات git تمام می‌شود. تا تست‌های یک بخش سبز نشده، بخش بعد را شروع نکنید.
5. اگر وسط کار مشخصات را در این سند عوض کردید، دوباره اکسپورت بگیرید و به ایجنت بگویید `docs\SPEC.md` را با فایل جدید جایگزین کند.

### بخش ۱ — راه‌اندازی پروژه، کاربران و دسترسی‌ها، موتورهای مشترک

```text
PART 1 of 12 — Faraz CRM: project setup + Module 1 (identity) + Module 2 (shared engines)

The attached Markdown file is the full specification of Faraz CRM. Do this:
1. Create the project folder C:\Users\OMEN\Desktop\Git\CRM (create Desktop\Git if missing). ALL code, docs and config for this project go inside this folder and nowhere else.
2. Save the attached specification verbatim as C:\Users\OMEN\Desktop\Git\CRM\docs\SPEC.md. From now on SPEC.md is the source of truth.
3. Read SPEC.md Part 0 completely and follow its working rules, stack, repository layout and conventions.
4. Initialise git (branch main), .gitignore, .env.example, docker-compose.yml (postgres, redis, minio, backend, frontend, worker), backend (FastAPI) and frontend (Next.js, RTL, Vazirmatn) skeletons that start with one command.
5. Build Module 1 (identity, roles, teams, visibility, audit, security) and Module 2 (filter engine, custom fields, Persian search, Jalali utilities, sequences, outbox/jobs, notifications) exactly as SPEC.md describes, including all listed tests.
6. Create docs/PROGRESS.md with a checklist of Parts 1–12 and tick Part 1 when its tests pass.
Do not build anything from later modules. Finish with: test report, what is done / not done, DECISIONS.md and CHANGELOG.md updates, and the PowerShell git commands to commit (cd C:\Users\OMEN\Desktop\Git\CRM; git add .; git commit -m "..."; git push origin main). No Co-Authored-By or session lines in commit messages.
```

### بخش‌های ۲ تا ۱۲

برای هر بخش، فقط شماره و عنوان و ماژول‌ها فرق می‌کند؛ الگوی یکی است. هر بلوک را جدا کپی کنید.

```text
PART 2 of 12 — Module 3: people and companies, dedupe/merge, import/export

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 (rules) and Module 3 completely, and check docs/PROGRESS.md and DECISIONS.md for what earlier parts built. Implement Module 3 exactly as specified, reusing the Module 2 engines (filter, custom fields, search, sequences) instead of writing new ones. Write every listed test, run the whole test suite (earlier parts must stay green), seed demo data for this module, click through the new screens, tick Part 2 in PROGRESS.md, update CHANGELOG.md and DECISIONS.md. Do not start later modules. Finish with the test report, done / not done list, and the PowerShell git commands (cd C:\Users\OMEN\Desktop\Git\CRM; git add .; git commit -m "..."; git push origin main), without Co-Authored-By or session lines.
```

```text
PART 3 of 12 — Module 4: pipelines, stages, deals and cases (kanban, list, forecast, detail page, timeline)

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 4 completely, and check PROGRESS.md and DECISIONS.md. Implement Module 4 exactly as specified (one shared pipeline_items core for deals and cases, move_stage as the single path for stage changes, won/lost/reopen rules, forecast). Health flags may be stubbed until Part 4 but the columns must exist. Write all listed tests including the e2e path, keep earlier tests green, seed demo pipelines (سفارشات, سرنخ تازه, …), tick Part 3, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 4 of 12 — Module 5: activities, calendar, reminders, recurrence, periodic follow-up, health flags, My day

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 5 completely, and check PROGRESS.md and DECISIONS.md. Implement Module 5 exactly, including the overdue, stagnant, rotten and health-score algorithms (5.4–5.6) and the nightly recompute job; wire them into the Module 4 cards and filters and the Module 3 periodic follow-up. Write all listed tests, keep earlier tests green, seed the 13 activity types and demo activities, tick Part 4, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 5 of 12 — Module 6: products, inventory, proformas, invoices, payments, installments

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 6 completely, and check PROGRESS.md and DECISIONS.md. Implement Module 6 exactly (shared totals function tested for backend/frontend equality, discount approval, proforma versions and public accept page, stock reserve/deduct, payment status, payment reminder automation, RTL PDF). Write all listed tests, keep earlier tests green, seed product groups and demo products/documents, tick Part 5, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 6 of 12 — Module 7: SMS (own-SIM Android gateway + panel provider, templates, queue, batches with review, inbound rules)

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 7 completely, and check PROGRESS.md and DECISIONS.md. Implement Module 7 exactly: driver interface, Android gateway driver (Local first, then Cloud), one queue worker per line with spacing, offline-safe behaviour, stop-on-error, approval threshold, name review screen, inbound rules engine, opt-out. Use a fake driver in tests; never send real SMS from tests. Write all listed tests, keep earlier tests green, seed templates (incl. converted Didar templates), tick Part 6, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 7 of 12 — Module 9: automation engine, stage cadences, auto-assignment + Module 12.5 Telegram/Bale bots

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0, Module 9 and section 12.5 completely, and check PROGRESS.md and DECISIONS.md. Implement the automation engine (triggers, conditions, actions, waits, idempotent runs, loop guard, run log, visual builder with dry-run), stage cadences (seed the سفارشات cadence), auto-assignment (round-robin, weighted, least-open, attendance hook stubbed behind an interface), and the Telegram/Bale bot framework. Write all listed tests, keep earlier tests green, tick Part 7, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 8 of 12 — Module 10: order sync, Didar-compatible facade, migration from Didar

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 10 completely, and check PROGRESS.md and DECISIONS.md. Implement the adapter contract, the sync loop with idempotent external_ref, the failed-order and product-mapping queues, the outage alerts, the Telegram/Bale order messages, the /didar-compat facade, and the repeatable Didar importer with the verification report. Use recorded fixtures for every adapter; never call real marketplace APIs from tests. Ask me before running anything against production systems. Write all listed tests, keep earlier tests green, tick Part 8, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 9 of 12 — Module 8: customer club (باشگاه مشتریان) + member portal + WooCommerce coupons

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 8 completely, and check PROGRESS.md and DECISIONS.md. Implement the club exactly: enrollment, earn with tier and rule multipliers, pending → available job, FIFO redemption with row locks, wallet, expiry job, tiers with lock and one-level downgrade, coupons with validation and WooCommerce sync, referrals with anti-fraud, campaigns on the Module 9 engine, in-person purchase screen, member portal with OTP, dashboard and liability report, merge rule. Write all listed tests, keep earlier tests green, seed a demo program and members, tick Part 9, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 10 of 12 — Module 11: analytics dashboard, reports, goals, RFM, channel profitability

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 11 completely, and check PROGRESS.md and DECISIONS.md. Implement the facts tables, every metric exactly as defined in 11.2, the dashboard widgets, the report pages with axes, drill-down, print and export, the goals wizard with pace alerts, and nightly RFM. Build a hand-made fixture with known answers and test every metric against it. Keep earlier tests green, tick Part 10, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 11 of 12 — Module 12: web forms, surveys, ticketing + portal, warranty QR, AI assistant, public API and webhooks

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Module 12 completely (12.5 bots are already built in Part 7), and check PROGRESS.md and DECISIONS.md. Implement every remaining section of Module 12 exactly, with the AI assistant behind a provider interface and switched off by default. Write all listed tests, keep earlier tests green, write docs/API.md for integrators, tick Part 11, update CHANGELOG/DECISIONS. Finish with the test report, done / not done list and the PowerShell git commands, without Co-Authored-By or session lines.
```

```text
PART 12 of 12 — Hardening and go-live checklist

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and Part 13 completely, and check PROGRESS.md and DECISIONS.md. Do the UI/UX pass of 13.1 across all screens, a security review (OWASP top 10, secrets in logs, dependency audit), a load test with production-size data, a backup and restore drill, and write docs/ADMIN_GUIDE_FA.md (Persian), docs/RUNBOOK.md and docs/demo.md. Then go through the acceptance checklist 13.3 item by item and report each as pass/fail with evidence. Fix what fails. Tick Part 12. Finish with the final report and the PowerShell git commands, without Co-Authored-By or session lines.
```

---

# مشخصات کامل فنی (docs/SPEC.md)

Every module below states its purpose, data model, screens, the step-by-step build algorithm, business rules, edge cases and the tests that prove it is done. All code lives in `C:\Users\OMEN\Desktop\Git\CRM`.

## Part 0 — Role, context, working rules, stack

### 0.1 Your role and the product

You are a senior full-stack engineer, product designer and QA engineer in one. You will build **Faraz CRM**, a production-grade, Persian (RTL) CRM for **Farazhonar**, an Iranian handicrafts and corporate-gift company. It replaces **Didar CRM** (app.didar.me), which the team uses today. Farazhonar sells through its own WooCommerce site (farazhonar.com), Digikala (two stores plus the Digikala warehouse / FBD), Basalam, SnappShop (two accounts: «فرازهنر» ships from Tehran, «صنایع دستی خراطی» ships from Isfahan), Tapsishop, in-person sales and B2B corporate gift orders.

The CRM must (a) reach full parity with every Didar capability described in this prompt, (b) add the Farazhonar-specific modules (order sync, SIM-based SMS panel, customer club, cadences, B2B, warranty, bots), and (c) be easy for non-technical Persian-speaking staff.

### 0.2 Working rules (follow strictly)

1. Build in the phases of Part 13. Do not start a phase before the previous one passes its tests.
2. For each module: write the data model and migration first, then the service layer with unit tests for every rule in the module's "Business rules" list, then the API with integration tests, then the UI, then a Playwright e2e test for the main user path.
3. A feature is done only when its tests pass, the screen was clicked through in a browser, and a seeded demo scenario shows it working (the owner reviews features through demo data).
4. Never invent business rules silently. If this prompt is ambiguous, pick the simplest reasonable option, write it in `DECISIONS.md` with the reason, and continue.
5. Ask before anything destructive to real data (migrations that drop columns, mass deletes, re-running a sync against production).
6. End each phase with: test report, CHANGELOG entry, list of what is done / not done, known risks, and the git commands to commit it. Commit messages must not contain any `Co-Authored-By` or session trailer lines.
7. Secrets never appear in logs, errors, screenshots or commits. Redact tokens and API keys in every logger.

**Project folder (mandatory).** The project root is `C:\Users\OMEN\Desktop\Git\CRM`. Create it if it does not exist. Every file of this project — code, migrations, tests, Docker files, docs, seed data — lives inside this folder; never write project files anywhere else. This specification is stored there as `docs/SPEC.md`, and progress is tracked in `docs/PROGRESS.md` (one checkbox per part, Parts 1–12). Each part is done in its own session; at the start of every session read `docs/SPEC.md` Part 0, the module(s) of the current part, `docs/PROGRESS.md` and `DECISIONS.md`, and do not build modules of later parts.

**Didar reference.** `docs/DIDAR_FEATURES.md` (Persian) is the audited inventory of every Didar CRM screen, filter field, setting and business rule. Use it as the parity checklist: when a module in this spec is less detailed than that file about a Didar behaviour, implement the Didar behaviour too.

### 0.3 Technology stack

| Layer | Choice | Notes |
| --- | --- | --- |
| Frontend | Next.js (App Router, TypeScript), Tailwind, shadcn/ui | RTL by default (`dir="rtl"`), Vazirmatn font, Persian digits in UI |
| Data fetching | TanStack Query | optimistic updates for drag, done-checkbox, inline edits |
| Kanban | dnd-kit | virtualized columns |
| Charts | ECharts (or Recharts) | RTL labels, Persian digits |
| Dates | dayjs + jalaliday (or date-fns-jalali) | all pickers and displays are Jalali |
| Backend | FastAPI, Python 3.12, Pydantic v2 | async |
| ORM / migrations | SQLAlchemy 2 + Alembic |  |
| Database | PostgreSQL 16 | JSONB for custom fields, pg\_trgm + unaccent-style normalization for search |
| Cache / queue | Redis + arq (or Celery) | automations, SMS queue, imports, exports, nightly jobs |
| Files | S3-compatible storage (MinIO in dev) | attachments, exports, invoice PDFs |
| PDF | WeasyPrint (RTL-capable) | invoices, proformas, labels |
| Tests | pytest, httpx, Playwright, factory-boy |  |
| Deploy | Docker Compose (dev + prod), Caddy/Nginx with TLS | daily backups |

### 0.4 Repository layout

```text
CRM/   # C:\Users\OMEN\Desktop\Git\CRM
  backend/app/
    core/        # config, security, db session, tenancy, audit, jobs, events
    shared/      # filter engine, custom fields, search, jalali, sequences, phone utils
    modules/
      identity/  people/  pipelines/  deals/  activities/  products/
      billing/   sms/     club/       automation/  sync/  analytics/
      forms/     tickets/ integrations/ ai/
    api/v1/      # routers per module
    workers/     # arq tasks and cron jobs
  backend/tests/
  frontend/app/(app)/...  frontend/components/  frontend/lib/
  docs/  DECISIONS.md  CHANGELOG.md  docker-compose.yml  .env.example
```

Each module owns its models, schemas, services, router and tests. Modules talk to each other through service functions and **domain events**, never by importing another module's tables directly.

### 0.5 Global conventions

- **Tenancy:** every table has `tenant_id`; every query is filtered by it in one shared dependency. Farazhonar is the only tenant for now.
- **IDs:** UUID v7 primary keys; human numbers (deal #7464, person code 10145, invoice 102, proforma Q-23) come from per-tenant sequences (Module 2).
- **Time:** store UTC (`timestamptz`); display Asia/Tehran; all user-facing dates Jalali.
- **Money:** integer Rials (`bigint`), currency code per record, display with thousands separators and optional Toman toggle.
- **Soft delete:** `deleted_at`, `deleted_by`; a Trash screen per entity with restore; hard delete only by a nightly purge after 30 days.
- **Domain events:** every state change emits an event (`deal.created`, `deal.stage_changed`, `activity.completed`, `sms.received`, `club.points_earned`, …) written to an outbox table in the same transaction, then published to Redis. Automations, webhooks, notifications, audit and analytics all subscribe to these events.
- **Permissions:** checked in the service layer, and visibility enforced in the query layer (Module 1), never only in the UI.
- **Language:** all UI copy in natural Persian written for shop staff; no Finglish; English only in code.

## Module 1 — Identity: users, roles, teams, visibility, audit, security

**Purpose.** Decide who can log in, what each person may do (operational permissions), what each person may see (visibility), and record everything that happens (audit). Every later module depends on this one.

### 1.1 Data model

- `users`: id, tenant\_id, email (unique), mobile, full\_name, avatar, password\_hash (argon2), is\_active, role\_id, visibility\_group\_id, team\_ids (via `team_members`), personal code (sequential), last\_login\_at, telegram\_chat\_id, bale\_chat\_id, settings (JSONB: column choices, default pipeline, theme).
- `roles`: id, name, is\_system (Owner, Manager, User are seeded and cannot be deleted), permissions (array of permission keys).
- `permissions` (constant list in code, not a table): `people.import`, `people.export`, `sms.panel`, `deals.manage`, `cases.manage`, `activities.manage`, `people.manage`, `companies.manage`, `products.manage`, `forms.manage`, `assignment.manage`, `reports.view`, `deals.see_others_amount`, `visibility.change`, `hidden.see_titles`, `payments.approve`, `deals.mark_won`, `deals.mark_lost`, `proformas.manage`, `invoices.manage`, `bulk.edit`, `club.manage`, `club.adjust_points`, `automation.manage`, `settings.manage`, `audit.view`, `sync.manage`.
- `teams`: id, name, manager\_user\_id, description; `team_members` (team\_id, user\_id, weight for round-robin).
- `visibility_groups`: id, name, rules (JSONB per entity: `deal`, `case`, `person`, `company` → one of `owner_only`, `owner_and_group`, `owner_and_team`, `everyone`).
- `sessions`: id, user\_id, refresh\_token\_hash, ip, user\_agent, created\_at, last\_seen\_at, revoked\_at.
- `audit_logs`: id, tenant\_id, actor\_type (`user`, `api`, `automation`, `sync`, `system`), actor\_id, action (`create`, `update`, `delete`, `restore`, `login`, `login_failed`, `export`, `import`, `permission_change`, …), entity\_type, entity\_id, changes (JSONB list of `{field, label, old, new, old_display, new_display}`), ip, user\_agent, created\_at. Partition monthly.
- `security_settings`: ip\_allowlist (CIDR list, empty = off), notify\_on (list of event types), max\_failed\_logins (default 3).

### 1.2 Screens

1. Login (email + password, optional OTP to mobile), forgot password.
2. Settings → Users: table (name, email, role, code, last login, active toggle), invite user, **deactivate wizard**: before deactivating, show counts of open deals, cases, planned activities and people owned by the user and require a target user to transfer them to (or per-entity targets).
3. Settings → Roles ("دسترسی عملیاتی"): left list of roles, middle list of users in that role, right checklist of permissions with Persian labels and a one-line description each.
4. Settings → Visibility groups ("مجوز مشاهده"): group list, members, and a per-entity dropdown of the four visibility levels.
5. Settings → Teams: manager, members (with weight), description.
6. Settings → Security: IP allow-list editor with "test my current IP" button, security-notification checkboxes, active sessions list with revoke.
7. Settings → Audit log ("سوابق"): reverse-chronological timeline, filters (user, actor type, action, entity type, date range), each row shows a Persian sentence ("جواد ترک ترابی مرحله معامله «...» را از «مشتری جدید» به «ارسال» تغییر داد"), the readable field diff, the source badge (UI / API / اتوماسیون / همگام‌سازی) and a link to the record.

### 1.3 Build algorithm

1. Create the tables and seed the three system roles with sensible permission sets (Owner = all; Manager = all except `settings.manage`, `sync.manage`; User = manage own deals/cases/activities/people, sms.panel, reports.view off).
2. Implement auth: argon2 hashing, short-lived JWT access token (15 min) + rotating refresh token stored hashed in `sessions`; on refresh, rotate and revoke the old one; reuse of a revoked refresh token revokes the whole session family.
3. Implement the login guard:

```python
def login(email, password, ip):
    user = find_active_user(email)
    if security.ip_allowlist and not ip_in(ip, security.ip_allowlist):
        audit('login_failed', reason='ip_blocked'); raise Forbidden
    if not user or not verify(password, user.password_hash):
        n = incr_failed(email, window=15min)
        audit('login_failed')
        if n >= security.max_failed_logins:
            lock(email, 15min); notify_security('3_failed_logins', email, ip)
        raise InvalidCredentials
    reset_failed(email); create_session(user, ip); audit('login')
```

4. Implement `require(permission)` as a FastAPI dependency and a `can(user, permission)` helper used by services.
5. Implement **visibility as a query filter**, applied by a single function every list/get query passes through:

```python
def visible(query, user, entity):
    if user.role.is_owner or can(user, 'visibility.see_all'):
        return query
    level = user.visibility_group.rules[entity]
    cond = (Model.owner_id == user.id) | Model.related_user_ids.contains([user.id])
    if level == 'owner_and_group':
        cond |= Model.owner_id.in_(users_in_same_visibility_group(user))
    elif level == 'owner_and_team':
        cond |= Model.owner_id.in_(users_in_my_teams(user))  # managers also see their team
    elif level == 'everyone':
        return query
    return query.where(cond)
```

For users with `hidden.see_titles`, return hidden rows as masked rows (title only, no amount, no link).

6. Implement the audit writer as an SQLAlchemy `before_flush` hook: for every dirty object compare old vs new values field by field, convert both to display strings (resolve foreign keys to names, enums to Persian labels, lists to comma-joined names, attachments to file names — never the `repr` of a Python object), skip unchanged and technical fields, and insert one `audit_logs` row per object in the same transaction. The actor comes from a context variable set by the request (user / API token) or by the worker (automation / sync).
7. Security notifications: subscribe to `pipeline.deleted`, `stage.deleted`, `export.created`, `login.locked`, `role.changed`; send to owners in-app and via Telegram/Bale.
8. Deactivation wizard: in one transaction reassign owner\_id on all selected entities, reassign planned activities, write one audit row per entity type with the count, then set `is_active=false` and revoke sessions.

### 1.4 Edge cases

- The last Owner cannot be deactivated or demoted.
- A user who loses a permission mid-session is denied on the next request (permissions are read from DB/cache, not baked into the JWT).
- Changing a user's visibility group takes effect immediately for lists and for the global search.
- Audit rows are never editable or deletable from the UI or API.

### 1.5 Tests (minimum)

- Each visibility level returns exactly the expected rows for owner, group mate, team mate, manager, outsider.
- 3 wrong passwords lock the account and create a security notification; IP outside the allow-list is rejected.
- Deactivate wizard transfers every open item and leaves none orphaned.
- Updating a deal's stage, tags and attachments produces readable Persian diffs (no object reprs).

## Module 2 — Shared engines

**Purpose.** Build once the machinery every list, form and report reuses: the filter engine, custom fields, Persian-aware search, Jalali dates, human-readable sequences, background jobs, domain events and notifications. Getting these right first saves rewriting every module later.

### 2.1 Filter engine (the heart of lists, saved views, reports, automations, segments)

**Data.** A filter is JSON:

```json
{"op": "and", "items": [
  {"field": "deal.stage_id", "cmp": "in", "value": ["..."]},
  {"op": "or", "items": [
    {"field": "person.city", "cmp": "eq", "value": "اصفهان"},
    {"field": "deal.amount", "cmp": "gte", "value": 50000000}
  ]},
  {"field": "deal.last_activity_done_at", "cmp": "older_than_days", "value": 7}
]}
```

`saved_filters`: id, owner\_id, entity, name, filter JSON, columns, sort, shared (bool).

**Build algorithm.**

1. Write a **field registry**: for every entity, each filterable field has key, Persian label, type (`text`, `number`, `money`, `date`, `datetime`, `bool`, `enum`, `user`, `tags`, `relation`), SQL expression (column, join path, or computed subquery) and allowed comparators. Register computed fields too: `last_activity_done_at`, `last_activity_planned_at`, `next_activity_at`, `activities_count`, `activities_done_count`, `activities_planned_count`, `days_in_stage`, `age_days`, `inactive_days`, `is_stagnant`, `is_rotten`, `health_score`, club fields (`club.tier`, `club.points_balance`), RFM segment. Custom fields register themselves at runtime (2.2).
2. Comparators by type — text: `eq, neq, contains, not_contains, starts_with, ends_with, empty, not_empty`; number/money: `eq, neq, gt, gte, lt, lte, between, empty`; date: `on, before, after, between, today, yesterday, this_week, this_month, last_n_days, next_n_days, older_than_days, empty` (all Jalali-aware); enum/user/tags: `in, not_in, empty`; bool: `is`.
3. Compile recursively to SQLAlchemy: `and/or` nodes become `and_()/or_()`, leaves look up the registry, add the needed joins once (track joins in a set), and bind parameters (never string-format SQL). Validate every leaf against the registry and reject unknown fields.
4. Always wrap the compiled query with `visible()` from Module 1 and the tenant filter.
5. Expose the same JSON in: list endpoints (`?filter=`), saved views, report filters, automation conditions, SMS audience selection, club segments.
6. UI: a query-builder component ("افزودن شرط"), each condition rendered as a Persian sentence chip ("تاریخ ثبت معامله مساوی یا بعد از ۱۴۰۵/۰۹/۰۱"), and/or toggles between chips, groups for nested logic, field picker grouped by entity (معامله: / شخص: / شرکت: / فعالیت: / محصول: / باشگاه:).

**Tests.** Every comparator on every type; nested and/or; Jalali "this\_month" boundaries; unknown field rejected; visibility still applied.

### 2.2 Custom fields

**Data.** `custom_field_defs`: id, entity (`person`, `company`, `deal`, `case`, `product`, `activity`), key (slug, unique per entity, used by the API), label, type (`text`, `long_text`, `number`, `money`, `date`, `select`, `multi_select`, `user`, `phone`, `email`, `url`, `checkbox`, `file`), options, required, show\_in\_list, show\_in\_create\_form, order, pipeline\_ids (optional: only for some pipelines), deleted\_at. Values live in `custom` JSONB on each entity row, keyed by def id.

**Build algorithm.** 1) CRUD screen per entity with drag reorder and a "deleted fields" tab with restore. 2) A Pydantic validator built at runtime from the defs validates `custom` on every write (type, required, option membership). 3) A GIN index on `custom`; for heavily filtered fields create expression indexes on demand. 4) Register each def in the filter registry and in list columns. 5) Changing a field's type is allowed only if all existing values convert; otherwise block with a count of bad values.

### 2.3 Persian-aware search

1. `normalize_fa(text)`: Arabic ي→ی and ك→ک, remove diacritics and tatweel, unify ZWNJ/space variants, Persian and Arabic digits → ASCII, lowercase Latin, collapse spaces.
2. `normalize_phone(text)`: digits only after `normalize_fa`; `0098`/`+98`/`98` prefix → `0`; result like `09123456789`; store both normalized and as typed.
3. Each searchable entity keeps a generated `search_text` column (normalized title, names, phones, emails, codes, external refs) with a pg\_trgm GIN index.
4. Global search («دیداریاب» in Didar): one endpoint queries people, companies, deals, cases, products in parallel, ranks by (exact code/phone match first, then prefix, then trigram similarity), returns top 5 per type, respects visibility. Debounce 200 ms in UI; keyboard shortcut `/`.

### 2.4 Jalali dates and business calendar

A `jalali` utility (backend and frontend) for: conversion, month boundaries, week start Saturday, Persian month names, "n days ago" in Persian, Iranian official holidays table (seed yearly, editable in settings), `add_business_days()` skipping Fridays and holidays. All pickers are Jalali; API accepts and returns ISO UTC.

### 2.5 Sequences

`sequences` table (tenant\_id, key, prefix, next\_value). `next_number(key)` uses `UPDATE … SET next_value = next_value + 1 RETURNING` inside the business transaction. Keys: `deal` (start after Didar's last number, e.g. 7465), `case`, `person`, `company`, `invoice`, `proforma` (prefix `Q-`), `ticket`, `club_member`.

### 2.6 Jobs, events, outbox

1. Every service write that matters appends an `outbox_events` row (type, payload, entity, created\_at) in the same transaction.
2. A dispatcher worker reads unprocessed outbox rows in order, publishes them to subscribers (automation engine, webhooks, notifications, analytics counters, club engine), marks them processed; failures retry with exponential backoff and land in a dead-letter view.
3. Cron jobs (arq): nightly health flags (Module 5), RFM and club tiers (Modules 8, 11), points expiry, birthday SMS, export link cleanup, trash purge, backups check.

### 2.7 Notifications

`notifications`: user\_id, category (`assigned_to_me`, `mention`, `related`, `activity_note`, `system`, `security`), title, body, link, important (bool), read\_at. Delivery channels per user preference: in-app (WebSocket/SSE live), Telegram, Bale, email. Header bell with tabs (all, unread, assigned to me, comments & mentions, related to me, activities & notes, system, security), "mark all read", "mark as unread", and a red flag icon that opens only `important` items (mentions and assignments).

## Module 3 — People and companies

**Purpose.** One clean record per real customer, whatever channel they bought from, with everything about them on one page. Duplicates are the biggest data-quality risk here because the same person buys on Digikala, SnappShop and the website with differently typed names and numbers.

### 3.1 Data model

- `people`: id, auto\_code (sequence), manual\_code, first\_name, last\_name, display\_name (generated), job\_title, owner\_id, related\_user\_ids, vip (bool), birthday (date), gender (optional), source\_id, referrer\_person\_id, avatar, notes\_summary, custom (JSONB), search\_text, club\_member\_id (Module 8), rfm\_segment (Module 11), created\_by, timestamps, deleted\_at.
- `person_phones`: person\_id, kind (`mobile`, `phone`, `fax`, `whatsapp`), number\_raw, number\_norm (indexed), is\_primary, sms\_opt\_out (bool).
- `person_emails`: person\_id, email, is\_primary.
- `addresses`: owner\_type (`person`/`company`), owner\_id, title, province, city, county, address\_line, postal\_code, is\_default.
- `companies`: id, auto\_code, name, economic\_code, national\_id, registration\_no, industry, owner\_id, vip, phones/emails/addresses (same child tables), custom, search\_text.
- `person_company`: person\_id, company\_id, role/title, is\_primary.
- `person_groups` (گروه‌بندی: سفارشات اینترنتی, باشگاه مشتریان, بانک‌ها, پرسنل فرازهنر, دانشگاه, سفارشات حضوری, سفارشات سازمانی, صنعت فولاد, فرهنگ و هنر, گفتینو, نمایشگاه الکامپ) and `person_group_members`; same for companies.
- `followup_rules`: entity (person/company), entity\_id, period (`weekly`, `biweekly`, `monthly`, `quarterly`, `semiannual`, `yearly`), activity\_type\_id, owner\_id, next\_due\_at, active.
- `merge_candidates`: a\_id, b\_id, entity, score, reasons, status (`open`, `merged`, `dismissed`).

### 3.2 Screens

1. **List** with tabs اشخاص / شرکت‌ها: columns configurable (name, mobile, company, created, groups, owner, club tier, LTV, last purchase), advanced filter (Module 2), saved views, multi-select bulk actions (send SMS, add to group, change owner, add tag, enroll in club, export, delete).
2. **Profile page** (right column info, left column work area — same layout as Didar):
   - Header: avatar, name, owner (changeable), periodic follow-up selector (هفتگی … سالانه, غیرفعال), menu (pin, edit, send survey, merge, delete).
   - Contact block: each number with actions (call `tel:`, copy, send SMS, open WhatsApp `wa.me`, open Telegram), emails, fax, job title, manual code, auto code, owner, addresses with postal code.
   - Extra fields, open deals with amount, "all deals", open cases, "all cases", club card (tier, points, wallet, coupons — Module 8), customer 360 box (LTV, orders count, average order, last purchase, channels used, RFM segment).
   - Work area: composer (new activity / note), planned activities, history timeline with tabs (all, activities, notes, attachments, changes). Empty states with friendly Persian text («همه چیز در این پرونده مرتب است…»).
3. **Company page**: same plus linked people with roles and all their deals.
4. **Merge screen**: two records side by side, per-field radio to choose the surviving value, preview of moved children, confirm.
5. **Duplicates queue** (Settings → People): list of `merge_candidates` with score and reasons, merge or dismiss.

### 3.3 Build algorithm

1. Create/update person service: normalize phones (Module 2.3), validate custom fields, compute `search_text`, then run **duplicate check** before insert:

```python
def find_duplicates(p):
    hits = []
    for ph in p.phones:                        # strongest signal
        hits += people.where(phone_norm == ph.number_norm)        # score 100
    for em in p.emails:
        hits += people.where(lower(email) == lower(em))           # score 90
    if p.full_name:
        hits += people.where(similarity(search_name, norm(p.full_name)) > 0.6)
               .and_(same_city_or_company)                         # score 60
    return dedupe_and_rank(hits)
```

UI create: if a score-100 hit exists, block and offer "open existing" or "add as new anyway" (needs permission). API/sync create: if a score-100 hit exists, return and attach the existing person (upsert) instead of creating a new one. Lower scores create a `merge_candidates` row.

2. Nightly job scans recent people for candidates (phone, email, trigram name within the same city).
3. Merge algorithm (one transaction): pick the survivor; copy chosen field values; union phones, emails, addresses and groups (dedupe by normalized value); re-point every child (deals, cases, activities, notes, attachments, SMS, club ledger, tickets, invoices) from loser to survivor; merge club accounts by the Module 8 rule; write audit on both; soft-delete the loser with `merged_into_id`; redirect old URLs to the survivor.
4. Periodic follow-up: when set, create the first follow-up activity at `today + period`; whenever a contact-type activity (call, meeting, message) for this person is completed, set `next_due_at = done_at + period` and create the next follow-up activity; switching to «غیرفعال» cancels the planned follow-up.
5. Customer 360 numbers are read from a materialized table refreshed by events (`deal.won`, `invoice.paid`) and nightly, never computed on every page load.

### 3.4 Import and export (shared by all entities)

- **Import:** upload XLSX/CSV → detect header row → column mapping screen (auto-map by Persian/English header names, remember last mapping) → options (dedupe key: mobile / email / code; on match: skip, update empty fields only, overwrite; default owner; group to add) → **dry run** showing counts (new, updated, skipped, errors) and the first 50 rows → run as background job with progress bar → downloadable error file with the reason per row. Every imported row carries `import_job_id` so a whole import can be undone.
- **Export:** pick entity + current filter + columns → background job → XLSX file stored 30 days → listed in Settings → Export with date, type, count, user, download link; every export is audited and triggers a security notification if configured. Requires `people.export` (or entity equivalent).

### 3.5 Edge cases

- Same mobile on two genuinely different people (family phone): allow with explicit confirmation; flag the number as shared so sync does not auto-attach.
- Names typed in Finglish from marketplaces: keep `name_raw`, store a converted Persian `display_name`, and let staff correct it (the corrected name is reused by SMS templates).
- Marketplace orders without phone (e.g. Digikala FBD): attach to the placeholder person «سفارشات انبار دیجی‌کالا».
- SMS opt-out per number is respected by every SMS path, including the club.

### 3.6 Tests

Duplicate detection by each signal; upsert from API returns the existing person; merge moves every child type and sums club points; import dry-run equals real run; undo import removes only that job's rows; export respects visibility and permission.

## Module 4 — Pipelines, deals and cases

**Purpose.** Track every sales opportunity (deal) and every other process (case: leads, invoice settlement, warranty, support) as an item moving through stages of a pipeline, with health signals that show what needs attention today.

**Design decision.** Deals and cases share one core table `pipeline_items` with `kind` = `deal` | `case`. Money fields, products, payments and forecast apply only to deals. This avoids writing the kanban, list, filters, detail page and timeline twice.

### 4.1 Data model

- `pipelines`: id, kind (`deal`/`case`), name, order, use\_probability (bool), global\_rotten\_days (nullable), default\_owner\_rule, archived.
- `stages`: id, pipeline\_id, name, emoji, description, order, default\_probability (0–100), stagnant\_days (nullable = off), rotten\_days (nullable = off), is\_final (optional), cadence\_template\_id (Module 9).
- `pipeline_items`: id, kind, number (sequence per kind, e.g. #7464), title, pipeline\_id, stage\_id, status (`open`, `won`, `lost`, `closed` for cases), owner\_id, related\_user\_ids, person\_id, company\_id, source\_id, referrer\_person\_id, tags, description, custom, priority, external\_ref (unique, nullable), stage\_entered\_at, won\_at, lost\_at, closed\_at, lost\_reason\_id, lost\_note, probability, probability\_manual (bool), expected\_close\_date, amount, currency, payment\_status (`unpaid`, `partial`, `paid`), health flags (`has_next_activity`, `has_overdue`, `is_stagnant`, `is_rotten`, `health_score`, `last_activity_done_at`, `next_activity_at`), created\_by, timestamps, deleted\_at.
- `item_people`: item\_id, person\_id, role (e.g. تصمیم‌گیرنده, تحویل‌گیرنده) — "افراد درگیر در معامله".
- `item_links`: item\_id, linked\_item\_id (deal ↔ case links, e.g. a lead case that created a deal).
- `deal_lines`: item\_id, product\_id, title\_snapshot, qty, unit\_price, discount\_type, discount\_value, tax\_percent, line\_total.
- `stage_history`: item\_id, from\_stage\_id, to\_stage\_id, from\_pipeline\_id, to\_pipeline\_id, moved\_at, moved\_by, actor\_type.
- `lost_reasons`, `sources` (with cost per month), `tags` (name, color).
- `pins`: user\_id, entity\_type, entity\_id.

### 4.2 Screens

1. **Pipeline switcher** (dropdown with all pipelines of this kind, pencil icon per pipeline to edit, "ایجاد کاریز" at the bottom). Last used pipeline is remembered per user.
2. **Kanban (کاریز):** horizontal stage columns (arrow-shaped headers like Didar) showing stage emoji, name, count and total amount; first column has «افزودن سریع معامله» inline form (title, person search-or-create, amount). Card: colored tag bar, title, product count, person/company, amount, age («۵ روز پیش»), owner avatar, health icons (yellow triangle = no next activity, red circle = overdue activity, hourglass = stagnant, wilted icon = rotten), health score dot. Columns load 20 cards and lazy-load on scroll. Toolbar: view switch (کاریز / لیست / پیش‌بینی), «همه» vs «امروز و تاریخ گذشته» (only items with an activity due today or overdue), quick refresh, add deal, quick filter.
3. **Quick filter panel:** tabs «فیلترها» / «مسئول»; tag, without tag, source, created within (presets: 1 week … 6 months … custom), type (open / won / lost), checkboxes «معاملاتی که فعالیتی روی آن‌ها نیست», «نمایش معاملات فاسد شده», «راکد»; clear filter; link to advanced filter (opens list view with the query builder).
4. **List view:** summary bar (count and sum for open, lost, won, total — colored), page navigation, query-builder chips, configurable columns (status, title, tags, created, person, company, owner, pipeline, stage, amount, source, health, next activity), bulk actions (change stage/owner/tag, send SMS to persons, export, delete), "back to old list" not needed.
5. **Forecast view:** columns per Jalali month starting this month (navigate « / ‹ / امروز / › / »), each column header shows count, raw sum and weighted sum (scale icon); right drawer «معاملات باز بدون تاریخ احتمالی بستن» with count and sum and a «تعیین تاریخ برای تمام معاملات باز» bulk action; cards show a stage progress bar; dragging a card onto a month sets expected\_close\_date to the last day of that month (user can then edit). Guide button explains the view.
6. **Pipeline editor:** pipeline name, toggles «احتمال موفقیت معامله» and «شاخص فاسد کلی» (+ days), one column per stage with title, description, probability, «شاخص راکد» toggle + days, «شاخص فاسد» toggle + days, cadence link, delete stage; ⊕ between stages to insert; drag to reorder; save / cancel / delete pipeline. Each (i) icon opens a short Persian explanation.
7. **Item detail page:** see 4.4.

### 4.3 Build algorithm — stage moves

All stage changes (drag, stage bar click, API, automation) go through one service function:

```python
def move_stage(item, to_stage, actor):
    if item.status != 'open': raise Conflict('فقط موارد باز جابه‌جا می‌شوند')
    from_stage = item.stage
    if to_stage.id == from_stage.id: return item
    item.stage = to_stage
    item.pipeline = to_stage.pipeline               # cross-pipeline move allowed
    item.stage_entered_at = now()
    if item.pipeline.use_probability and not item.probability_manual_since_last_move():
        item.probability = to_stage.default_probability
    item.probability_manual = False
    add_stage_history(item, from_stage, to_stage, actor)
    recompute_health(item)                           # Module 5.6
    emit('item.stage_changed', item, from_stage, to_stage)   # cadences, automations, assignment, webhooks
    return item
```

The kanban drop is optimistic in the UI; on API error the card snaps back and a toast explains why. Moving into a stage whose `is_final` is set offers "موفق شد" right away.

### 4.4 Item detail page

- Header: title + number, «موفق شد» (green) and «ناموفق شد» (red) for deals or «بستن کارت» for cases, edit pencil, menu (pin, edit, duplicate «کپی معامله», move to another pipeline, convert case→deal, delete). Clickable stage bar under the title; current stage highlighted.
- Right column: info card (tags with +, probability with scale icon, expected close date with flag icon, amount + payment status badge + «N محصول (ویرایش)» opening the line-items editor, owner selector, description with "more"), linked person (with phone actions), linked company (or «+ وصل کردن یک شرکت»), custom fields («ایجاد فیلد جدید» shortcut for admins), payments («ایجاد یک پرداخت معادل مبلغ معامله», «ایجاد پرداخت چند مرحله‌ای» — Module 6), source and referrer, involved people (+), linked cases (+, «همه کارت‌ها»), club box for the person (tier, points this deal will earn), **نمایه فرصت**: created date, age in days, inactive days (red if ≥ rotten threshold), and on «مشاهده بیشتر» the time spent in each stage from `stage_history`.
- Left column: composer tabs (افزودن فعالیت جدید / افزودن یادداشت / ایجاد فاکتور یا پیش‌فاکتور), then «فعالیت‌های برنامه‌ریزی شده» (sorted by due), then «تاریخچه» with tabs همه / فعالیت‌ها / یادداشت‌ها / پیوست‌ها / سابقه (field changes from audit, stage moves, SMS sent, club events), «بزرگ‌تر ببین و فیلتر کن» (full-screen timeline with type/user/date filters), sort toggle, expand/collapse all.
- Each timeline item: avatar, title, creator, scheduled/done time in Jalali with relative time, done checkbox, «تعویق» menu (+1 hour, tomorrow 9:00, next Saturday, pick date), comment box with @mention autocomplete, emoji reactions (😊 🙁 👍 👎 🙏 ❤️), attachments with image preview.

### 4.5 Won / lost / close rules

```python
def mark_won(deal, actor):
    require(actor, 'deals.mark_won'); assert deal.status == 'open'
    deal.status, deal.won_at = 'won', now()
    planned = open_activities(deal)
    if planned: ask_ui_to_confirm_cancel_or_keep(planned)   # never silently delete
    emit('deal.won', deal)        # club points (Module 8), inventory deduction, analytics, automations

def mark_lost(deal, reason_id, note, actor):
    require(actor, 'deals.mark_lost'); assert reason_id is not None
    deal.status, deal.lost_at = 'lost', now()
    deal.lost_reason_id, deal.lost_note = reason_id, note
    emit('deal.lost', deal)

def reopen(deal, actor):
    deal.status = 'open'; deal.won_at = deal.lost_at = None   # history stays in audit + stage_history
    emit('deal.reopened', deal)   # club reverses points earned by this deal
```

Won and lost items leave the kanban (they remain in list view with status filter). Converting a lead case into a deal: create the deal in the chosen pipeline's first stage with the same person/company/owner/tags, link both items, move the case to its «معامله ایجاد شد» stage and close it.

### 4.6 Forecast algorithm

```python
for month in jalali_months(start, n=6):
    deals = open_deals(pipeline).where(expected_close in month)
    col.count  = len(deals)
    col.raw    = sum(d.amount for d in deals)
    col.weighted = sum(d.amount * d.probability / 100 for d in deals)
no_date = open_deals(pipeline).where(expected_close is None)
```

### 4.7 Edge cases

- Deleting a stage requires choosing a target stage for its items; deleting a pipeline requires moving or archiving its items and is a security event.
- Amount on a deal with line items is the sum of lines unless the user overrides it (show a warning icon when they differ).
- Concurrent edits: optimistic locking with `version` column; the second save gets "این مورد همین الان توسط کاربر دیگری تغییر کرد" with a reload.
- `external_ref` is unique; creating with an existing ref returns the existing item (idempotent sync).

### 4.8 Tests

Stage move writes history and resets probability correctly; won/lost/reopen transitions and permissions; lost requires reason; forecast sums and weighted sums; kanban "today & past" filter; stage deletion migrates items; idempotent create by external\_ref; e2e: create deal from quick-add, drag through three stages, mark won.

## Module 5 — Activities, calendar and health signals

**Purpose.** Activities are the to-do engine of the CRM: every call, SMS, shipment and meeting is an activity with a type, owner and time. The core discipline copied from Didar is **"every open item always has a next activity"**; the health signals make violations visible.

### 5.1 Data model

- `activity_types`: id, name, icon, color, default\_duration\_min, is\_contact (counts as contacting the customer for follow-up and rotten logic), auto\_sms\_template\_id (optional), active, show\_in\_form, order. Seed the 13 Farazhonar types: تماس جدید (5), تماس پیگیری (5), جلسه (120), ارسال کاتالوگ (10), ارسال پیام (5), ارسال پیش‌فاکتور (0), پیگیری واریزی (0), ارسال محصول (0), پیامک ۱ (0), پیامک ۲ (0), تماس بی‌پاسخ (5), پیامک ۳ (0), تماس رضایت (0).
- `activities`: id, type\_id, title, description, due\_date, due\_time (nullable = «ساعت مشخص نیست»), duration\_min, owner\_id, created\_by, done (bool), done\_at, done\_by, result (text), requires\_result (bool), outcome (optional enum per type, e.g. answered / no answer), person\_id, company\_id, item\_id, recurrence\_rule (RRULE string, Jalali-aware), recurrence\_parent\_id, cadence\_run\_id (Module 9), followup\_rule\_id (Module 3), source (`user`, `cadence`, `automation`, `sync`, `followup`, `payment`), timestamps, deleted\_at.
- `activity_reminders`: activity\_id, offset\_min, channel (`inapp`, `telegram`, `bale`, `sms_to_owner`), sent\_at.
- `canned_notes` (یادداشت‌های آماده): title, body, activity\_type\_id (optional).
- `notes`: id, body (rich text), hashtags, author, person/company/item links, pinned; `comments`: parent (activity or note), body, mentions, author; `reactions`: target, user, emoji; `attachments`: target, file key, name, size, mime.

### 5.2 Screens

1. **Activity form** (in the composer and as a modal): row of type icons (selected type fills the title), title, «این فعالیت انجام شده», «این فعالیت نیاز به توضیح دارد», Jalali date, time or «ساعت مشخص نیست», duration (default from type), «افزودن یادآور» (multiple), owner, «این فعالیت مرتبط است با» person / company / deal / case pickers, «می‌خواهم این فعالیت تکرار شود» (daily, weekly on days, monthly on day N, every N days, until date or count), description with canned notes and @mention. Beside the form, a **day calendar of the selected owner** (‹ date › navigation) shows existing activities so clashes are visible; the new activity appears as a draft block.
2. **Activities page:** views «لیست» and «تقویم» (day / week / month, Saturday-first, drag to reschedule, resize to change duration). Time tabs: «گذشته تا امروز», «تاریخ گذشته (N)», «امروز (N)», «فردا», «تا آخر هفته», «تاریخ دیگر»; type chips («همه فعالیت‌ها» + one per type with icon). Filter: owner, done / not done / all, «فعالیت‌های من» / «فعالیت‌های من به دیگران» / «همه». List columns: title with type icon, info (note/comment indicators), time, person, person mobile (click-to-call), company, deal, case, owner. Inline done checkbox; bulk reschedule, reassign, mark done.
3. **My day (کارهای امروز من)** — the default home page: overdue, today (timeline by hour), my open items with no next activity (one-click "schedule"), stagnant and rotten items I own, unread mentions, my goals progress (Module 11), club tasks (e.g. VIP birthdays today).

### 5.3 Build algorithm — completing an activity

```python
def complete(activity, actor, result=None, outcome=None):
    if activity.requires_result and not (result or '').strip():
        raise Validation('برای بستن این فعالیت نتیجه را بنویسید')
    activity.done, activity.done_at, activity.done_by = True, now(), actor
    activity.result, activity.outcome = result, outcome
    if activity.recurrence_rule:
        nxt = next_occurrence(activity)          # Jalali-aware RRULE, optional skip holidays
        if nxt: clone_for(activity, nxt)
    if activity.type.is_contact and activity.person_id:
        reschedule_followup(activity.person_id, activity.done_at)   # Module 3.3 step 4
    for item in linked_items(activity):
        recompute_health(item)
        if item.status == 'open' and not has_planned_activity(item):
            ui_prompt_next_activity(item)         # modal: «فعالیت بعدی را برنامه‌ریزی کنید»
    emit('activity.completed', activity)
```

**Postpone (تعویق):** shifts due date/time by the chosen amount, keeps a `postponed_count`, writes audit; three or more postpones show a small badge on the activity so managers see chronic delays.

**Reminders:** a worker runs every minute, selects reminders where `due_at - offset <= now` and not sent, delivers per channel, marks sent. Activities without time use 09:00 Tehran for reminder math.

### 5.4 Overdue rule

```python
def is_overdue(a, now):
    if a.done: return False
    if a.due_date < today(now): return True
    return a.due_date == today(now) and a.due_time is not None and a.due_time < now.time()
```

### 5.5 Stagnant and rotten (exact definitions)

```python
def flags(item, now):
    stage, pipe = item.stage, item.pipeline
    stagnant = stage.stagnant_days is not None and (now - item.stage_entered_at).days > stage.stagnant_days
    rotten_limit = stage.rotten_days if stage.rotten_days is not None else pipe.global_rotten_days
    last_touch = item.last_activity_done_at or item.created_at
    rotten = rotten_limit is not None and (now - last_touch).days > rotten_limit
    return stagnant, rotten
```

### 5.6 Health score and recompute

```python
def recompute_health(item, now=None):
    now = now or utcnow()
    item.has_next_activity = exists_planned_activity(item)
    item.has_overdue = any(is_overdue(a, now) for a in planned_activities(item))
    item.is_stagnant, item.is_rotten = flags(item, now)
    item.last_activity_done_at = max_done_at(item)
    item.next_activity_at = min_planned_due(item)
    score = 100
    score -= 30 if not item.has_next_activity else 0
    score -= 25 if item.has_overdue else 0
    score -= 20 if item.is_stagnant else 0
    score -= 25 if item.is_rotten else 0
    item.health_score = max(score, 0)     # green >= 70, amber 40-69, red < 40
```

Recompute on every activity create/complete/delete/reschedule and stage move, and in a nightly job for all open items (time passing alone changes stagnant, rotten and overdue).

### 5.7 Edge cases

- An activity linked to several items (person + deal + case) counts for all of them.
- Deleting the only planned activity immediately raises the "no next activity" warning.
- Recurring series edit: "this one" or "this and following".
- Owner deactivated: their planned activities move with the deactivation wizard (Module 1).
- Daylight saving is not used in Iran since 1401; still compute with zoneinfo `Asia/Tehran`.

### 5.8 Tests

Overdue boundaries (no-time activities are never overdue on their own day); stagnant/rotten with stage vs global thresholds; health score combinations; requires\_result blocks completion; recurrence produces the right Jalali dates (e.g. monthly on the 31st of Shahrivar → 30th of Mehr); periodic follow-up reschedules after a contact activity; reminder fires once.

## Module 6 — Products, inventory, invoices and payments

**Purpose.** Give deals real line items from the catalog (about 3,700 products in 19 groups today), know stock before promising, issue proformas and invoices with Farazhonar's legal details, and track payments and installments with automatic reminders.

### 6.1 Data model

- `product_groups`: id, name, parent\_id, order (seed: خاتم, پرداز, قاب, مسی, متفرقه, هنر پارچه, تخته, آیینه, مینا, فیروزه, ساعت, خوراکی, الماس تراش, قلم‌زنی, نقاشی, ملیله, اکسسوری, پک).
- `products`: id, code (unique), sku, title, description, group\_id, unit, price, cost\_price (for margin), tax\_percent, active, discount\_type (`percent`/`amount`), customer\_discount\_percent, image, marketplace\_codes (JSONB: digikala DKP, snappshop id, basalam id, woo id), club\_points\_multiplier (Module 8), custom, search\_text.
- `stock_levels`: product\_id, warehouse (`tehran`, `isfahan`, `digikala_fbd`), on\_hand, reserved, updated\_at, source (`woo`, `manual`, `import`).
- `stock_moves`: product\_id, warehouse, qty (+/-), reason (`deal_won`, `deal_reopened`, `adjustment`, `sync`), ref, at, by.
- `quotes` (پیش‌فاکتور) and `invoices` (فاکتور): id, number (`Q-23` / `102`), item\_id, person\_id, company\_id, version (proformas only), status (quote: `draft`, `sent`, `viewed`, `accepted`, `rejected`, `expired`; invoice: `draft`, `issued`, `partially_paid`, `paid`, `void`), issue\_date, valid\_until, lines (snapshot), subtotal, discount\_total, tax\_total, shipping, total, currency, exchange\_rate, notes, terms, public\_token (for online link), approved\_by (when discount above threshold), pdf\_key.
- `payments`: id, item\_id, invoice\_id, installment\_no, amount, due\_date, paid\_at, method (`cash`, `card_to_card`, `pos`, `gateway`, `cheque`, `marketplace`), reference, cheque\_no, cheque\_date, status (`scheduled`, `paid`, `overdue`, `bounced`, `cancelled`), approved\_by (permission `payments.approve`), gateway\_txn.
- `billing_settings`: seller legal name, economic code, national ID, postal code, province/city/county, address, phone, fax, logo, stamp/signature image, default tax %, invoice template (HTML with placeholders), multi-currency on/off, discount approval threshold %, payment reminder rules (below).

### 6.2 Screens

1. **Products** (Settings or "برنامه‌ها و ابزارها" → محصولات): left group tree with counts, search across all products, table (title + description, code, unit, price, stock per warehouse, active toggle, group, actions), add product, add group, bulk import, bulk price update by percent per group.
2. **Line-items editor** on a deal: product search (by code, title, marketplace code), qty, unit price (defaults from product, editable if permitted), discount, tax, live totals, stock badge (green / amber reserved / red short).
3. **Proforma / invoice editor:** opens from the deal composer («ایجاد فاکتور» / «ایجاد پیش‌فاکتور»), lines pre-filled from the deal, buyer info from person/company, preview of the printed layout (RTL A4/A5), actions: save draft, send by SMS link, download PDF, create new version, convert proforma → invoice.
4. **Financial documents list (صورت‌های مالی):** tabs «فاکتور / پیش‌فاکتور» and «پرداخت‌ها»; counters همه (N) / فاکتور (N) / پیش‌فاکتور (N); search by customer name; financial filter (date, status, amount range, owner); each row: code, date, creator, deal, amount, payment status, view link.
5. **Payments panel on a deal:** «ایجاد یک پرداخت معادل مبلغ معامله» or «ایجاد پرداخت چند مرحله‌ای» (wizard: number of installments, first due date, interval, equal or custom amounts, optional down payment), each installment row with status, mark paid (needs approval permission or goes to approval queue).
6. **Public proforma page** (no login, tokenized URL): Farazhonar branding, lines, totals, validity, "تأیید و قبول پیش‌فاکتور" button (records name + mobile OTP), optional "پرداخت آنلاین" when a gateway is connected.
7. **Settings → Billing / Payments:** legal info, template editor with live preview, multi-currency and rates, gateway connection (pluggable driver; ship a mock gateway and a Zarinpal/IDPay-style driver interface), payment automation rules.

### 6.3 Build algorithm

1. **Totals** (same function in backend and frontend, tested for equality):

```python
def line_total(l):
    gross = l.qty * l.unit_price
    disc = gross * l.discount_value / 100 if l.discount_type == 'percent' else l.discount_value
    net = max(gross - disc, 0)
    tax = round(net * l.tax_percent / 100)
    return net, tax

def doc_totals(lines, shipping=0, doc_discount=0):
    nets, taxes = zip(*(line_total(l) for l in lines)) if lines else ((0,), (0,))
    subtotal = sum(nets)
    total = subtotal - doc_discount + sum(taxes) + shipping
    return subtotal, sum(taxes), total     # all integers in Rials
```

2. **Discount approval:** if any line discount or the document discount exceeds `billing_settings.discount_approval_threshold`, the document is saved as `pending_approval`, a notification goes to managers, and it cannot be sent or printed until approved (approval stamps `approved_by`).
3. **Proforma versions:** "new version" copies the proforma to `version + 1`, marks the old one `superseded`; the public link always shows the latest version.
4. **Accepting a proforma** (public page or staff): set status `accepted`, mark the deal won (Module 4.5) if the setting "accept = won" is on, create the invoice from the accepted version, create the payment schedule if one was attached, notify the owner.
5. **Inventory:** on `deal.won` for each line create `stock_moves(-qty)` from the deal's warehouse (default by source: SnappShop «صنایع دستی خراطی» → isfahan, otherwise tehran; Digikala FBD → digikala\_fbd); on reopen, reverse. While a deal is open, its lines are `reserved`. Warn (do not block) when won qty > on\_hand. A sync job pulls stock from WooCommerce every 15 minutes when connected.
6. **Payment status of a deal** = `paid` if paid sum ≥ deal amount, `partial` if > 0, else `unpaid`; recomputed on every payment change.
7. **Payment automation** (nightly + on create): for each scheduled installment, if `due_date - N days` (N and unit from settings: days or weeks) is today, create an activity of type «پیگیری واریزی» for the deal owner or the chosen user, and if enabled send the customer the reminder SMS template; mark the installment `overdue` the day after due if unpaid and notify the owner.
8. **PDF:** render the HTML template with WeasyPrint, Persian digits, Jalali dates, amounts in words (عدد به حروف), store in S3, cache until the document changes.

### 6.4 Edge cases

- Product price changes never alter existing deals or documents (lines are snapshots).
- Deleting a product used on deals only deactivates it.
- Void invoice keeps its number (numbers are never reused).
- Exchange rate is frozen on the document at issue time.
- Marketplace orders already paid on the marketplace get a payment with method `marketplace` automatically (Module 10).

### 6.5 Tests

Totals equality backend vs frontend; discount approval gate; proforma accept creates invoice and won deal; stock reserve/deduct/reverse; payment status transitions; reminder activity created exactly N days before due; PDF renders RTL with correct numbers.

## Module 7 — SMS

**Purpose.** Send and receive SMS from inside the CRM through two kinds of lines: (1) Farazhonar's **own SIM card** in an Android phone running an SMS-gateway app (customers see the company's real number), and (2) a bulk SMS panel provider (e.g. Modir Payamak lines like 3000505). Every message is logged on the person's timeline. Sending is safe: queued, rate-limited, offline-tolerant and approval-gated for bulk.

### 7.1 Data model

- `sms_lines`: id, name, number, driver (`android_gateway`, `panel_modirpayamak`, `panel_generic`), config (encrypted JSONB: local\_url, cloud\_url, cloud device id, api key, username, sender number), send\_interval\_sec (default 60 for SIM), daily\_limit, is\_default, receives\_inbound (bool), active.
- `sms_templates`: id, title, kind (`birthday`, `canned_reply`, `stage_message`, `club`, `payment_reminder`, `otp`, `internal`), body with placeholders, line\_id (optional), active.
- `sms_messages`: id, direction (`out`, `in`), line\_id, to/from number, person\_id, item\_id, template\_id, body\_rendered, status (`draft`, `pending_review`, `queued`, `sending`, `sent`, `delivered`, `failed`, `cancelled`, `received`), batch\_id, scheduled\_at, sent\_at, delivered\_at, error, attempts, provider\_message\_id, created\_by, read\_at (inbound).
- `sms_batches`: id, name, line\_id, audience filter (Module 2 JSON) or explicit list, total, status (`draft`, `awaiting_approval`, `approved`, `sending`, `paused`, `done`, `stopped_on_error`), requested\_by, approved\_by, review\_required (bool).
- `sms_inbound_rules`: id, title, active, line\_ids (or all), match\_kind (`equals`, `starts_with`, `ends_with`, `contains`, `not_contains`, `any`), match\_text, sender\_prefixes (e.g. 912, 913), sender\_must\_be\_contact (bool), sender\_group\_ids, actions (JSONB list: `add_sender_as_person{group_id}`, `auto_reply{template_id}`, `forward{numbers}`, `call_url{url, method}`, `extract_email_to_profile`, `create_case{pipeline_id}`, `club_join`), order.
- `sms_settings`: bulk\_approval\_threshold (N recipients), quiet hours (e.g. 22:00–08:00 no marketing SMS), reviewers (users allowed to review names), report recipients.

### 7.2 Placeholders

`{{person.first_name}}`, `{{person.last_name}}`, `{{person.display_name}}`, `{{deal.number}}`, `{{deal.title}}`, `{{deal.amount}}`, `{{shipment.tracking_code}}`, `{{shipment.carrier}}`, `{{order.platform}}`, `{{club.points}}`, `{{club.tier}}`, `{{coupon.code}}`, `{{coupon.expires_at}}`, `{{invoice.link}}`, `{{installment.amount}}`, `{{installment.due_date}}`, `{{company.name}}`, `{{user.name}}`. Also accept Didar-style `[*contact.FirstName*]` on import of old templates and convert them. Rendering shows a live preview, the character count, and the number of SMS parts (Persian UCS-2: 70 chars single, 67 per part).

### 7.3 Screens

1. **SMS inbox (پیامک‌ها):** left menu ورودی / ارسال‌شده / زمان‌بندی‌شده / دسته‌ها (batches) / در انتظار بازبینی; line selector; همه / خوانده‌نشده; table (sender, receiver name/number, text, date); click a row → conversation thread with that number and a reply box.
2. **Send dialog** (from header quick-add, person page, any list's bulk action): line, recipients (people, groups, or current filter), template or free text, schedule (now / Jalali date-time), preview for the first 3 recipients, estimated cost/parts, and "ارسال" or "ارسال برای تأیید" when over the threshold.
3. **Batch review screen** (public relations): table of queued messages with editable **name** column (the converted Persian name; fixing it updates the person's `display_name` too), remove-row, "ارسال همه" button, live progress (sent / failed / remaining), pause/resume.
4. **Settings → SMS:** شماره‌های پیامک (lines with "test connection"), پیامک‌های آماده, قوانین پیامک (inbound rules builder mirroring Didar's form), قوانین ارسال گروهی (threshold + approvers), quiet hours.

### 7.4 Build algorithm — drivers

```python
class SmsDriver(Protocol):
    async def send(self, to: str, text: str) -> SendResult      # ok, provider_id, retryable, error
    async def status(self, provider_id: str) -> DeliveryStatus
    async def health(self) -> bool

class AndroidGatewayDriver:
    async def send(self, to, text):
        for route in (self.cfg.local_url, self.cfg.cloud_url):   # office Wi-Fi first, then internet
            if not route: continue
            try:
                r = await http.post(route + '/message', json={'phoneNumbers': [to], 'message': text}, timeout=15)
                if r.ok: return SendResult(ok=True, provider_id=r.json()['id'])
            except NetworkError:
                continue
        return SendResult(ok=False, retryable=True, error='gateway_unreachable')
```

The local IP of the phone can change (DHCP): the line settings page has a field to update it, and the Telegram/Bale bot can ask the responsible person for the current IP before a batch (see 7.5).

### 7.5 Build algorithm — the queue (one sender per line)

```python
async def line_worker(line):
    while True:
        msg = next_queued(line, respecting=['scheduled_at <= now', 'not quiet hours for marketing'])
        if not msg: await sleep(5); continue
        if not await internet_up():            # offline: wait, do NOT burn attempts
            await sleep(30); continue
        res = await driver(line).send(msg.to, msg.body_rendered)
        if res.ok:
            mark_sent(msg, res.provider_id); log_on_timeline(msg)
        else:
            msg.attempts += 1; msg.error = res.error
            if msg.batch and msg.batch.stop_on_error:
                pause_batch(msg.batch, reason=res.error)   # remaining stay queued
                notify(report_recipients, f'ارسال متوقف شد: {res.error}')
            elif not res.retryable or msg.attempts >= 3:
                mark_failed(msg)
        await sleep(line.send_interval_sec)        # e.g. one message per minute for the SIM line
```

Batches never start by themselves: a batch moves `draft → awaiting_approval (if over threshold) → approved → sending` only when an authorized user presses send in the web panel or on the Telegram/Bale bot button (visible only to configured people). When a batch finishes, a report (sent / failed / remaining with reasons) goes to the report recipients. Orders whose SMS failed earlier are never re-sent automatically.

### 7.6 Build algorithm — inbound

1. Gateway webhook or panel polling delivers inbound messages → normalize sender → link to person by phone → store `direction='in'`.
2. Evaluate active rules in order; a rule matches if line, text comparator, prefix, contact and group conditions all hold; run its actions in order; log each action result on the message.
3. Notify the person's owner (or a default inbox owner) in-app.

### 7.7 Edge cases

Opt-out keywords («لغو», «11») set `sms_opt_out` and suppress marketing (transactional messages such as shipping still go); duplicate prevention: the same template to the same number for the same item is not queued twice; message longer than 6 parts needs confirmation; invalid numbers are rejected at queue time with the reason.

### 7.8 Tests

Placeholder rendering incl. missing values; part counting; offline loop does not increment attempts; stop-on-error pauses and keeps the rest; threshold triggers approval; inbound rule matching for each comparator and every action; opt-out respected.

## Module 8 — Customer club (باشگاه مشتریان)

**Purpose.** Turn one-time buyers from every channel (website, marketplaces, in-person shop, corporate) into repeat customers. The club gives members points for purchases and actions, tiers with growing benefits, coupons and wallet credit they can spend on farazhonar.com or in the shop, a referral program, and automatic campaigns (birthday, win-back, occasions). Staff see each member's club status on the person page; members see theirs in a mobile portal. Didar has no real loyalty module, so this is designed from scratch on top of the CRM's people, deals, SMS and automation engines.

### 8.1 Concepts and default configuration (all editable in settings)

| Concept | Default for Farazhonar |
| --- | --- |
| Membership | Automatic on first won deal with a known mobile, or opt-in (web form, SMS keyword «عضویت», staff) |
| Member number | Sequence `club_member`, shown as `FH-100001` |
| Earn rate | 1 point per 10,000 Rials (1,000 Toman) of paid net amount, excluding shipping and tax |
| Tiers (rolling 12-month paid spend) | برنزی 0+, نقره‌ای 20M Toman+, طلایی 60M+, الماس 150M+ |
| Tier earn multiplier | ×1.0 / ×1.25 / ×1.5 / ×2.0 |
| Tier benefits | silver: free gift wrapping; gold: + 5% permanent discount, early access; diamond: + 10%, dedicated account manager, free shipping |
| Pending period | points stay pending 14 days after delivery (return window), then become available |
| Redemption value | 1 point = 100 Toman; minimum redeem 500 points; max 30% of an order paid with points |
| Expiry | points expire 12 months after they become available (FIFO) |
| Bonus actions | join +200, complete profile +100, birthday month +300, first purchase ×2, review/feedback +50, referral +500 to both after the friend's first paid order |
| Coupons | single-use unique codes, min order, expiry, channel limits, optional product-group limits |

### 8.2 Data model

- `club_programs`: id, name, active, earn\_rate (Rials per point), rounding (`floor`), pending\_days, expiry\_months, point\_value\_rials, min\_redeem\_points, max\_redeem\_percent, channels\_enabled (website, in\_person, digikala, snappshop, basalam, tapsishop, b2b), settings JSONB.
- `club_tiers`: id, program\_id, name, order, min\_spend\_rials, multiplier, benefits (JSONB: discount\_percent, free\_shipping, gift\_wrap, early\_access, manager), color, icon.
- `club_members`: id, person\_id (unique), member\_no, program\_id, tier\_id, status (`active`, `suspended`, `left`), joined\_at, joined\_via (`auto`, `web`, `sms`, `staff`, `portal`, `import`), referral\_code (unique, short), referred\_by\_member\_id, spend\_12m (cached), points\_available, points\_pending, wallet\_balance (cached — the ledgers are the truth), tier\_locked\_until, marketing\_opt\_in, last\_activity\_at.
- `club_points_ledger` (append-only, never updated except `status`): id, member\_id, type (`earn`, `bonus`, `redeem`, `expire`, `reverse`, `adjust`, `transfer_in`, `transfer_out`), points (+/-), status (`pending`, `available`, `consumed`, `expired`, `cancelled`), available\_at, expires\_at, remaining (for FIFO consumption of earn rows), source\_type (`deal`, `invoice`, `action`, `campaign`, `staff`, `merge`, `redeem`), source\_id, rule\_id, note, created\_by, created\_at. Unique index on (member\_id, source\_type, source\_id, type) for idempotency.
- `club_wallet_ledger`: id, member\_id, amount\_rials (+/-), type (`credit_from_points`, `gift_card`, `refund`, `spend`, `adjust`, `expire`), ref, expires\_at, created\_by, created\_at.
- `club_earn_rules`: id, program\_id, name, trigger (`purchase`, `join`, `profile_complete`, `birthday`, `review`, `referral_referrer`, `referral_referee`, `first_purchase`, `custom_event`), conditions (filter JSON: channel, product group, min amount, tier, date range), points\_fixed, multiplier, max\_per\_member, active, priority.
- `coupons`: id, code (unique, e.g. `FH-7KQ2-9M`), kind (`percent`, `amount`, `free_shipping`, `gift_product`), value, min\_order\_rials, max\_discount\_rials, member\_id (null = generic), campaign\_id, channels, product\_group\_ids, starts\_at, expires\_at, usage\_limit, used\_count, status, woo\_coupon\_id (when pushed to the website), created\_from (`redeem`, `campaign`, `staff`, `birthday`, `referral`, `in_person_thanks`).
- `coupon_redemptions`: coupon\_id, member\_id, deal\_id, order\_ref, channel, discount\_rials, at.
- `club_campaigns`: id, name, audience filter (Module 2 JSON over people + club + RFM fields), reward (points / coupon template / wallet credit), message template\_id, channel (SMS, Telegram/Bale), schedule (once / recurring), status, stats (sent, redeemed, revenue).
- `referrals`: id, referrer\_member\_id, referee\_person\_id, code\_used, status (`pending`, `qualified`, `rewarded`, `rejected`), reason, qualified\_deal\_id.

### 8.3 Screens

1. **Club dashboard (باشگاه مشتریان):** KPI cards — active members, new members this month, members' share of revenue, repeat-purchase rate (members vs non-members), points issued / redeemed / expired this period, outstanding points liability in Toman, coupon redemption rate; charts: members by tier, monthly joins, revenue members vs non-members; tables: top members by 12-month spend, campaigns performance.
2. **Members list:** all person-list features plus columns member no., tier, points available/pending, wallet, 12-month spend, last purchase, joined via; bulk: send campaign SMS, add bonus points (permission `club.adjust_points`), issue coupon.
3. **Member card on the person page:** tier badge, progress bar to next tier («۸ میلیون تومان تا طلایی»), points (available / pending / expiring in 30 days), wallet, active coupons, referral code + link, history tab (ledger in readable Persian), actions: redeem for customer, adjust points (reason required), issue coupon, send club status SMS.
4. **In-person purchase screen (ثبت خرید حضوری):** for the shop counter on a tablet — type mobile → find or create person (name, mobile, birthday) → add products or just an amount → apply coupon / pay part with points (OTP to customer's mobile to confirm redemption) → save: creates a won deal in pipeline «باشگاه حضوری», earns pending points, sends the thank-you SMS with a 5%/10-day coupon.
5. **Settings → Club:** program parameters, tiers editor, earn rules, coupon templates, campaign templates, portal branding, terms text.
6. **Member portal** (public, mobile-first, `club.farazhonar.com` or `/club`): login with mobile + OTP; screens: my card (member no., QR of member no. for the shop), tier and progress, points and expiry, wallet, my coupons (copy code), purchase history across channels, referral link with share buttons, profile (name, birthday, city, marketing opt-in), club rules. No CRM data beyond the member's own.

### 8.4 Build algorithm — enrollment

```python
def ensure_member(person, via):
    if person.club_member: return person.club_member
    if not person.primary_mobile: return None             # masked marketplace buyers cannot join automatically
    m = ClubMember(person=person, member_no=next_number('club_member'), joined_via=via,
                   tier=lowest_tier(), referral_code=new_short_code())
    apply_rule('join', m)                                 # +200 bonus as pending->available immediately
    if profile_complete(person): apply_rule('profile_complete', m)
    send_template('club_welcome', person)                 # respects opt-out
    emit('club.member_joined', m)
    return m
```

Auto enrollment is called from `deal.won` when the program has the deal's channel enabled.

### 8.5 Build algorithm — earning points from a purchase

```python
def on_deal_won(deal):
    m = ensure_member(deal.person, via='auto')
    if not m or deal.channel not in program.channels_enabled: return
    base_amount = paid_net_amount(deal)                    # lines net of discounts, minus shipping and tax
    if base_amount <= 0: return                            # unpaid deals earn when paid (on payment event)
    points = floor(base_amount / program.earn_rate)
    mult = m.tier.multiplier
    for rule in matching_rules('purchase', deal, m):       # product-group or channel multipliers, highest wins
        mult = max(mult, rule.multiplier)
    if is_first_paid_purchase(m): mult *= rule_value('first_purchase', default=2)
    points = floor(points * mult)
    ledger_add(m, type='earn', points=points, status='pending',
               available_at=delivery_date(deal) + days(program.pending_days),
               source=('deal', deal.id))                   # unique index makes this idempotent
    qualify_referral_if_any(m, deal)
    update_spend_and_tier(m)
```

A nightly job turns `pending` rows whose `available_at <= now` into `available`, sets `expires_at = available_at + expiry_months`, `remaining = points`, and SMSes the member «امتیاز شما قابل استفاده شد» (batched, daily digest, respecting quiet hours).

**Returns / reopen / lost after won:** `reverse` entries cancel the deal's pending points; if they were already available, deduct from the balance (FIFO), and if the balance would go negative record a negative balance that future earnings repay first.

### 8.6 Build algorithm — redeeming (FIFO) and wallet

```python
def redeem(m, points, purpose, order_total=None, actor=None, otp=None):
    assert points >= program.min_redeem_points
    assert points <= m.points_available
    if order_total: assert points * program.point_value_rials <= order_total * program.max_redeem_percent / 100
    if actor_is_staff(actor): verify_otp(m.person.primary_mobile, otp)   # customer must consent
    left = points
    for row in earn_rows_available(m).order_by('expires_at', 'created_at'):   # oldest first
        take = min(row.remaining, left)
        row.remaining -= take; left -= take
        if row.remaining == 0: row.status = 'consumed'
        if left == 0: break
    ledger_add(m, type='redeem', points=-points, status='available', source=('redeem', purpose.id))
    if purpose.kind == 'coupon':  return issue_coupon(m, amount=points * program.point_value_rials, kind='amount', expires_in=days(30))
    if purpose.kind == 'wallet':  return wallet_add(m, points * program.point_value_rials, type='credit_from_points')
```

All balance changes run in one DB transaction with `SELECT … FOR UPDATE` on the member row to prevent double-spending. Cached balances (`points_available`, `points_pending`, `wallet_balance`) are recomputed from the ledgers after each change and verified nightly; any mismatch raises an alert.

### 8.7 Build algorithm — expiry

Daily at 02:00: for each available earn row with `expires_at <= today` and `remaining > 0`, write an `expire` entry of `-remaining`, set `remaining = 0`, `status = 'expired'`. 30 and 7 days before expiry, send a reminder SMS: «{{club.points}} امتیاز شما در تاریخ … منقضی می‌شود».

### 8.8 Build algorithm — tiers

```python
def update_spend_and_tier(m, today=None):
    m.spend_12m = sum_paid_net(m.person, since=today - 365 days)   # all channels, won deals only
    target = highest_tier_with(min_spend <= m.spend_12m)
    if target.order > m.tier.order:                     # upgrade immediately
        m.tier, m.tier_locked_until = target, today + 365 days
        notify_member('tier_up', m); emit('club.tier_changed', m)
    elif target.order < m.tier.order and today >= m.tier_locked_until:
        m.tier = one_level_down(m.tier)                 # downgrade at most one level per review, after the lock
        m.tier_locked_until = today + 90 days
        notify_member('tier_down', m)
```

Run on every won/reversed deal and in a nightly job for everyone (time passing removes old spend).

### 8.9 Coupons and the website

1. Code generator: 8 characters from an unambiguous alphabet (no 0/O/1/I), prefix `FH-`, unique index, retry on collision.
2. Validation function used by the CRM, the in-person screen and the website: active, not expired, within usage limit, member matches (if personal), channel allowed, order meets minimum, product groups match; returns the discount amount (capped by `max_discount_rials`).
3. **WooCommerce sync:** when a coupon usable on the website is issued, create the same coupon in WooCommerce via REST (`/wc/v3/coupons`, `usage_limit=1`, `email_restrictions` if the member has an email, expiry) and store `woo_coupon_id`; when an order synced from the website (Module 10) contains a coupon code, record a `coupon_redemptions` row and mark it used. Marketplaces cannot accept our coupons: their orders only earn points.
4. Birthday coupon: nightly, for members whose birthday (Jalali) is in 7 days, issue a birthday coupon valid for 30 days and send the birthday template (existing Didar template text is reused).
5. In-person thank-you coupon: after an in-person purchase, issue «۵٪ تا ۱۰ روز» coupon (configurable) and SMS it.

### 8.10 Referral program

1. Each member has `referral_code`; the portal shares `https://farazhonar.com/?ref=CODE` and the code can be typed in the in-person screen or the website checkout (Woo plugin field or coupon-style code).
2. When a new person's first won and paid deal carries a referral code: check anti-fraud (referee is not already a person with a previous order, not the same mobile, address or device as the referrer, referrer limit per month) → status `qualified` → after the pending period, give +500 to both (`referral_referrer`, `referral_referee`) and notify both.
3. Rejected referrals store the reason; staff can override with permission.

### 8.11 Campaigns and automations (use the Module 9 engine)

Seed these campaign templates:

- **Welcome series:** join → welcome SMS (day 0) → "how to use your points" (day 3).
- **Win-back:** RFM segment «در خطر ریزش» or «خوابیده» (Module 11) → personal 10% coupon valid 14 days → reminder on day 10 → stop on purchase.
- **Tier nudge:** members within 15% of the next tier → SMS with the remaining amount.
- **Occasions:** Nowruz, Yalda, Mother's/Father's Day, Teacher's Day — audience by group or past purchases of related product groups.
- **Post-purchase review:** 10 days after delivery → satisfaction survey link (Module 12) → +50 points on submission. Each campaign records sent, delivered, coupons redeemed and attributed revenue (deals by the audience within the coupon window).

### 8.12 Merge, privacy and accounting rules

- Merging two people (Module 3) merges their club accounts: survivor keeps the higher tier, ledgers are re-pointed with `transfer_in/transfer_out` pairs, referral code of the survivor is kept, balances recomputed.
- `marketing_opt_in = false` blocks campaigns but not transactional club messages (points earned, OTP).
- Points liability report = available points × point value + wallet balances; shown on the dashboard and exportable for accounting.
- Every manual adjustment requires a reason and is audited; adjustments above a threshold need manager approval.

### 8.13 Edge cases

- Marketplace buyers with masked phones (Digikala FBD placeholder) never join automatically; if they later appear with a real number, staff can attach past deals to the member to credit points (once, idempotent by deal).
- B2B corporate deals earn points for the company contact only if the program enables `b2b`; large corporate amounts can be capped per deal.
- Refund after points were spent: negative balance is allowed and repaid by future earnings; wallet credit already spent is not clawed back automatically (flag for staff).
- Timezone: earning and expiry use Tehran dates; birthdays use the Jalali calendar.

### 8.14 Tests

Enrollment on first won deal; earn amount with tier and rule multipliers and first-purchase bonus; idempotent earn on duplicate events; pending → available after the window; FIFO redemption across rows with different expiry; max 30% redemption cap; concurrent redemptions cannot overspend; expiry job; tier upgrade immediate and downgrade only after the lock and one level; coupon validation rules; WooCommerce coupon created and marked used from a synced order; referral anti-fraud; merge sums ledgers; portal OTP login shows only the member's own data.

## Module 9 — Automation engine, stage cadences, auto-assignment

**Purpose.** Remove repetitive manual work: create the right activities when a deal enters a stage, send the right SMS at the right time, assign new leads fairly, and let the owner build "when X happens and Y is true, do Z" rules without code. In Didar these features are locked behind the «پیشتاز» plan; here they are core.

### 9.1 Data model

- `automation_rules`: id, name, description, active, trigger (JSONB), conditions (Module 2 filter JSON, evaluated on the triggering record), actions (ordered JSONB list), run\_as\_user\_id, max\_runs\_per\_item, created\_by, version.
- `automation_runs`: id, rule\_id, rule\_version, trigger\_event\_id, entity\_type, entity\_id, status (`queued`, `running`, `waiting`, `done`, `failed`, `skipped`), current\_step, resume\_at, depth, log (JSONB per step: input, output, error), started\_at, finished\_at. Unique (rule\_id, trigger\_event\_id, entity\_id) for idempotency.
- `cadence_templates`: id, name, steps (JSONB list of `{activity_type_id, title, offset: {value, unit: minutes|hours|days|business_days}, time_of_day (optional), owner_rule: item_owner|fixed_user|round_robin_team, requires_result, sms_template_id (optional, auto-send), auto_complete_when_sms_sent (bool)}`), on\_stage\_exit (`cancel_open`, `keep`).
- `cadence_runs`: id, item\_id, stage\_id, template\_id, created\_activity\_ids, status.
- `assignment_rules`: id, name, order, active, entity (`deal`, `case`), applies\_on (`created`, `stage_entered`, `pipeline_entered`), conditions (filter JSON), target\_type (`user`, `team`), target\_id, method (`round_robin`, `weighted`, `least_open`), respect\_attendance (bool), max\_open\_per\_user, fallback\_user\_id; `assignment_pointers`: rule\_id, last\_user\_id; `assignment_log`: rule\_id, item\_id, user\_id, reason, at.

### 9.2 Triggers, conditions, actions (catalog)

| Triggers | Actions |
| --- | --- |
| item created (deal/case/person/company) | create activity (type, title, offset, owner rule) |
| item stage changed (from/to filters) | create deal or case (pipeline, stage, copy fields) |
| field changed (any field, from/to values) | update field / add or remove tag |
| deal won / lost / reopened | move stage or pipeline |
| activity completed (type, outcome) | assign owner (user, team round-robin) |
| activity overdue by N hours | send SMS template (to person, to owner) |
| time-based: N days before/after a date field (expected close, birthday, installment due, last purchase) | send internal notification / Telegram / Bale message |
| inbound SMS matched | call webhook (URL, method, JSON body with placeholders) |
| form submitted / survey answered | wait N minutes/hours/days, or wait until a condition (with timeout) |
| club event (joined, tier changed, points expiring) | club: add points, issue coupon, enroll |
| item became stagnant / rotten | create proforma from template / send survey |

### 9.3 Build algorithm — engine

```python
async def on_event(evt):                        # called by the outbox dispatcher (Module 2.6)
    for rule in active_rules_for(evt.type):
        if not trigger_matches(rule.trigger, evt): continue
        record = load(evt.entity)
        if not filter_matches(rule.conditions, record): continue
        if evt.depth >= 5: log_skip(rule, evt, 'loop_guard'); continue
        if runs_for(rule, record) >= (rule.max_runs_per_item or inf): continue
        create_run(rule, evt, record)          # unique index makes duplicates no-ops

async def execute(run):
    for i in range(run.current_step, len(run.rule.actions)):
        a = run.rule.actions[i]
        if a.type == 'wait':
            run.status, run.resume_at, run.current_step = 'waiting', compute_resume(a), i + 1
            return                             # scheduler resumes it later
        try:
            out = await ACTIONS[a.type](run, a)  # each action emits events with depth = run.depth + 1
            run.log_step(i, ok=True, output=out)
        except RetryableError as e:
            schedule_retry(run, i, backoff(run.attempts)); return
        except Exception as e:
            run.log_step(i, ok=False, error=str(e)); run.status = 'failed'; notify_rule_owner(run); return
    run.status = 'done'
```

A scheduler (every minute) resumes `waiting` runs whose `resume_at <= now`, and evaluates time-based triggers by querying records whose date field plus offset falls in the last minute window (store a watermark to never miss or double-fire).

### 9.4 Build algorithm — stage cadences

```python
def on_stage_changed(item, from_stage, to_stage):
    if from_stage and from_stage.cadence_template and from_stage.cadence_template.on_stage_exit == 'cancel_open':
        cancel_open_activities(item, source='cadence', stage=from_stage)
    t = to_stage.cadence_template
    if not t: return
    base = item.stage_entered_at
    for step in t.steps:
        due = add_offset(base, step.offset, business_days=(step.offset.unit == 'business_days'))
        if step.time_of_day: due = at_time(due, step.time_of_day)
        act = create_activity(item, step.activity_type_id, step.title, due,
                              owner=resolve_owner(step.owner_rule, item), requires_result=step.requires_result,
                              source='cadence')
        if step.sms_template_id:
            queue_sms(item.person, step.sms_template_id, scheduled_at=due, item=item,
                      on_sent=(complete_activity(act) if step.auto_complete_when_sms_sent else None))
```

Seed the «سفارشات» pipeline: stage «مشتری جدید» → پیامک ۱ (now, SMS template, manual-batch mode per Module 7), تماس جدید (+2 h if order is express); stage «ارسال» → ارسال محصول (now), پیامک ۲ with tracking code (when tracking is filled); stage «تحویل» → پیامک ۳ (+1 day), تماس رضایت (+7 days, requires result). Make these editable; they replace the activities that Order Sync creates by hand today.

### 9.5 Build algorithm — auto-assignment

```python
def assign(item, event):
    for rule in ordered_active_rules(item.kind, event):
        if not filter_matches(rule.conditions, item): continue
        if rule.target_type == 'user':
            return set_owner(item, rule.target_id, rule)
        members = active_members(rule.target_id)
        if rule.respect_attendance: members = [u for u in members if attendance_api.is_present(u)]  # Module 12
        if rule.max_open_per_user: members = [u for u in members if open_count(u) < rule.max_open_per_user]
        if not members: return set_owner(item, rule.fallback_user_id, rule, reason='no_eligible_member')
        if rule.method == 'least_open':
            user = min(members, key=open_count)
        elif rule.method == 'weighted':
            user = smooth_weighted_round_robin(rule, members)   # nginx-style, weights from team_members
        else:
            user = next_after(assignment_pointer(rule), members)  # plain round-robin, stable order by user id
        save_pointer(rule, user)                               # row lock on the pointer to avoid races
        return set_owner(item, user, rule)
    # no rule matched: keep creator / default owner
```

`set_owner` writes `assignment_log`, notifies the new owner (important notification + Telegram/Bale), and reassigns the item's planned activities created by cadences.

### 9.6 Screens

1. Automation list (name, trigger summary in Persian, active toggle, runs last 7 days, failures).
2. Visual rule builder: trigger card → condition chips (query builder) → vertical list of action cards with + between them; each card has a Persian summary («اگر معامله به مرحله ارسال رفت و کانال فروش دیجی‌کالا نبود، پیامک ۲ را بفرست»); "test on a record" button that dry-runs and shows what would happen.
3. Run log per rule and per record (also visible in the record's timeline as «اتوماسیون» entries).
4. Cadence editor inside the pipeline editor (Module 4): steps table with type, title, offset, time, owner rule, SMS template.
5. Assignment rules page: ordered list (drag to reorder), conditions, target, method, eligibility options, live preview of "who is next".

### 9.7 Edge cases

Rule edited while runs are waiting: waiting runs continue with the version they started with. Disabled rule: waiting runs are cancelled. Deleted record: runs are cancelled. Action failing permanently does not block other rules. Time-based triggers after downtime: catch up from the watermark, but never send marketing SMS older than 24 hours late.

### 9.8 Tests

Trigger matching for each type; conditions; loop guard; idempotency on duplicate events; wait and resume; retry and failure path; cadence creates activities at the right Jalali times and cancels on exit; round-robin fairness over 100 items, weighted distribution matches weights, attendance-absent users skipped, fallback used when nobody is eligible.

## Module 10 — Order sync, Didar-compatible API, migration

**Purpose.** Bring every marketplace and website order into the CRM automatically and exactly once, move all history out of Didar without losing anything, and switch over with zero downtime. Farazhonar already runs a Python "Local Marketplace Order Synchronization Platform" that pushes orders into Didar; this module first accepts that service unchanged (facade), then absorbs its adapters.

### 10.1 Data model

- `sync_sources`: id, key (`woo`, `digikala1`, `digikala2`, `digikala_fbd`, `basalam`, `snappshop_farazhonar`, `snappshop_kharati`, `tapsishop`), name, active, config (encrypted: base URL, tokens, seller code, User-Agent such as `DigikalaTrustedBot/SelfToken/570891` for store 1 and `.../1385180` for store 2), poll\_interval\_sec, pipeline\_id, stage\_id, default\_owner\_rule, warehouse, ship\_from\_city, commission\_percent, timezone\_mode (`utc` or `naive_tehran` — SnappShop sends naive Tehran times), last\_cursor, last\_success\_at, last\_error, consecutive\_failures, alert\_state.
- `sync_orders`: id, source\_id, external\_id, external\_ref (`<source>:<id>`, unique), raw (JSONB, secrets stripped), status (`new`, `synced`, `failed`, `manual`, `ignored`), item\_id, person\_id, error, attempts, first\_seen\_at, synced\_at.
- `sync_product_map`: source\_id, external\_sku/id, product\_id (manual mapping screen for unmatched items; never fall back to a shared placeholder product silently).
- `shipments`: item\_id, carrier, tracking\_code, ship\_from\_city, express (bool), daily\_seq (shared counter across platforms for express), label\_printed\_at, shipped\_at, delivered\_at.

### 10.2 Build algorithm — adapter contract

```python
class OrderSource(Protocol):
    key: str
    async def fetch_since(self, cursor) -> tuple[list[RawOrder], new_cursor]
    def to_canonical(self, raw) -> CanonicalOrder   # pure function, unit-tested with recorded fixtures

@dataclass
class CanonicalOrder:
    external_id: str; created_at_utc: datetime; status: str
    customer_name_raw: str; mobile: str | None; email: str | None
    address: Address | None; city: str | None
    lines: list[Line]            # sku, external_product_id, title, qty, unit_price, discount
    shipping: int; total: int; paid: bool; payment_method: str
    express: bool; coupon_codes: list[str]; referral_code: str | None; notes: str
```

Adapter-specific rules to keep from the existing service: SnappShop `created_at` is naive Tehran time → convert with +03:30; SnappShop items with sku `"0"` and no title → look the title up from the vendor products endpoint, never use a shared "snappshop item 0" product; Tapsishop orders with several units of one product must produce one line with the right qty (bug seen in production); Digikala FBD orders have no customer → placeholder person «سفارشات انبار دیجی‌کالا».

### 10.3 Build algorithm — sync loop

```python
async def poll(source):
    try:
        raws, cursor = await source.fetch_since(source.last_cursor)
    except Exception as e:
        record_failure(source, e); return                 # alerting below
    for raw in raws:
        co = source.to_canonical(raw)
        ref = f'{source.key}:{co.external_id}'
        so = upsert_sync_order(source, co, ref)
        if so.status in ('synced', 'manual', 'ignored'): continue   # never re-create; 'manual' = entered by hand, never retry
        try:
            with transaction():
                person = upsert_person(co) if co.mobile else placeholder_for(source)
                deal = get_or_create_item(external_ref=ref, kind='deal', pipeline=source.pipeline,
                                          stage=source.stage, person=person, title=deal_title(co, person),
                                          lines=map_lines(source, co.lines), source=source.as_crm_source())
                if co.paid: add_payment(deal, co.total, method='marketplace')
                if co.express: create_shipment(deal, express=True, seq=next_daily_express_seq())
                record_coupons_and_referral(deal, co)            # Module 8
                so.status, so.item_id = 'synced', deal.id
            emit('order.synced', deal)       # cadences (پیامک ۱ …), Telegram/Bale alerts, club
        except UnmappedProduct as e:
            so.status, so.error = 'failed', str(e)   # appears in the mapping queue
        except Exception as e:
            so.attempts += 1; so.status = 'failed'; so.error = str(e)
    save_cursor(source, cursor); record_success(source)
```

**Alerting:** if a source has failed continuously for 30+ minutes, send a Telegram/Bale alert to the configured people, repeat every 2 hours while it stays down, and send a recovery message when it succeeds again. Network errors such as SSL `UNEXPECTED_EOF` or DNS failures are reported with the plain cause («سایت farazhonar.com در دسترس نیست»), never with secrets.

**Telegram/Bale order messages** (keep the current format): new order per platform; internal express message in 4 short lines — `<daily seq>-<platform short name>` (one counter shared by all platforms per day), plain order number, product name, ship-from city — with a red marker for Digikala, green for SnappShop and a lightning marker for express; warehouse (FBD) orders get their own message.

### 10.4 Screens

Sync dashboard: one card per source (status light, last success, orders today, failures, consecutive failure time, "run now", pause); failed orders table (error, retry, "ثبت دستی شد — دیگر تلاش نکن", open raw JSON); product mapping queue (unmatched SKU → search product → map, with "remember"); source settings (credentials masked, poll interval, pipeline/stage, owner rule, commission %).

### 10.5 Didar-compatible facade (for the transition period)

Expose `/didar-compat/...` endpoints that accept the same requests the current Order Sync service sends to Didar (contact/person save and search, deal `save_v2` with products and PersonId, activity save, product search/save, search by description containing the sync key such as `farazhonar:50577`) and translate them to the native services. Authenticate with an API token placed where the Didar key was. Return Didar-shaped JSON for the fields the service reads. Log every call. Result: the existing service switches to the new CRM by changing only its base URL and key; later its adapters are moved into this module and the facade is retired.

### 10.6 Migration from Didar (one-time, repeatable)

1. **Export from Didar** (Settings → اکسپورت): companies, people, deals, cards, products, activities, notes. Optionally pull extra detail through the Didar API (stage history, comments, attachments) with the API key from `.env`.
2. **Import order:** users (map Didar user names to new users) → settings (pipelines with stages in the same order and emojis, activity types, loss reasons, sources, tags, person groups, custom fields, SMS templates) → products and groups → companies → people → deals and cases (keep Didar numbers, e.g. #7464, and set sequences above the max) → activities, notes, comments → attachments.
3. Store `legacy_didar_id` on every migrated row; the importer is idempotent (re-running updates, never duplicates) so a final delta can run on switch-over day.
4. Recreate `external_ref` for synced orders by parsing the «شناسه یکتای هماهنگ‌سازی» line in Didar deal descriptions, so the sync never re-creates old orders.
5. **Verification report** (must pass before go-live): counts per entity; per pipeline and stage the count and amount of open deals; won/lost counts and sums per month; activities planned vs done per user; spot-check 30 random records field by field. Any difference is listed with the record.
6. **Cut-over plan:** freeze Didar edits at a set hour → final delta import → point the Order Sync service at the facade → run both read-only in parallel for 7 days comparing new orders → retire Didar.

### 10.7 Tests

Recorded-fixture tests for every adapter's `to_canonical` (incl. SnappShop naive time and sku 0, Tapsishop multi-unit, FBD placeholder); idempotent re-poll; manual status never retried; alert timing (30 min, 2 h repeat, recovery); facade contract tests replaying real request samples from the Order Sync service; migration re-run produces no duplicates; verification report matches on a sample export.

## Module 11 — Analytics, reports, goals, RFM

**Purpose.** Show managers what is happening and why: how many deals come in and from where, how fast they convert, where they get stuck, who sells, which channel actually makes money, and which customers are slipping away. Everything Didar's «نشانگر», «گزارشات» and «هدف‌گذاری» do, plus RFM segmentation, funnel drop-off and channel profitability.

### 11.1 Data foundations

- **Facts tables** refreshed incrementally from domain events and fully every night: `fact_deals` (one row per deal: created\_at, won\_at, lost\_at, pipeline, stage, owner, team, source, channel, person group, tags, amount, net amount after commission, product groups, cycle\_days), `fact_stage_moves` (from `stage_history`, with time spent in the from-stage), `fact_activities` (type, owner, due, done, on\_time), `fact_cases`, `fact_club` (daily points issued/redeemed/expired, members by tier).
- All report queries read facts, never the live OLTP tables, so reports stay fast and do not lock work.
- Every report accepts the same filter set: period (Jalali presets: this month, last month, this season, this year, custom) + granularity (day, week, month, season, year), pipeline(s), team, user, source, person group, tag, product group, channel; and a **count / amount** toggle. Multi-currency amounts convert with the stored exchange rate («نرخ تسعیر»).

### 11.2 Metric definitions (implement exactly, unit-test each)

```python
incoming(period)        = deals with created_at in period
won(period)             = deals with won_at in period
lost(period)            = deals with lost_at in period
conversion_rate(period) = count(deals created in period that are won, as of today) / count(deals created in period)
conversion_speed        = median and mean of (won_at - created_at) in days, for deals won in period
stage_conversion[s]     = count(items that left stage s to a later stage) / count(items that entered s)   # from fact_stage_moves
stage_avg_days[s]       = mean days spent in s for items that left s in period
loss_reasons            = lost deals grouped by reason (count and amount)
source_performance[src] = incoming, won, conversion, revenue, cost(src, period), roi = (net_revenue - cost) / cost
channel_net_revenue     = sum(won amount * (1 - commission_percent/100)) per sync source / channel
activity_done[type,u]   = done activities by type and user; on_time_rate = done on or before due / done
case_close_speed        = median (closed_at - created_at) per case pipeline
goal_progress           = achieved / target for the goal's metric, period and owner
```

### 11.3 Dashboard (نشانگر)

Filters: period, pipeline, user. Widgets (each with count/amount toggle, info tooltip explaining the metric in Persian, and «نمودار کامل» opening the matching report): incoming deals (count, amount, how many already won); distribution of incoming deals by owner; incoming deals by current stage; activities done by type; most active users; won sales (count, amount); best sellers; conversion rate and conversion speed; best sources (share and conversion); lost deals; top loss reasons; customers unhappy with staff (from surveys, Module 12); **new:** health overview (open deals by health colour), overdue activities by user, club KPIs (Module 8), channel net revenue, goals progress bars. Users can hide/reorder widgets; managers can publish a default layout.

### 11.4 Reports (گزارشات)

Left menu grouped like Didar: **تحلیل معاملات** (معاملات ورودی, معاملات در مراحل کاریز, نرخ تبدیل, سرعت تبدیل, شیوه آشنایی معاملات ورودی, دلایل شکست معاملات ورودی), **تحلیل فروش** (گزارش کلی فروش, دلایل شکست فروش, شیوه آشنایی), **تحلیل فعالیت‌ها** (فعالیت‌های انجام شده, on-time rate), **گزارشات کارت‌ها** (کارت‌های ورودی, گزارش کلی کارت‌ها, سرعت بسته شدن, عملکرد تیم), plus new **قیف و راکد ماندن** (stage funnel with drop-off and average days per stage), **سودآوری کانال‌ها**, **باشگاه مشتریان**, **RFM**. Each report has tabs for its axis: «بر محور زمان» (stacked bars won/open/lost over periods), «بر محور کاربران», «بر محور محصول», «بر محور محصول در زمان»; a data table under the chart; drill-down (click a bar → filtered list of the deals); print (clean A4 RTL layout) and XLSX export; save as a favourite with its filters.

### 11.5 Goals (هدف‌گذاری)

Wizard like Didar: step 1 type — on deals («معاملات افزوده شده» by count or amount, «معاملات جلو رفته» = items that entered a chosen stage, «معاملات موفق» by count or amount) or on activities (done activities of chosen types); step 2 scope — pipeline, user or team; step 3 period — monthly / seasonal / yearly, recurring or one-off, start date; step 4 target value (optionally split per user). Active / inactive tabs. Progress = live metric / target, with expected pace line (target × elapsed share of period) so "behind" is visible early; notify owner and manager at 50% of the period if under 40% of target.

### 11.6 RFM segmentation (nightly)

```python
for person in people_with_won_deals():
    R = days_since(last_won_deal_date)
    F = count(won deals in last 365 days)
    M = sum(net amount won in last 365 days)
# score each 1..5 by quintiles over the active base (R reversed: fewer days = 5)
segment = classify(r, f, m):
    'قهرمان'          if r >= 4 and f >= 4 and m >= 4
    'وفادار'          if f >= 4 and r >= 3
    'تازه‌وارد'        if r >= 4 and f == 1
    'امیدوارکننده'    if r >= 3 and f in (2, 3)
    'نیازمند توجه'    if r == 3 and f <= 3
    'در خطر ریزش'     if r <= 2 and f >= 3
    'خوابیده'         if r <= 2 and f <= 2
    'از دست رفته'     if r == 1 and f == 1
```

Store `rfm_r, rfm_f, rfm_m, rfm_segment, rfm_updated_at` on the person, expose them to filters, SMS audiences and club campaigns, and show the segment movement report (how many moved from «وفادار» to «در خطر ریزش» this month).

### 11.7 Tests

Each metric on a hand-built fixture with known answers (including Jalali period edges and deals reopened after won); stage conversion from history; source ROI with costs; RFM quintiles and classification; goal pace and alert; drill-down returns exactly the deals counted in the bar; report respects visibility (a user without `reports.view` sees nothing, a user without `deals.see_others_amount` sees counts but not others' amounts).

## Module 12 — Web forms, surveys, ticketing, warranty, bots, AI assistant, API and webhooks

### 12.1 Web forms (فرم‌ساز / وب فرم)

**Purpose.** Capture leads from farazhonar.com, landing pages and exhibitions straight into the CRM (replaces Didar's form builder, Gravity Forms connector and «لیدا»).

**Data.** `web_forms`: id, name, fields (JSONB: label, type, maps\_to `person.first_name` / `person.mobile` / custom field / note, required, options), target (create person + case in pipeline X stage Y, or deal), owner rule (fixed / assignment rules), tags, source\_id, success message, redirect URL, notify users, club\_join (bool), captcha (honeypot + time-trap + rate limit per IP; optional Arvan/hCaptcha), active. `form_submissions`: form\_id, payload, ip, utm (source, medium, campaign, term, content), referrer, created item ids, status.

**Build algorithm.**

1. Drag-and-drop builder with live preview (RTL, Persian labels).
2. Embed options: a `<script>` snippet that renders an iframe, a direct share link, and a QR code for exhibitions; offline mode on a tablet queues submissions locally and syncs later.
3. On submit: validate → spam checks → normalize phone → `upsert_person` (Module 3 dedupe) → create case/deal → attach UTM and referrer → run assignment (Module 9) → emit `form.submitted` → optional confirmation SMS.
4. Webhook endpoint `/forms/{id}/webhook` accepts JSON from Gravity Forms, Porsline or other tools, with a field-mapping screen.

**Tests.** Spam blocked; duplicate person reused; UTM stored; offline queue syncs without duplicates.

### 12.2 Surveys (نظرسنجی)

`surveys`: questions (NPS 0–10, CSAT 1–5 stars, single/multi choice, text, "which staff member helped you" + rating), thank-you text, reward (club points); `survey_responses` linked to person, item, ticket and the staff member rated. Send from the person menu, from automations (e.g. 10 days after delivery) or after a ticket closes; tokenized short link by SMS. Scores feed the dashboard widget «تعداد مشتری ناراضی از همکاران» (rating ≤ 2), NPS report, and a low score automatically opens a follow-up case for the manager.

### 12.3 Ticketing and customer portal

**Purpose.** Handle after-sales requests (damaged item, wrong item, delivery delay, warranty, B2B questions) with priorities and response-time targets — a paid add-on in Didar, built in here.

**Data.** Tickets are `pipeline_items` of kind `case` in a support pipeline (جدید, در حال بررسی, منتظر مشتری, حل شده, بسته) plus `ticket_meta`: category, priority (کم / متوسط / زیاد / فوری), channel, sla\_policy\_id, first\_response\_due, resolution\_due, first\_responded\_at, resolved\_at, related deal/order. `ticket_messages`: direction (customer / staff / internal note), body, attachments, at.

**Build algorithm.**

1. The portal (same login as the club portal: mobile + OTP) lets customers open a ticket, pick an order from their history, upload photos and follow replies.
2. SLA: on create, compute due times from the policy using business hours and holidays (Module 2.4); a worker flags tickets at 80% of the time (warning) and 100% (breach) and notifies the owner and the manager.
3. Staff reply → SMS to the customer with the portal link (template).
4. When status becomes «حل شده» and the customer does not reply within 3 days → auto close → CSAT survey.
5. Reports: volume by category, median first-response and resolution time, SLA breach rate, CSAT by agent.

### 12.4 Warranty activation (فعال‌سازی گارانتی)

Each product label carries a QR with a unique serial (`warranty_serials`: serial, product\_id, batch, activated\_by\_person\_id, activated\_at, expires\_at, status). Scanning opens a public page: enter mobile (OTP), name, city, purchase channel and date → create or reuse the person, create a case in pipeline «فعال‌سازی گارانتی», set warranty expiry, enroll in the club with a welcome bonus, send confirmation SMS. A serial can be activated once; a second attempt shows who/when (masked) and offers to contact support. Staff screen to generate serial batches and printable QR sheets.

### 12.5 Telegram and Bale bots

One bot framework with two transports (Telegram, Bale) sharing handlers. Users link their account with a one-time code from their profile page. Features: personal morning digest at 08:30 (today's activities, overdue, items with no next activity, goals pace); real-time important notifications (assigned to me, mentions); inline buttons on activity messages (✔ done, ⏰ +1 hour, ⏰ tomorrow) calling the same services as the web; group channels for new orders and express orders (Module 10 format) and sync outage alerts; SMS batch control (Module 7: "send queued SMS" button visible only to authorized users, IP prompt for the SIM gateway, progress and final report); nightly manager summary (new deals, won amount, lost reasons, overdue by user, club joins). Bot commands never expose data the user could not see in the web app.

### 12.6 AI assistant (optional provider, off by default)

Pluggable `LLMProvider` interface. Features: (1) summarize an item's or person's timeline in 5 Persian bullet points; (2) suggest the next best action with a reason; (3) draft an SMS or proforma note in Farazhonar's tone from the context; (4) natural-language questions over reports («فروش خاتم در آذر چقدر بود؟») translated into the filter JSON + metric of Module 11, executed with the user's permissions and shown with the generated filter so it can be checked; (5) clean Finglish names to Persian with a confidence score for the SMS review screen. Rules: the assistant never sends, deletes or changes anything without a human click; prompts exclude data the user cannot see; every call is logged (user, feature, tokens, cost) and can be disabled per user.

### 12.7 Public API and webhooks

- REST under `/api/v1`, OpenAPI docs, token auth (`Authorization: Bearer`) with scopes per module and read/write, per-token rate limits, cursor pagination, `?filter=` using the Module 2 JSON, `?expand=` for related objects, `Idempotency-Key` header on POST (stored 24 h).
- Resources: people, companies, deals, cases, pipelines/stages, activities, notes, products, invoices, payments, sms (send, list), club (member, balance, earn, redeem, coupons validate/consume), forms, tickets, users (read), custom field definitions.
- Webhooks: subscribe per event type (`person.created`, `deal.created`, `deal.stage_changed`, `deal.won`, `deal.lost`, `activity.completed`, `sms.received`, `form.submitted`, `club.points_earned`, `club.coupon_issued`, `ticket.created`, …); payload has `event_id`, `occurred_at`, `data`; signed with HMAC-SHA256 in `X-Faraz-Signature`; retries with exponential backoff for 24 h; delivery log with replay button; auto-disable after 100 consecutive failures with a notification.
- Sandbox: a separate tenant with fake data and test tokens for integrators and n8n.
- WooCommerce plugin compatibility: either keep the site's existing plugin pointed at the facade or ship a tiny plugin that posts orders, customers, coupon usage and referral codes to the API.

### 12.8 Tests

Form submission end-to-end with dedupe; survey low score opens a case; SLA warning and breach timing with holidays; warranty serial single activation; bot button completes the activity with the user's permissions; AI never executes writes; API scopes enforced; webhook signature verifies and retries; idempotency key returns the first response.

## Part 13 — UI/UX bar, delivery phases, acceptance

### 13.1 UI/UX quality bar

- **Layout:** fixed right sidebar (RTL) with icons + labels and live counters, top bar with global search, pinned items, quick-add, caller-ID indicator, notifications bell and red important flag, user menu. Menu order and visibility are customizable per user («شخصی‌سازی منو»).
- **Speed:** skeleton loaders, optimistic updates for drag, done-checkbox and inline edit, background refresh every 60 s on kanban and activity lists plus a «بروزرسانی سریع صفحه» button; targets: kanban with 2,000 open deals < 1.5 s, global search < 300 ms, item page < 1 s.
- **Clarity:** every empty state says what to do next; every (i) icon explains the concept in one Persian sentence (e.g. «راکد شدن معاملات», «شاخص فاسد»); destructive actions use a confirm dialog with the record name and offer undo for 10 seconds where possible.
- **Keyboard:** `/` search, `N` new item in the current page, `A` new activity, `G then D/A/P/C/R` go to deals/activities/people/cases/reports, `Esc` closes drawers.
- **Responsive:** usable at 360 px (phone) as a PWA with install prompt; kanban becomes a stage tab bar on phones; the in-person purchase screen is tablet-first.
- **Accessibility:** labels on all inputs, visible focus, contrast AA, no information by colour alone (health icons also have shapes and tooltips).
- **Theme:** light and dark; Farazhonar brand colour as accent; Vazirmatn; Persian digits everywhere in the UI, ASCII in exports where accounting software needs it (setting).
- **Owner demo rule:** every feature ships with seeded demo data and a short scenario in `docs/demo.md` so the owner can open it and see it working.

### 13.2 Delivery phases (each ends with tests green, demo seeded, CHANGELOG, report, commit commands)

| Phase | Scope | Done when |
| --- | --- | --- |
| 1 | Part 0 setup, Module 1 identity, Module 2 shared engines | login, roles, visibility, audit, filter engine, search and Jalali utilities pass tests |
| 2 | Module 3 people & companies, import/export, dedupe/merge | a Didar people export imports cleanly with dedupe report |
| 3 | Module 4 pipelines, deals, cases (kanban, list, forecast, detail, timeline) | e2e: quick-add → move stages → won/lost; forecast sums correct |
| 4 | Module 5 activities, calendar, reminders, recurrence, health flags, My day | health and overdue rules pass all edge tests |
| 5 | Module 6 products, inventory, proformas, invoices, payments | proforma → accept → invoice → installments → reminders work |
| 6 | Module 7 SMS (SIM gateway + panel), templates, batches, inbound rules | a 20-message batch with review sends one per minute and reports |
| 7 | Module 9 automation, cadences, auto-assignment; Module 12.5 bots | «سفارشات» cadence replaces the hand-made activities; round-robin fair |
| 8 | Module 10 order sync, Didar facade, migration + verification | 7-day parallel run with zero missed or duplicate orders; migration report matches |
| 9 | Module 8 customer club + portal + Woo coupons | earn → pending → available → redeem → expire cycle and tiers pass tests |
| 10 | Module 11 analytics, goals, RFM | every metric equals the hand-built fixture answers |
| 11 | Module 12 forms, surveys, ticketing, warranty, AI assistant, public API/webhooks | external tools can integrate using only the docs |
| 12 | Hardening: security review, load test, backups/restore drill, PWA polish | acceptance checklist below all green |

### 13.3 Acceptance checklist (go-live gate)

- [ ] Parity checklist: every Didar feature listed in docs/DIDAR\_FEATURES.md is linked to the test that proves it.
- [ ] Migration verification report shows equal counts and sums per pipeline, stage and month.
- [ ] Order sync ran 7 days in parallel with the old service: zero missed, zero duplicated orders; alerts fired correctly during a simulated outage.
- [ ] A non-technical staff member, without help, can: register a phone order as a deal in under 30 seconds, move it through stages, schedule and complete activities, send an SMS, issue a proforma, and register an in-person purchase that earns club points.
- [ ] Club: points liability on the dashboard equals the sum of the ledgers; a WooCommerce order using a club coupon marks it used.
- [ ] Visibility tests pass for every role; audit log shows readable diffs for every entity.
- [ ] Daily backups (database + files) restore successfully on a fresh server, documented step by step.
- [ ] No secrets in logs; OWASP top-10 review done; dependency audit clean.
- [ ] Performance targets of 13.1 met with production-size data (≈ 10,000 people, 20,000 deals, 100,000 activities, 3,700 products).
- [ ] `docs/` contains: admin guide (Persian), API guide, runbook (restart, rotate keys, re-run sync, restore backup), and the demo scenarios.
