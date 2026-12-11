# Progress — Faraz CRM

One part per session. Do not start a part before the previous one is ticked.

- [x] Part 1 — Setup + Module 1 (identity) + Module 2 (shared engines) — 2026-12-11, 90 backend + 2 e2e tests green
- [ ] Part 2 — Module 3: people and companies, dedupe/merge, import/export
- [ ] Part 3 — Module 4: pipelines, stages, deals and cases
- [ ] Part 4 — Module 5: activities, calendar, reminders, health flags, My day
- [ ] Part 5 — Module 6: products, inventory, proformas, invoices, payments
- [ ] Part 6 — Module 7: SMS
- [ ] Part 7 — Module 9: automation, cadences, auto-assignment + 12.5 bots
- [ ] Part 8 — Module 10: order sync, Didar facade, migration
- [ ] Part 9 — Module 8: customer club + portal + Woo coupons
- [ ] Part 10 — Module 11: analytics, reports, goals, RFM
- [ ] Part 11 — Module 12: forms, surveys, ticketing, warranty, AI, API/webhooks
- [ ] Part 12 — Hardening and go-live checklist

## Notes for the next parts
- Register owned entities with `app.modules.identity.service.register_owned()` so the deactivation wizard transfers them.
- Register filter entities/fields in `app.shared.filter_engine` and call `custom_fields.register_defs()` for custom fields.
- Register a `SearchProvider` per searchable entity in `app.shared.search`.
- Import new model modules in `app/models.py`, then `alembic revision --autogenerate`.
- Emit domain events with `app.core.events.emit(session, "deal.created", ...)` inside the same transaction.
