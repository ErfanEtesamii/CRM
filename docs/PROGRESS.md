# Progress — Faraz CRM

One part per session. Do not start a part before the previous one is ticked.

- [x] Part 1 — Setup + Module 1 (identity) + Module 2 (shared engines) — 2026-12-11, 90 backend + 2 e2e tests green
- [x] Part 2 — Module 3: people and companies, dedupe/merge, import/export — 2026-12-11, 108 backend + 5 e2e tests green
- [x] Part 3 — Module 4: pipelines, stages, deals and cases (2026-12-11) — backend 125 tests passing (17 new), e2e 7 passing (2 new)
  - For Part 4/5: call `register_open_activities` / `register_close_activities` / `register_health_provider`; listen to `item.stage_changed`, `deal.won`, `deal.lost`, `deal.reopened`, `case.closed`; set `last_activity_done_at`.
  - For Part 6: add an FK on `DealLine.product_id`; turn on bulk SMS and the payment buttons.
- [x] Part 4 — Module 5: activities, calendar, reminders, health flags, My day (2026-12-11) — backend 152 tests passing (27 new), e2e 9 passing (2 new)
  - For Part 5 (Module 6): source `payment` for installment follow-ups; replace the invoice placeholder in the deal composer.
  - For Module 7: `auto_sms_template_id` on activity types and the `sms_to_owner` reminder channel; for Part 7: the Telegram/Bale reminder channels (currently `pending`).
  - For Module 9: `cadence_run_id` and source `cadence`/`automation`; listen to `activity.completed`, `activity.created`, `activity.postponed`.
  - For Module 11: the goals box on My day.
- [x] Part 5 — Module 6: products, inventory, proformas, invoices, payments (2026-12-11) — backend 186 tests passing (34 new), e2e 13 passing (4 new), frontend unit test 10 passing
  - For Module 7: register a sender in `billing.service.SMS_SENDERS` (reminder SMS and the OTP). For Part 8: fill `STOCK_SOURCES`. Module 8: `club_points_multiplier` is on products. Module 10: marketplace payment uses the gateway interface.
- [x] Part 6 — Module 7: SMS (2026-12-12) — backend 208 tests passing (22 new), e2e 3 new
- [x] Part 7 — Module 9: automation, cadences, auto-assignment + 12.5 bots
- [x] Part 8 — Module 10: order sync, Didar facade, migration (2026-12-12)
- [x] Part 9 — Module 8: customer club + portal + Woo coupons
- [x] Part 10 — Module 11: analytics, reports, goals, RFM
- [x] Part 11 — Module 12: forms, surveys, ticketing, warranty, AI, API/webhooks (2026-12-13) — backend 345 tests passing (60 new)
- [x] UI polish (2026-12-13) — AttendanceHub palette, theme toggle, grouped nav + mobile nav, settings hub, primitives, toasts, skeletons, login, My day KPIs, kanban, charts, tables. Not done: axe/Lighthouse run, screenshot baselines, DataTable mobile card layout, PageHeader on every page (CSS gives all h1 the same size).
- [x] Part 12 — Hardening and go-live checklist (2026-12-13) — backend 364 tests passing; load test, backup drill, security review, runbook, API/admin guides, PWA, shortcuts done. Open items that need the real environment are listed in docs/PARITY.md (7-day parallel sync, real SMS gateway, staff trial, Playwright e2e for Parts 11–12).

## Notes for the next parts
- Register owned entities with `app.modules.identity.service.register_owned()` so the deactivation wizard transfers them.
- Register filter entities/fields in `app.shared.filter_engine` and call `custom_fields.register_defs()` for custom fields.
- Register a `SearchProvider` per searchable entity in `app.shared.search`.
- Import new model modules in `app/models.py`, then `alembic revision --autogenerate`.
- Emit domain events with `app.core.events.emit(session, "deal.created", ...)` inside the same transaction.
- Module 3 registries for later parts: `people.service.register_child(ChildRef(...))` for every table with a `person_id`/`company_id` (merge re-points it), `register_merge_hook` (club accounts), `register_stats_provider` (customer 360 numbers from deals/invoices/orders).
- Part 4 must consume `followup.scheduled` / `followup.cancelled` events and call `people.service.contact_activity_done()` when a call/meeting/message activity is done.
- Every SMS path (Part 6, Part 9) must check `people.service.sms_allowed(number)`.
- New importers/exporters: `app.shared.io.register_importer` / `register_exporter`.
- Order sync (Part 8): use `create_person(source="sync")` for upsert and `get_system_person("digikala_fbd")` for orders without a phone.
