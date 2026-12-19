# CHANGELOG

## 2026-12-19 (later) — Company switcher, filter-builder & notification-bell polish
- **تغییر شرکت (ساخته شد):** یک ایمیل می‌تواند در چند شرکت حساب جدا داشته باشد (مایگریشن 0018: یکتایی ایمیل از سراسری به هر شرکت). `GET /auth/companies`، `POST /auth/switch-company/{tenant_id}`؛ سوییچر بالای سایدبار. دمو: شرکت دوم «فراز هنر - دفتر مشهد» با ایمیل مالک.
- **کمپین‌های مناسبتی (ساخته شد):** چیزی برای ساختن نبود — `DEFAULT_OCCASIONS` و دکمه‌ی «مناسبت‌های رایج» از قبل وجود داشت؛ تأیید و در سند به‌روزرسانی شد.
- بازطراحی ظاهری (بدون تغییر رفتار): زنگوله‌ی اعلان‌ها (آیکن هر دسته، حالت خالی، نشان خوانده‌نشده)، فیلتر پیشرفته (کارت‌های شرط، تورفتگی گروه‌های تودرتو، دکمه‌های شفاف‌تر).
- تست جدید: سوییچ شرکت بدون حساب مجاز رد می‌شود (403).

## 2026-12-19 — Didar parity round 2: connectors, notes center, strict UI pass
- Notes center `/notes` (filters by author, hashtag, record type, date, attachments; pin; paging) and a hashtag catalogue `/settings/hashtags` (rename rewrites notes). Migration 0016.
- Aida-style website assistant: FAQ + optional AI replies, asks for contact details and turns the chat into a lead; public `/chat`, embeddable `widget.js`, conversations tab. Migration 0017.
- Accounting: Hesabfa invoice push (manual + automatic on issue, recorded once) and Sepidar Excel export, `/settings/accounting`.
- VoIP: Issabel / Gap / Telephonchi / generic presets for caller ID and click-to-call buttons on people and cards.
- SMS drivers: Kavenegar, sms.ir, IPPanel, Melipayamak, Ghasedak.
- Marketplace page `/marketplace` with live status of 16 integrations.
- Kanban: sort order selector and «در یک نگاه» quick view on every card.
- UI: My Day, goals, settings hub, SMS, warranty, activities and people redesigned with at-a-glance tiles; support portal restyled; finance total uses short money; badges never wrap.
- Fixes: ECharts crash when `legend: true` was passed to `baseOption` (club dashboard tier chart and other charts); quote/invoice HTML preview loads fonts as data URIs instead of `file://`; favicon added; wide tables no longer push grid pages sideways (`minmax(0,1fr)`).

## 2026-12-19 — Didar parity round: customer acquisition
- New module `acquisition`: booking links (رزرواسیون) with public page `/b/[slug]`, exhibition lead capture (لیدا) with offline booth form and visitor QR page `/l/[slug]`, B2B occasion reminders (daily job), caller ID webhook + live popup; hub page `/acquisition`. Migration 0015, permission `acquisition.manage`, owner demo seed, `tests/test_acquisition.py`.
- Sidebar personalisation (hide/reorder per user).
- Board at-a-glance strip on deals/cases (`/pipelines/{id}/glance`); forms and surveys pages redesigned with Glance heroes (forms page could not pick a pipeline before: fixed).
- Glance: hero icon colour fixed, icons hidden on mobile so tiles fit the first screen; shipment card toast fix; bots test made timezone-safe.

## [0.13.4] — 2026-12-13 — Report, club dashboard and in-person screens polished; new «آموزش» tab

### Added
- `/help` («آموزش» in the side nav and the user menu): a searchable guide to every area (start, daily work, sales, communication, club, analytics, settings, FAQ) plus the keyboard shortcuts. Content lives in `frontend/lib/help-content.ts`; add one entry there when a new feature ships.
- Report page: summary tiles (grand total and per status), a totals row in the table, a save-favourite dialog (replaces `window.prompt`), loading / error / empty states.
- Club dashboard: icon stat tiles in two groups with help tooltips, «برترین اعضا» card (data was already returned by the API but unused), empty-state onboarding when there are no members, tier badges and an empty state for the tier chart.
- In-person sale: three numbered steps, a sticky live summary (amount, coupon discount, points, approximate payable), inline mobile validation, thousands-separated amount with toman/rial equivalent, and a success screen.

### Changed
- Analytics filter bar (also used by the dashboard): labelled fields in a card instead of bare selects; custom range now labelled «بازه‌ی دلخواه».
- Report chart: fixed colours per deal status (won = green, open = blue, lost = red) and value labels on bars.
- Club page: the in-person link is now a primary button; the CSV button is outlined.

## [0.13.3] — 2026-12-13 — Review 1 part C: item-detail split, lint guards, Didar audit

### Added
- `frontend/scripts/no-stub-text.mjs`: lint guard that fails `npm run lint` if any `بخش N` / `Part N` stub text remains in the UI (wired in as `lint:stub`, alongside the existing `lint:colors` and `lint:middot`).
- `docs/DIDAR_AUDIT.md`: a section-by-section audit of `docs/DIDAR_FEATURES.md` against the current codebase (feature, status, file, proving test).

### Changed
- `components/pipelines/item-detail.tsx` (was 683 lines) split into 15 focused files under `components/pipelines/detail/` (`item-header`, `stage-bar`, `composer`, `planned-activities`, `timeline`, `info-panel`, `person-company-card`, `club-card`, `opportunity-profile`, `custom-fields-card`, `involved-people`, `linked-items`, `modals`, `field`, `pickers`); the orchestrating page is now 156 lines and every sub-component is under 110 lines. `field.tsx` and `pickers.tsx` hold the shared `Field`/`Inline`/`Description`/`PersonPicker`/`CompanyPicker` primitives so they can be reused elsewhere (not yet rewired into the person/company profile pages — see Known gaps).

### Known gaps (documented, not implemented)
- Item 1 (dnd-kit touch drag-and-drop replacing native HTML5 DnD in `kanban.tsx`/`forecast-view.tsx`), item 5 (new Playwright e2e for the Part 11/12 happy paths) and item 6 (Lighthouse/axe pass on the 12 Part B screens) were explicitly scoped out of this pass per user confirmation — all three need a live backend + browser that this sandbox does not have. See `docs/PARITY.md` open items.
- The person/company profile pages were not rewired to reuse the new `detail/*` sub-components (the review asked for this to avoid duplicate code); only the deal/case detail page was split.

## [0.13.2] — 2026-12-13 — Review 1 part B: focused deal page, kanban and list redesign, ECharts RTL, settings hub

### Added
- `echarts` + `echarts-for-react` with a shared RTL theme (`components/charts/theme.ts`: Vazirmatn font, Persian-digit formatter, y-axis on the right, RTL legend, 24–64 px bar widths). The report/dashboard chart and the club dashboard's members-by-tier donut now use it.
- `<SearchInput>`-style polish aside, pipeline editor: breadcrumb header, 260 px stage cards, toggles (not checkboxes) for راکد / فاسد / مرحله پایانی with the day input next to the toggle, a sticky save bar, and an unsaved-changes guard (beforeunload + a confirm on «انصراف»).
- Settings hub: every link is now an icon + one-line description row; added the missing «کاریزها» (pipeline editor) entry.
- Side nav auto-collapses to the icon rail on `/deals`, `/cases` and `/forecast`, remembered separately from the rest of the app.

### Changed
- Deal/case detail page: the composer starts collapsed (one row of tabs + a single input) and expands in place; the AI bar is a single ghost button with a menu instead of a full-width bar; the right column now follows info → person/company → payments → club → profile → custom fields → involved people → linked cases.
- Kanban: columns fill the window height and scroll on their own; headers are chevron-shaped (clip-path) in the stage colour; cards show at most 3 health/status signals (one icon by priority: overdue > no next activity > rotten > stagnant) instead of a side bar + dot; the whole card is a link; empty columns show a dashed drop zone.
- Forecast: month columns fill the window height and highlight on drag-over.
- Lists: overdue rows are plain again (only the time cell turns danger colour, with an «عقب‌افتاده» label) — same on «کارهای امروز من» and the activities list; the activities table merges person/mobile/company/deal/case into one «مرتبط با» column; deal/case list summary cards keep their filter behaviour but use a neutral background with a coloured number only, plus a 2 px accent ring when selected; amount columns never wrap.
- `/deals` and `/cases` get a compact page header with the "معاملات"/"کارت‌ها" title.

### Known gaps (documented, not implemented)
- Playwright visual baselines and the docs/screens before/after folders were explicitly skipped for this pass (confirmed with the user) — verified instead via `tsc --noEmit`, both lints, and a dev-server compile/smoke check (no backend/Postgres available in this sandbox, so pages were checked up to the login screen only).
- Club dashboard's monthly-joins line and members-vs-non-members revenue bars need a new backend aggregation endpoint that does not exist yet; only the tier donut (data already available) was built.
- Goals progress bars were not converted to an ECharts widget; the existing bar + expected-pace marker was left as is.
- The quick-filter "squeeze" panel mentioned in the review does not exist in the current deals/cases toolbar (no drawer to convert).

## [0.13.1] — 2026-12-13 — Review 1 part A: wire cross-part features, bidi/number fixes, search input, name normalization, single currency

### Added
- Club box on the deal page now shows the person's real tier, available/pending points and a live points-earn preview (`GET /club/preview-earn`), with a working «عضویت در باشگاه» button instead of the "بخش ۹" placeholder.
- Goals box on «کارهای امروز من» shows the user's own active goals with a progress bar and an expected-pace marker (`GET /analytics/goals?mine=true`).
- People list: bulk «ارسال پیامک» (opens the SMS dialog with the selection) and bulk «عضویت در باشگاه» (`enroll_club` bulk action, reports joined/already-member/no-mobile).
- Person/company profile: working «پین» (reuses the existing pins table) and «ارسال نظرسنجی» (survey picker → `POST /surveys/{id}/send`).
- Deal list: bulk «ارسال پیامک» to the selected deals' linked people.
- Pipeline editor: a per-stage cadence-template select (`PUT /stages/{id}/cadence`) with a link to the cadence editor, replacing the "در بخش اتوماسیون" note.
- Billing settings: a template picker for the payment-reminder SMS, and a new «واحد نمایش مبالغ» (toman/rial, default toman) setting used everywhere except printed documents.
- WooCommerce stock sync (`sync_stock` cron, every 15 min): registers into `billing.service.STOCK_SOURCES`, matches products by SKU or `marketplace_codes.woo`, writes `stock_levels`. Tested with a recorded-shape fixture.
- `<Num>` component (`components/ui`): renders every number inside `<bdi dir="ltr">`, so Persian digits never get bidi-reordered against neighbouring punctuation (the "·" + number bug). `<SearchInput>` component: icon and clear button never overlap the placeholder (used by global search and the settings search).
- `scripts/no-middot.mjs`, wired into `npm run lint`: fails when a number-producing expression sits directly next to "·".
- Persian name/title normalization (ي→ی, ك→ک, ZWNJ cleanup) applied on write for people, companies and products; Alembic migration `0013` normalizes existing rows and re-runs duplicate detection.

### Changed
- Every user-facing "(بخش N)" / "در بخش … فعال می‌شود" placeholder string is gone; grepped the whole frontend for the pattern.
- `money()` defaults to the tenant's display-currency setting instead of a hard-coded rial/toman mix; the ~30 call sites that forced `true` (toman) now follow the setting.

### Fixed
- Global/settings search inputs: the search icon no longer sits on top of the placeholder's first letter.

## [0.13.0] — 2026-12-13 — UI polish: AttendanceHub design language

### Added
- Design tokens copied from AttendanceHub (`app/tokens.css`): indigo surfaces, amber accent, teal second accent, dark default + full light theme with a toggle (light / dark / system), no flash on load.
- Tailwind semantic colours (`bg-card`, `text-hint`, `bg-accent`, `text-success` …) and `npm run lint:colors` which fails on raw palette classes.
- New primitives: Field, Textarea, Switch, Tabs, Menu, Drawer, ConfirmDialog, Avatar, Progress, Kbd, Skeleton/ListSkeleton/CardSkeleton, ErrorState, PageHeader; Modal now traps focus and is a bottom sheet on mobile; global toast (`useToast`, `useFlash`) replaces the per-page toasts.
- Navigation: grouped collapsible rail (collapsible to icons, `[`), mobile drawer + bottom tab bar, quick-add menu, user menu, offline banner; `/settings` hub with search and a sub-navigation.
- Login: two-column page with brand panel, password show/hide.
- My day: KPI tiles; kanban: quiet column headers with stage colour bar, health strip and owner avatar on cards; charts use the token palette; tables share one sticky-header look.
- PWA icons, manifest and offline page in the new palette.

### Changed
- ~770 raw colour classes replaced by semantic tokens; dark mode is now complete.
- e2e `login-and-settings` follows the new settings navigation.

## [0.12.0] — 2026-12-13 — Part 12: hardening and go-live

### Added
- Production start-up guard, security headers, 30 MB body limit, `/api/health/live|ready`, secret redaction for `fz_*`, `whsec_`, `sk-` and `?token=`-style query strings.
- `app.bootstrap` (production first run, no demo data); `app.seed` refuses production.
- `docker-compose.prod.yml` + Caddy (auto HTTPS), `.env.production.example`, backup/restore scripts (`deploy/`), daily verified backups.
- PWA (manifest, icons, offline page, install prompt; service worker never caches `/api`), keyboard shortcuts (N, A, G+key, ?).
- `scripts/loadtest.py` and docs: RUNBOOK, BACKUP_DRILL, SECURITY_REVIEW, LOAD_TEST, API_GUIDE, ADMIN_GUIDE_FA, PARITY.
- +19 hardening tests (364 total).

### Changed
- Next.js 15.1.6 → 15.5.29, postcss override (npm audit: 0 vulnerabilities).
- My day caps the overdue list at 300 and returns `overdue_total`.

### Fixed
- Full analytics rebuild failed above ~32k ids (PostgreSQL parameter limit) — now chunked.
- Dashboard reuses the created-deals rows within one request.

## [0.11.0] — 2026-12-13 — Part 11: forms, surveys, tickets, warranty, AI, public API

### Added
- **Forms (12.1):** builder with field→record mapping, target pipeline/owner, share link, embeddable iframe snippet, webhook intake (Gravity Forms/Porsline/n8n) with secret and mapping; public page `/f/<id>` with honeypot, minimum time, IP rate limit, UTM capture and an **offline queue** that syncs idempotently.
- **Surveys (12.2):** NPS / CSAT / rate-a-colleague / choice / text, SMS link (single use), club reward, low-score follow-up case, results by colleague, dashboard widget «مشتریان ناراضی».
- **Tickets (12.3):** support pipeline, SLA in business minutes with 80 % warning and breach alerts, replies (SMS to the customer) and internal notes, kanban/status sync, auto-close, CSAT on close, report (medians, breach rate, CSAT per agent); customer portal `/support` with SMS login, orders and photo attachments.
- **Warranty (12.4):** serial batches (≤ 5000), printable QR sheet, public activation `/w/<serial>` with OTP, single-activation guarantee under concurrency, expiry, club welcome bonus.
- **AI assistant (12.6):** summary, next action, SMS/proforma drafts, natural-language report questions, finglish name clean-up; provider interface, usage log, per-user switch; never writes business data.
- **Public API & webhooks (12.7):** `/api/v1/open/*` with scoped tokens, rate limit, cursor pagination, `?filter=`/`?expand=`, `Idempotency-Key`; signed webhooks with retries, delivery log, replay, auto-disable; sandbox tenant.
- Migration 0011 (unique sequences) and 0012 (Part 11 tables + 6 permissions for owner/manager), 4 new worker crons, seeded demo data, +60 backend tests (345 total).

### Fixed
- Duplicate `sequences` rows crashed seeding (`MultipleResultsFound`); now unique per (tenant, key). Docker build uses a pip cache and shorter timeouts for flaky networks.

## [0.10.0] — 2026-12-13 — Part 10: analytics, reports, goals, RFM

### Added
- **Facts (SPEC 11.1):** `fact_deals`, `fact_cases`, `fact_stage_moves`, `fact_activities`, `fact_club`; refreshed per record from outbox events and fully rebuilt nightly. Reports read only these tables.
- **Metrics (11.2)** exactly as specified: incoming/won/lost, conversion rate and speed (median/mean), stage conversion and average days from stage history, loss reasons, source performance with prorated cost and ROI, channel net revenue after marketplace commission, activities done and on-time rate, case close speed.
- **Dashboard «نشانگر»** with 17 widgets, per-user order/hide and a published default; **reports** with Jalali periods and buckets, axes (time / users / product group / product × time), drill-down that lists exactly the counted records, favourites, XLSX export and print; amounts follow `deals.see_others_amount` and rows follow visibility groups.
- **Goals** (added / advanced / won deals, activities done; monthly, seasonal, yearly; recurring) with expected-pace line and the 50%-of-period alert; **RFM** nightly scoring, eight segments and a movement report.
- Migration 0010, worker `analytics_nightly` (03:00 Tehran), seeded demo goals, +21 backend tests (285 total).

## [0.9.0] — 2026-12-13 — Part 9: customer club, member portal, Woo coupons

### Added
- **Module 8 club:** program with 4 default tiers and earn rules; auto-enrollment on first paid won deal (or staff/SMS/automation); earn with tier/rule multipliers and first-purchase bonus, pending → available job, FIFO redemption with row locks (wallet / coupon / order discount, min points and max-percent caps, OTP for staff), expiry job with 30/7-day reminders, tiers (immediate upgrade, 12-month lock, one-level downgrade), manual adjustments with reason and manager approval over a threshold, refund handling with debt rows.
- **Coupons:** unambiguous `FH-XXXX-XXXX` codes, validation rules, single use, WooCommerce push (best effort, nightly retry) and "used" marking from synced orders.
- **Referrals** with anti-fraud (already a buyer, shared phone, monthly limit, staff override); **campaigns** and birthday coupons on the nightly job; in-person purchase flow; merge rule (ledgers summed with transfer rows); liability report (JSON/CSV) and dashboard.
- **Portal** `/club` with OTP login (members see only their own data); screens: «باشگاه مشتریان», «فروش حضوری», «تنظیمات باشگاه», club card on the person page.
- Migration 0009, nightly worker `club_nightly` (02:00 Tehran), seeded demo program, members and draft campaign templates.
- Tests: +21 backend (264 total).

## [0.8.0] — 2026-12-12 — Part 8: order sync, Didar facade, migration

### Added
- **Module 10 sync:** eight sources (woo, digikala 1/2, FBD, basalam, snappshop x2, tapsishop) with encrypted config, adapters with a pure `to_canonical`, exactly-once poll loop (`external_ref` unique), person upsert / FBD placeholder, paid marketplace payment, express shipment with a daily counter shared by all platforms, `order.synced` event, Telegram/Bale order and 4-line express messages.
- **Alerting:** 30 minutes of continuous failure, repeat every 2 hours, recovery message; plain-language causes without secrets.
- **Mapping queue:** unmatched products fail the order into a queue; mapping retries the source's failed orders. `manual` / `ignored` orders are never retried.
- **Didar-compatible facade** `/api/v1/didar-compat/api/{contact,deal,activity,product}/...` with hashed API tokens and a call log.
- **Migration from Didar:** idempotent importers (companies, people, products, deals, cases, activities) through `legacy_didar_id`, Didar numbers kept and sequences raised, sync-key recovery from descriptions, verification report with diffs and a 30-record spot check.
- Screens: «همگام‌سازی سفارش‌ها», «مهاجرت از دیدار». Migration 0008, worker cron `sync_tick`, seeded inactive sources.
- Tests: +12 backend (243 total).

### Changed
- Bot announcements skip marketplace orders (the sync module announces them).

## [0.7.0] — 2026-12-12 — Part 7: automation, cadences, assignment, bots

### Added
- **Module 9 engine:** rules with 14 triggers (events and time-based with watermark catch-up, Jalali dates, business days), conditions, 17 actions, wait / wait-until with timeout, retry with backoff, loop guard, per-run action snapshot, dry-run test, run log with retry/cancel.
- **Stage cadences:** per-stage templates that create activities with offsets, conditional and deferred steps (e.g. SMS 2 waits for a tracking code), cancel on stage exit, SMS-sent completes the linked activity.
- **Auto-assignment:** ordered rules, round-robin / weighted / least-open, attendance interface, per-user cap, fallback, preview, log; planned cadence activities follow an owner change.
- **Telegram/Bale bots:** one-time link codes, commands (/today /overdue /noactivity /sms ...), inline done/postpone, morning digest and manager summary, SMS batch control, group announcements (new / express orders), sync outage alert.
- Screens: «اتوماسیون» (rules, runs, cadences), «تخصیص خودکار», «ربات‌ها». Migration 0007, worker crons, seed cadences + custom fields.
- Tests: +23 backend (231 total).

### Changed
- `{kind}.updated` events carry `changes`; `item.became_stagnant/rotten` events; reminders and important notifications can go through bots.

## [0.6.0] — 2026-12-12 — Part 6: SMS

### Added
- **Module 7:** driver interface, Android gateway driver (Local then Cloud), interface-only panel driver, per-line queue with spacing, retries, daily limit, quiet hours, stop-on-error and offline safety.
- Batches with name review, approval threshold, progress and report; inbound rules engine (7 actions) with opt-out; gateway webhook; billing OTP and proforma links now sent through SMS.
- Screens: «پیامک» (inbox, thread, send dialog), batch review page, «تنظیمات پیامک»; SMS button on the person profile.
- Migration 0006, permissions `sms.manage` / `sms.approve`, worker crons, seed templates and rules.

## [0.5.0] — 2026-12-11 — Part 5: products, inventory, documents, payments

### Added
- **Module 6:** product groups and products (18 groups, 28 demo products), stock per warehouse with reservation and deduction when a deal is won, bulk price update with preview.
- Proformas (versions, discount approval, public page with mobile OTP accept) and invoices with installments, payment statuses, an approval queue and reminder automation.
- RTL PDF output (WeasyPrint, Vazirmatn) with an editable template and live preview.
- Screens: «صورت‌های مالی», «محصولات», «تنظیمات مالی», the document workspace, the payments panel on deals, and the public proforma page.
- One shared totals function in backend and frontend, tested against the same fixture.

### Changed
- The Part 3 line total now follows the shared money function. Audit logs skip gateway secrets and accept decimals.
- Docker image needs pango and poppler (rebuild).

## [0.4.0] — 2026-12-11 — Part 4: activities, calendar and health

### Added
- **Module 5:** activity types (13 Farazhonar types), activities with Jalali date and optional time, duration, owner, reminders, required result, outcome, links to a person, company, deal and case (one activity can count for several), recurrence (daily / weekly on days / monthly on a Jalali day / until a date / a number of times), postpone with a counter, soft delete.
- Completing an activity follows SPEC 5.3: result check, next occurrence of a series, follow-up reschedule for contact types, health recompute, and a prompt to plan the next activity for open items left without one.
- Exact overdue, stagnant, rotten and health-score rules (5.4–5.6), wired into the Module 4 cards, filters and detail page, with a nightly recompute.
- Reminder worker (every minute, each reminder sent once).
- Periodic follow-up of people and companies (Module 3) becomes a planned activity.
- Notes with hashtags, @mentions, pinning and attachments; comments and reactions on activities and notes; canned notes.
- Screens: activity form with the owner's day calendar beside it; activities page with list (time tabs with counts, type chips, owner / status / scope filters, advanced filter, bulk done / reschedule / reassign) and calendar (day / week / month, Saturday first, drag to reschedule, drag the bottom edge to change duration); «کارهای امروز من» as the home page; composer, planned activities and timeline on deal, case, person and company pages; settings for activity types and canned notes.
- Migration 0004 (only creates tables); demo activities in the seed.

### Changed
- Health signals and other computed columns are no longer written to the audit log.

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
