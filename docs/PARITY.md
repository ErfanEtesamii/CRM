# Parity checklist — Didar features → proof

Each section of `docs/DIDAR_FEATURES.md` is linked to the automated tests that exercise it and to the demo scenario. "Manual" means it needs eyes or the real environment and is listed under *Open items*.

| Didar section | Where implemented | Proving tests | Demo |
|---|---|---|---|
| 1. Shell: menu, global search, pins, notifications, quick add | `frontend/(app)/layout.tsx`, shared search/notifications | `test_shared_engines.py` (search, notifications, pins), `test_people.py` | demo.md Part 1–2 |
| 2. Deals: pipelines, 3 views, quick/advanced filters, detail page, profile, timeline | `modules/pipelines` | `test_pipelines.py`, `test_filter_engine.py`, `test_activities.py` | Part 3 |
| 3. Activities: types, calendar, reminders, My day | `modules/activities` | `test_activities.py` | Part 4 |
| 4. Cases (non-sales pipelines) | `modules/pipelines` | `test_pipelines.py` | Part 3 |
| 5. People/companies: dedupe, merge, cadence, groups, import/export | `modules/people`, `shared/io` | `test_people.py`, `test_import_export.py`, `test_automation.py` (cadence) | Part 2, 7 |
| 6. SMS: inbox, templates, inbound rules, bulk approval | `modules/sms` | `test_sms.py` | Part 6 |
| 7. Invoices and payments, payment automation | `modules/billing` | `test_billing.py` | Part 5 |
| 8. Products and inventory | `modules/billing` (catalog) | `test_billing.py`, `test_import_export.py` | Part 5 |
| 9. Analytics: dashboard, reports, goals, RFM | `modules/analytics` | `test_analytics.py` | Part 10 |
| 10. Settings: users, roles, visibility, teams, security, custom fields, loss reasons, sources | `modules/identity`, `shared` | `test_auth.py`, `test_visibility.py`, `test_audit_and_deactivate.py`, `test_shared_engines.py` | Part 1 |
| 10. Form builder, surveys | `modules/forms`, `modules/surveys` | `test_forms_surveys.py` | Part 11 |
| 11. API, webhooks, sandbox | `modules/integrations` | `test_ai_api.py` | Part 11 |
| Algorithms (health, stagnation, rotten, follow-up, assignment) | `activities`, `automation` | `test_activities.py`, `test_automation.py` | Part 4, 7 |
| Beyond Didar: club, portal, coupons | `modules/club` | `test_club.py` | Part 9 |
| Beyond Didar: order sync, Didar facade/migration | `modules/sync` | `test_sync.py` | Part 8 |
| Beyond Didar: bots (Telegram/Bale) | `modules/bots` | `test_bots.py` | Part 7 |
| Beyond Didar: tickets, warranty, AI assistant | `modules/tickets`, `warranty`, `ai` | `test_tickets_warranty.py`, `test_ai_api.py` | Part 11 |
| Hardening: guards, headers, health, redaction | `core/hardening.py`, `main.py` | `test_hardening.py` | Part 12 |

## Open items that need the real environment (honest list)
1. 7-day parallel run of order sync against production marketplaces (never done from tests).
2. Real SMS gateway phone (tests use fakes only).
3. Test with 2–3 non-technical staff following `docs/ADMIN_GUIDE_FA.md`.
4. Restore drill timing and off-site copy on the real server.
5. Playwright end-to-end for the Part 11/12 happy paths is not written yet (Review 1 part C, item 5 — explicitly deferred: needs a live backend + browser).
6. ~~Section-level mapping above; a per-bullet audit of all 218 lines of DIDAR_FEATURES.md has not been done.~~ Done: see [docs/DIDAR_AUDIT.md](DIDAR_AUDIT.md) (Review 1 part C, item 4).
7. dnd-kit touch drag-and-drop for kanban/forecast (Review 1 part C, item 1 — deferred: kanban/forecast still use native HTML5 drag-and-drop).
8. Lighthouse/axe accessibility pass on the 12 Part B screens (Review 1 part C, item 6 — deferred: needs a live backend + browser).
