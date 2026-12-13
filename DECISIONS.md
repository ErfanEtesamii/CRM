# DECISIONS

Choices made where SPEC.md was silent or ambiguous (Part 0 rule 4). Newest at the bottom of each part.

## Part 1 — setup, Module 1, Module 2 (2026-12-11)

1. **Extra permissions.** Added `visibility.see_all` (used by `visible()` in SPEC 1.3 but missing from the 1.1 list) and `users.manage` (invite/edit/deactivate users; the 1.1 list has no key for it). Owner has both; Manager has both via "all except settings.manage, sync.manage".
2. **System roles** are identified by a `key` column (`owner`, `manager`, `user`). The Owner role's permissions cannot be edited; Owner always passes every check.
3. **"User" role seed** = deals/cases/activities/people/companies manage, `sms.panel`, `deals.mark_won`, `deals.mark_lost`; `reports.view` off (as SPEC says).
4. **Failed-login counter** lives in Postgres (`login_failures`, `login_locks`), not Redis, so it survives restarts and is testable without Redis. Window 15 min, lock 15 min, threshold from `security_settings.max_failed_logins` (default 3). While locked, even the right password is refused.
5. **OTP to mobile at login** is not built yet: it needs the SMS module (Part 6). "Forgot password" shows "ask the administrator" until then.
6. **Access token** carries only user id, session family id and tenant id. Permissions and active status are loaded from the DB on every request (SPEC 1.4). A revoked session family or a deactivated user is refused on the next request.
7. **Refresh rotation:** each refresh revokes the old row and issues a new one in the same family; presenting a revoked refresh token revokes the whole family.
8. **Visibility for team managers:** "managers also see their team" = a team's `manager_user_id` sees items owned by members of that team at level `owner_and_team`. A user with no visibility group is treated as `owner_only`.
9. **Masked rows** (`hidden.see_titles`): `with_visibility_flag()` adds an `is_visible` column; list serializers in later modules call `mask_row()` for rows where it is false.
10. **Audit writer** skips technical fields: `id, tenant_id, created_at, updated_at, search_text, version, password_hash, settings, last_login_at`. Logins are recorded as explicit `login` rows instead. Setting/clearing `deleted_at` is recorded as `delete`/`restore`; a change to `permissions` as `permission_change`.
11. **Audit display rules** come from column `info`: `label`, `labels` (enum → Persian), `bool`, `ref` (FK arrays → names), `attachments` (→ file names), `permissions` (→ Persian permission labels). Plain foreign keys are resolved automatically to the target's `__display__` attribute.
12. **Audit immutability** is enforced twice: no update/delete API endpoints, and a database trigger that raises on UPDATE/DELETE of `audit_logs`.
13. **Audit partitions:** monthly partitions created by `ensure_audit_partition()` (migration creates this and next month; the worker creates next month nightly) plus a DEFAULT partition so an insert can never fail.
14. **Deactivation wizard** works through an ownership registry (`register_owned`). In Part 1 nothing is registered yet (no deals/people exist); Modules 3–5 register people, companies, deals, cases and planned activities. Tests use a test-only `DemoItem` entity.
15. **Filter dates:** values may be ISO (`2026-11-22`) or Jalali (`1405/09/01`, any year < 1700 is treated as Jalali). `after` means "on or after" to match the Persian chip «مساوی یا بعد از». `last_n_days`/`next_n_days` include today. `older_than_days` on a datetime field compares with `now - n days`; on a date field with `today - n`. All day boundaries are Tehran local days converted to UTC.
16. **`me`** is accepted as a value for `user` fields in filters and resolves to the current user.
17. **Custom field values** are stored under the definition id; the filter key is `<entity>.custom.<key>`. Fields limited to some pipelines are only validated for those pipelines.
18. **Search** ranks exact code/phone match = 3, prefix = 2 + similarity, otherwise trigram similarity. Providers are registered per entity by later modules (people, companies, deals, cases, products). In Part 1 the endpoint exists but has no providers, so it returns nothing.
19. **Notifications:** live updates use Server-Sent Events polling the DB every 5 s (simple, no extra infrastructure). Telegram/Bale/email transports are pluggable; until the bot framework exists (Part 7) chosen channels are recorded as `channel:pending`.
20. **Outbox dispatcher** retries with backoff `min(5·2^attempts s, 1 h)` and marks an event dead after 8 attempts (the dead-letter view is `outbox_events where dead`). It also publishes each processed event to Redis channel `events:<type>` when Redis is available.
21. **Sequences** start values: deal 7465, person 10146, invoice 103, proforma `Q-24`, club_member `FH-100001`, user code 1001; others 1. The migration importer (Part 8) will raise them above Didar's maximums with `set_floor()`.
22. **Holidays:** the seed contains only fixed solar holidays for 1405–1406. Lunar holidays change every year and must be added in Settings → calendar (API ready; UI screen comes with Module 5's calendar).
23. **shadcn/ui:** small components with the same API shape are written locally in `frontend/components/ui` instead of running the shadcn CLI, to keep the skeleton lean. They can be swapped for generated shadcn components later.
24. **Font** is bundled from the `@fontsource-variable/vazirmatn` npm package (no Google Fonts request at runtime, works offline in Iran).
25. **Dependency versions** are pinned to the versions the tests passed with (Python 3.12+ / tested on 3.13; FastAPI 0.167, SQLAlchemy 2.1, Next.js 15.1).

## Part 2 — Module 3 (people and companies)

26. **File storage:** imports and exports are stored through a small `app/shared/storage.py` interface backed by a local folder (`STORAGE_DIR`, a Docker volume). The MinIO/S3 backend is added in Part 3 together with attachments; callers will not change.
27. **Phones, emails and addresses** of people and companies share the tables `person_phones`, `person_emails` and `addresses`, each with `owner_type` (`person`/`company`) + `owner_id`, so companies reuse the same child tables as the spec says.
28. **Groups:** `person_groups` has an `entity` column (`person`/`company`); `person_group_members` holds members of both. Seeded with the 11 person groups from Didar plus 4 company groups (مشتریان سازمانی، بانک‌ها، دانشگاه، صنعت فولاد).
29. **Duplicate scores:** phone 100, company national ID 100, email 90, similar name (trigram ≥ 0.6) 60 — the name signal counts only in the same city or the same company (company names ≥ 0.85 count alone). UI create is blocked only by score 100; email/name matches create `merge_candidates`.
30. **New permission `people.create_duplicate` («ثبت شخص تکراری»)** for "add as new anyway". Owner and manager have it; user does not. Forced creation marks the number as shared (`is_shared`) on every record that has it.
31. **API/sync upsert** (`POST /people/upsert`, `source=api|sync|import`) returns the existing person on a score-100 match, but never on a shared number; a shared number yields a score-60 candidate instead. The audit row is badged API.
32. **Finglish names:** a dictionary of common Iranian first/last names plus letter rules converts Latin names to Persian; the original stays in `name_raw`. Editing the display name locks it (`display_name_locked`) so later syncs never overwrite the staff correction.
33. **Placeholder people:** `system_key` marks system records (`digikala_fbd` = «سفارشات انبار دیجی‌کالا»). They cannot be deleted or merged away (only kept as survivor), and are excluded from the deactivation wizard.
34. **Merge:** chosen fields copy from the loser; empty survivor fields are filled from the loser; VIP is OR-ed; custom fields union (survivor wins). Children are re-pointed through a registry (`register_child`) that Modules 4–10 fill in (deals, cases, activities, notes, SMS, invoices, tickets); `register_merge_hook` lets Module 8 sum club points. Both records get a `merge` audit row; the loser is soft-deleted with `merged_into_id` and its old URL returns `{merged_into_id}` so the UI redirects. Other open candidates that involve the loser are removed (the nightly scan recreates real ones).
35. **Periodic follow-up:** Module 3 stores the rule and computes `next_due_at` (10:00 Tehran on the due day; months are Jalali months). It emits `followup.scheduled` / `followup.cancelled`; Module 5 (Part 4) creates/cancels the actual activity from those events and calls `contact_activity_done()` when a call/meeting/message is completed.
36. **Customer 360** lives in `customer_stats`, filled by registered providers (deals, invoices, orders in later parts) on `deal.won`, `invoice.paid`, `order.synced` and nightly. Until then every value is 0. Club tier and RFM segment show "—" until Parts 9–10.
37. **Import undo** deletes the rows the job created (people and companies created on the way). Rows the job *updated* keep their new values; the history tab shows what changed. Updated rows are not tracked for undo.
38. **Dry run** runs the exact import code inside one transaction that is rolled back (each row in a savepoint), so its counts equal the real run. The real run commits every 100 rows for the progress bar.
39. **Background jobs:** `app/core/jobs.enqueue()` sends import/export jobs to the arq worker; with `JOBS_INLINE=true` (tests, single-process dev) they run inside the request.
40. **Exports** are kept 30 days, then the nightly job deletes the file and marks the row expired. Users see their own exports; `settings.manage` sees everyone's. Creating and downloading an export are both audited; creation emits `export.created` (security notification if enabled).
41. **Bulk actions** «ارسال پیامک» and «عضویت در باشگاه» are visible but disabled until Parts 6 and 9 (the API answers 501). People have no tags in the spec's data model, so "add tag" is covered by groups. Bulk owner change/VIP/delete on more than one record needs `bulk.edit`.
42. **Custom fields in filters:** `filter_engine.SYNC_HOOKS` refreshes runtime custom-field filter fields before the filter-field list, describe, saved views and list queries.
43. **Alembic autogenerate** now ignores `audit_logs_*` partitions and `test_demo_*` tables (it had proposed dropping the partitions).

## Part 3 — pipelines, deals and cases

44. **One core for deals and cases:** both are rows in `pipeline_items` (`kind` = deal/case) with shared stages, history, people, links and pins. Deal-only fields (amount, probability, lines, payment status, won/lost) are empty for cases.
45. **`move_stage` is the only way an item changes stage** (kanban drop, edit form, bulk, API, pipeline/stage deletion). It writes `stage_history`, resets `stage_entered_at` and emits `item.stage_changed`. Only open items move. Moving to another pipeline is allowed if the kind matches.
46. **Probability:** a deal takes the stage's default probability on each move (only when its pipeline uses probability), unless a user set it by hand since the last move (`probability_manual`).
47. **Won/lost/reopen:** won and lost need `deals.mark_won` and `deals.mark_lost`. Lost needs a reason. Reopen needs the permission matching the previous status. If a deal is won while it still has planned activities, the API asks the user to confirm (cancel or keep them) through `register_open_activities` / `register_close_activities`. Module 5 fills these in; until then the list is empty.
48. **Health flags are a stub until Part 4/5.** The columns exist. «راکد» (stagnant) counts from `stage_entered_at` against the stage's `stagnant_days`. «فاسد» (rotten) counts from `last_activity_done_at`, or `created_at` if there is none, against the stage's `rotten_days`, or the pipeline's `global_rotten_days` if the stage has none. A nightly job (02:45) recomputes them, and `register_health_provider` lets Module 5 add rules.
49. **Deleting a stage** is a soft delete. Its items must be given a target stage. Only open items get a history row. The last stage of a pipeline cannot be deleted.
50. **Deleting a pipeline** archives it and never drops data. Its items are moved to another pipeline, or archived along with it. The last pipeline of a kind cannot be deleted.
51. **Deal amount:** if the deal has lines, the amount is the sum of the lines unless a user typed an amount (`amount_manual`). `DealLine.product_id` has no foreign key until Module 6 (products).
52. **Amounts in board, list and forecast sums** include only rows the user may see. Without `deals.see_others_amount`, the sum covers only the user's own deals. Hidden rows with `hidden.see_titles` show a masked title.
53. **The quick filter** (owner, tag, source, today, stagnant, rotten…) is converted into ordinary filter-engine nodes, so saved views and the advanced filter use the same path.
54. **The last-used pipeline** is stored per user in `user.settings["last_pipeline"][kind]`.
55. **Lookups** (lost reasons, sources) need `settings.manage`. Any user can create tags. Default lost reasons, sources and tags are seeded. The seeded lists are my choice and can be changed in settings.
56. **Seeded pipelines:** «سفارشات» and «سرنخ تازه» follow Didar's stages. The stages of تیم فروش, the three باشگاه pipelines, فعال‌سازی گارانتی, دریافت کاتالوگ and تسویه فاکتورهای سازمانی are **my invention**, and you should review them.
57. **Converting a case to a deal** links the two, moves the case to «معامله ایجاد شد» (the stage is created if missing) and closes it.
58. **Won deals count toward customer-360 LTV** until invoices exist (Module 6).
59. **Placeholders:** bulk SMS (501, until Part 6), the club box and the payment buttons on the deal page (Parts 6/9), and the activity/note composer on the timeline (Part 4). The timeline already shows the audit trail and stage moves.
60. `Person.source_id` still has no foreign key to `sources`. It will be added in a later migration after checking existing data.

## Part 4 — activities, calendar and health signals

61. **One activity, several items:** SPEC 5.1 has a single `item_id`. I added `extra_item_ids` (array) so one activity can count for a deal and a case at the same time (SPEC 5.7). Health checks both fields.
62. **Stored times:** `due_date` + `due_time` are Tehran local values. `due_at` (UTC) is derived from them for sorting, reminders and `next_activity_at`. An activity with no time uses 09:00 Tehran.
63. **Overdue, stagnant, rotten and health score** follow SPEC 5.4–5.6 exactly. Stagnant and rotten mean *more than* N whole days, which replaces the Part 3 stub's "N days or more". Closed, won and lost items have no warnings and no score (`health_score = NULL`).
64. **Health is recomputed** on every activity create, complete, edit, postpone, reschedule and delete, on every stage move and status change, and nightly at 02:45. These computed columns, plus `due_at`, are not written to the audit log, because they are not user edits.
65. **Recurrence** uses a small Jalali-aware subset of RRULE: `FREQ=DAILY|WEEKLY|MONTHLY`, `INTERVAL`, `BYDAY` (weekly), `BYMONTHDAY` (Jalali day of month), `UNTIL`, `COUNT`.
    - A monthly day that does not exist in a short month uses the last day of that month (31 Shahrivar → 30 Mehr).
    - Only one open occurrence exists at a time: completing it creates the next one, copying the reminders.
    - An occurrence completed late never creates a new one in the past; the series skips ahead to today.
    - Skipping holidays is not implemented yet (SPEC calls it optional).
66. **Editing a series:** «فقط همین» changes only this occurrence; the next one is still built from the series template. «این و بعدی‌ها» makes this occurrence the new template. Deleting with «following» stops the series.
67. **Postpone** offers 1 hour, 3 hours, 1 day, 2 days and 1 week. Hours on an activity with no time move it to the next day. Postponing re-arms the activity's reminders. Three or more postpones show a badge.
68. **Reminders** are checked every minute; each one is sent once (`sent_at`). In-app delivery works now. Telegram and Bale are marked `pending` until the bot framework (Part 7), and SMS to the owner until Module 7.
69. **Periodic follow-up (Module 3):** each active rule has exactly one planned activity with `source=followup`, due on `next_due_at` and created through the `followup.scheduled` event; cancelling the rule removes it. Completing a contact-type activity, or the follow-up activity itself, reschedules the rule.
70. **Who may edit an activity:** its owner, its creator, or anyone with `activities.manage`. Assigning an activity to someone else also needs `activities.manage`.
71. **Who may see an activity:** the activity list follows the user's visibility level for **deals**, plus anything the user created. On a person, company, deal or case page, anyone who can see that record sees all its activities and notes. This is my choice, because SPEC lists no activity visibility entity.
72. **Winning a deal with planned activities:** «لغو شوند» (cancel them) soft-deletes them and «بمانند» (keep them) keeps them.
73. **My day** puts an activity in only one box: overdue (including today's hours that have passed) or today. The goals box waits for Module 11. The club box shows birthdays of VIP people the user owns.
74. **Notes** link to at least one person, company or item. Hashtags are taken from the text, and @mentions are sent as a list of user ids from the picker. Comments go on activities and notes; reactions are a fixed set of four emojis. Attachments are stored like other files (`attachments/<tenant>/<id>`), with a 20 MB limit.
75. **The 13 seeded activity types** are from SPEC. Their icons, colours, the outcome lists (answered / no answer / busy …) and which types count as "contact" are my choice and can be changed on «انواع فعالیت». I seeded 3 sample canned notes.
76. The home page is now «کارهای امروز من» (My day). The sample filter builder that used to be on the home page was removed.
77. **New permission `discounts.approve`** («تأیید تخفیف بالا») goes to the owner and manager roles; the `user` role also gets `proformas.manage` so salespeople can write proformas. Invoices need `invoices.manage`; converting a proforma by staff uses `proformas.manage`. Migration 0005 only appends to the system roles.
78. **Money arithmetic** lives in `app/core/money.py` and `frontend/lib/money.ts`, checked against one fixture (`tests/fixtures/totals_cases.json`). Per line: net = round-half-up(max(gross − discount, 0)), tax = round(net × tax% / 100), line total = net + tax. Document: total = subtotal − document discount + tax + shipping. The Part 3 deal line total now uses this same function.
79. **Warehouse by deal source:** a source name containing «خراطی» → Isfahan, containing "fbd" → Digikala FBD, otherwise Tehran. `custom.warehouse` on the deal overrides it.
80. **Reserved stock** is recomputed from the lines of open deals. Winning a deal with short stock warns (notification) but never blocks.
81. **Discount approval:** a document whose highest discount % is above the threshold (default 10, editable) stays «در انتظار تأیید» until someone with `discounts.approve` approves it.
82. **Proforma versions:** a sent proforma is frozen; «نسخه جدید» creates version n+1 and marks the old one superseded. The public link never changes and always shows the latest version. A proforma is hidden (404) until it is sent.
83. **Public accept** needs name + mobile OTP (5 minute TTL, 5 attempts, 60 second cooldown). `dev_code` is returned only outside production; in production without an SMS sender it answers 503. Accepting uses `planned_action="keep"`, syncs the deal lines and amount to the accepted version, creates the invoice and the payment schedule, and (if «accept = won» is on) wins the deal.
84. **Numbers:** invoice numbers are assigned at creation and never reused, so a draft invoice consumes a number. Proformas use Q-24, Q-25….
85. **Payments:** without `payments.approve`, «mark paid» goes to a claim queue and counts only after approval. Payment status per item and invoice is unpaid / partial / paid.
86. **Payment automation:** one «پیگیری واریزی» activity per payment, created when the due date is within N days/weeks (setting); paying closes it. The day after the due date the payment becomes overdue and the owner is notified. Reminder SMS is emitted as an `sms.requested` event until Module 7 sends it.
87. **WooCommerce stock sync** is a stub (`STOCK_SOURCES`) until Part 8. The real payment gateway is interface-only; a Mock driver is used in tests and development.
88. **Gateway secrets** are masked on read, never written to the audit log (`gateway_config` is a technical field) and a masked value sent back keeps the stored secret.
89. **Bulk price update** changes only the catalog, never existing documents or deals. A product used in a deal or document is deactivated instead of deleted.
90. **Demo catalog** names, codes and prices are invented. The seller's legal information is left blank for the owner to fill in on «تنظیمات مالی».
91. **PDF safety:** the template renderer fetches only `data:` URIs and the bundled fonts (no network, no local files), against SSRF.
92. `deal_lines.product_id` foreign key is created NOT VALID so existing rows are left untouched.
93. **One sender per line** is a worker tick (every ~5 s) that locks the line row, honours `last_send_at` + `send_interval_sec` and sends at most one message, instead of a long-lived coroutine. Same guarantee, survives restarts.
94. **Offline-safe:** a local-only Android gateway needs no internet (`needs_internet` false). When the check fails the tick returns "offline" and the attempt counter is not touched.
95. **Billing hook vs events:** billing's proforma link and OTP go through `billing.SMS_SENDERS` (OTP priority 10, link 5); the `sms.requested` subscriber handles only `payment_reminder`, so nothing is sent twice. With no line configured the hook does nothing.
96. **Marketing flag and quiet hours:** only messages flagged marketing respect opt-out and quiet hours (default 22:00–08:00 Tehran); OTP and transactional messages are exempt.
97. **Opt-out words** in an inbound message: «لغو», «11», «لغو۱۱», «stop» set `sms_opt_out` on that number.
98. **Config secrets** (`driver_config`) are masked on read, excluded from the audit log; encryption at rest is deferred.
99. **Panel driver** (Modir Payamak and similar) is interface-only: posts to the configured `api_url`; verify against the provider at deployment.
100. **call_url action** refuses private, loopback and link-local addresses (SSRF guard).
101. **`club.join_requested`** event is emitted by the club_join action; Part 9 subscribes.
102. **New permissions** `sms.manage` (lines, templates, rules, settings) and `sms.approve` (batch approval), given to owner and manager by migration 0006. New setting `public_base_url` replaces `{BASE_URL}` in SMS text.
103. **Webhook** `POST /sms/webhook/{line_id}/{token}`: the random token is generated into the line's config; no login; duplicates are ignored by provider id.
104. **Batch lifecycle:** draft → (awaiting_approval) → approved → sending → done; pause/stopped_on_error keep unsent messages queued. «ارسال همه» is the only start. Name review also sets the person's display name and uses it as the greeting.
105. **Seed:** both lines are inactive with empty config until the owner enters the gateway address; Didar-style sample templates are invented and converted with `convert_didar`.
106. **Idempotency keys:** `evt:<event_id>:<entity_id>` for events; `time:<source>:<id>:<key>` and `overdue:<activity_id>:<due_at>` for scheduler fires; unique `(rule_id, dedupe_key)`.
107. **Assignment:** creation counts as both «created» and «pipeline_entered». Attendance sits behind `AttendanceProvider` (default: everyone present) until the attendance system is wired.
108. **manual_batch SMS** joins the daily review batch «پیامک‌های خودکار <date>» immediately; use auto mode with a delay for later sends. Marketing SMS later than 24h is skipped.
109. **Cadence express condition** uses the deal custom field `shipping_type`; SMS 2 uses `tracking_code` (seeded custom fields).
110. **Later-module actions** (club points/coupon/enroll, proforma, survey) only emit `*.automation_requested` events; Parts 9-11 subscribe.
111. **Bot webhook** is single-tenant (first tenant), secret in `bot_webhook_secret`. Link codes are hashed, single-use, 15 min.
112. **Run status «cancelled»** added to the spec's list. Reminder channel hooks return None for «not linked» (stays `:pending`).
113. **UI builder** edits trigger/conditions/actions as validated JSON with the dry-run test; a drag-and-drop visual builder is left for polish.
114. **Adapters are written from public API knowledge, not recorded traffic.** Field names are tolerated through alternatives; each adapter must be verified against recorded real responses of the existing Order Sync service before go-live (fixtures to replace the synthetic ones in tests/test_sync.py).
115. **Facade envelope** `{Response, ErrorCode, Message, IsSuccess}` and endpoint names follow Didar's public API as remembered; confirm with real request samples (contract tests).
116. **Source config** is Fernet-encrypted (key derived from `jwt_secret`); secrets are masked on read and a masked value sent back keeps the stored one.
117. **Express counter** is shared with the bot announcements (`BotCounter`, Tehran day); sync deals are announced only by `order.synced`.
118. **Unmapped products never fall back to a placeholder:** the order fails into the mapping queue; mapping retries failed orders of that source. SnappShop `sku "0"` without a title is looked up on the vendor products endpoint, else becomes `SNAPP:<id>` (unmapped).
119. **Migration** sets won/lost status directly (no stock or club side effects), keeps Didar numbers and raises sequences; person phone collisions are reported, not merged. Spot-check rows are compared on title and amount only.
120. **Commission %** is stored per source for the analytics part; not applied to amounts here.
121. **Earning requires full payment** (paid ≥ 99% of the lines net); spend and points use lines net of discount, without shipping or tax. The earn source key includes `won_at`, so reopen + re-win earns again while duplicate events do not.
122. **Channel** is derived: pipeline «حضوری» → in person, «سازمانی» → B2B, marketplace `external_ref` prefix → that marketplace, otherwise website.
123. **Refunds after spending** leave a negative "debt" row repaid from the next earnings; pending points are simply cancelled.
124. **Staff redemptions need the customer's OTP**; adjustments need a reason and manager approval above the threshold (default 5000 points).
125. **Portal is single-tenant** (default tenant) and the OTP endpoint answers identically for non-members. Staff screens live at `/club-admin`, the portal at `/club`.
126. **Referral anti-fraud** checks existing buyer, shared phone and monthly limit; address and device checks are not possible with current data.
127. **Woo coupon push is best effort**; failures retry nightly. Fixed amounts are sent as toman-converted values (assumption to confirm against the store currency).
128. **Review bonus** is exposed as `award(..., "review")` for the review module (Part 12). Highest of tier/rule multipliers applies (not their product); the first-purchase rule multiplies on top.
129. **Reports read facts only.** Deal/case facts are upserted per event and rebuilt nightly; amounts are converted to rials with the stored rate at refresh time. Aggregation happens in Python over the filtered fact rows so Jalali buckets, weeks (Saturday start) and period edges are exact.
130. **Drill-down equals the bar:** each report keeps the record ids of every cell and the drill endpoint re-runs the same report, so counts cannot diverge.
131. **Source cost** for a period is the monthly cost prorated by the days of each Jalali month covered; ROI = (net revenue − cost) / cost, empty when the cost is zero. Revenue is net of marketplace commission.
132. **Stage conversion** counts distinct deals entering a stage in the period and those that later moved to a higher-order stage of the same pipeline; average days uses the time spent in the stage being left.
133. **RFM** scores 1..5 by quintile position among people with at least one won deal (ties share the lowest rank; recency reversed). F and M use the last 365 days, M is net amount. «از دست رفته» (R=1, F=1) is evaluated before «خوابیده» so it is reachable. Segment changes are logged for the movement report.
134. **Goals:** periods are Jalali months aligned to the start date; the alert fires once per period when at least half has elapsed and less than 40% of the target is reached, notifying the scope user, their team manager and the creator.
135. **Dashboard widget «مشتریان ناراضی»** is empty until the survey module (Part 12) exists. Reports need `reports.view`; creating goals and publishing the default dashboard need `settings.manage`.
137. **SLA clocks run in business minutes** (09:00–17:00 Tehran by default, Friday and the `Holiday` table closed); a ticket created at night starts counting at the next opening. Targets per priority live in the default `SlaPolicy`.
138. **SLA warning at 80 %** of the wall-clock span between creation and the due time; breach at 100 %. Each flag fires once, notifies the owner and the manager of the owner's first team.
139. **Ticket = case** in the pipeline «پشتیبانی»; the display number is the case number. Moving the card on the kanban syncs the ticket status and the other way round. Closed tickets are final: a customer reply is refused (they open a new one).
140. **Customer reply** reopens a *resolved* or *waiting* ticket (→ in progress) but never changes a *new* one. Resolved tickets auto-close after `auto_close_days` (default 3) unless the customer wrote after the resolution.
141. **Support/warranty portals use a generic customer OTP** (`typ: "customer"` token, 12 h) over the club OTP table with purposes `support` and `warranty`; the OTP endpoint answers identically for unknown numbers. Portal tokens are rejected on staff routes and vice versa.
142. **Ticket attachments:** photos only (jpg/png/webp), 5 MB each, 5 per message, stored under `tickets/<id>/<uuid>`; files are served only to staff with access or to the ticket's own customer.
143. **Web-form spam** is acknowledged silently (the bot sees success, nothing is created): honeypot, minimum fill time, per-IP hourly limit. The limit counts every attempt of the IP including blocked ones. `client_id` makes the offline queue idempotent.
144. **Survey links are single-use** with a 30-day expiry. A low score (≤ threshold, default 2) opens a follow-up case «پیگیری نارضایتی» assigned to the manager of the rated colleague's team. The club reward is paid only to existing members (a survey never enrols anyone).
145. **NPS** = %promoters(9–10) − %detractors(0–6), rounded; passives 7–8 are counted but not scored. The dashboard widget «مشتریان ناراضی» counts low-score answers per colleague.
146. **Warranty serials** are `XXXXX-XXXXX` over an alphabet without 0/O/1/I/L, unique per tenant, up to 5000 per batch. Activation locks the serial row, so two simultaneous scans activate once. Public lookups show only a masked name and mobile. Expiry uses Jalali months from the purchase date; the welcome bonus (default 100 points) goes to the club.
147. **AI is read-only by construction:** it only returns text/JSON; the single row it writes is `ai_logs`. Prompts are built from records loaded through the asker's visibility, amounts follow `deals.see_others_amount`. «Ask» results are validated (`report` must exist, the filter must compile) and re-run with the asker's own permissions. The provider is an interface (`fake`, OpenAI-compatible); the key is stored encrypted and never returned.
148. **Open API** lives only under `/api/v1/open/*` with `fz_live_…`/`fz_test_…` bearer tokens (sha256 stored). Scopes are `resource:read|write` (wildcards `*:read`, `*:write`); write never implies read. The token acts as its user, so visibility and permissions of that user apply. Rate limit: sliding 60-second window per token, in memory per process (a second backend instance would double the allowance; revisit when scaling out).
149. **Idempotency-Key** (24 h per token): same key + same request replays the stored response with `Idempotent-Replayed: true`; same key with another body → 409. Deals/cases additionally dedupe by `external_ref`.
150. **Webhooks:** header `X-Faraz-Signature: t=<unix>,v1=<HMAC-SHA256 of "<t>.<body>">` (10-minute tolerance), events fan out from the outbox, retries after 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 8 h, 8 h and are marked dead after 24 h; 100 consecutive failures disable the subscription and notify its creator. URLs must be `https` and pass the SSRF guard. The signing secret is shown once.
151. **Sandbox:** a separate tenant with a few fake people/deals and `fz_test_` tokens; a sandbox token can never read the real tenant.
152. **Production start-up guard** (`core/hardening.py`): in `ENVIRONMENT=production` the backend refuses to start with a JWT secret < 32 chars or weak, the default owner password, CORS with localhost or `*`, a non-https `PUBLIC_BASE_URL`, or `JOBS_INLINE`. Failing loudly beats running insecurely.
153. **Security headers + body limit:** nosniff, X-Frame-Options DENY, referrer and permissions policies, `no-store` on `/api/` (except `embed.js`), HSTS only in production; request bodies over 30 MB get 413. Only `/f/:id` may be framed (embedded forms).
154. **Health endpoints:** `/api/health/live` (process) and `/api/health/ready` (DB, migrations at head, Redis; 503 otherwise). Caddy/compose healthchecks use them.
155. **First run in production** is `python -m app.bootstrap` (tenant, roles, sequences, holidays 1405–1407, activity types, owner from env, no demo data). `app.seed` refuses to run in production.
156. **Service worker never caches `/api`**; it caches only the static shell and an offline page, so stale business data can never be shown.
157. **npm override** pins postcss ≥ 8.5.35 under Next (audit fix) and Next is 15.5.29.
158. **My day** shows at most 300 overdue items plus the true `overdue_total` (a worst-case owner had 9,109 overdue rows; the list took ~1 s).
159. **Analytics full rebuild is chunked** (3,000 ids per query) to stay under PostgreSQL's 32,767-parameter limit; the dashboard memoizes `deals_created` per request session.
160. **Backups:** daily 23:30 UTC, pg_dump custom + files tar + sha256, verified with `pg_restore --list`; restore is destructive and requires `CONFIRM_RESTORE=yes`.
161. **UI language = AttendanceHub tokens** (`frontend/app/tokens.css` copied from the hub): dark default, light equal citizen; amber accent only for primary actions and the active state. Components use semantic Tailwind colours; raw palette classes are forbidden (`npm run lint:colors`).
162. **Navigation** is grouped (کار روزانه، فروش، ارتباط، مشتریان، تحلیل، مدیریت); all settings pages moved under the `/settings` hub (URLs unchanged). Mobile gets a drawer and a bottom tab bar.
163. **Global toast:** `useToast()`; `useFlash()` keeps the old `setToast(text)` call sites working (text ending in a success verb shows as success, anything else as an error).
164. **Chart colours** come from tokens (amber, teal, brand, purple, blue, green, orange, red) so they follow the theme.

## Review 1, part A (2026-12-13)

165. **Pins reuse the pipelines-module `pins` table** (`entity_type`/`entity_id`, already used for pinned deals/cases) instead of a new table — person/company pin just adds `entity_type="person"|"company"`.
166. **Display currency is a single app-wide setting** (`billing_settings.display_currency`, default toman), applied by `money()`'s default argument and synced once per session from `<AppLayout>` via `setDisplayCurrency()` — not threaded through every component as a hook, since it is a per-tenant preference that changes rarely, not per-render state. Printed invoices/quotes keep formatting their own amounts server-side and are unaffected.
167. **`<Num>` wraps every rendered number in `<bdi dir="ltr">`** so Persian digits never reorder against neighbouring neutral punctuation (the "·" bug); `normalize_fa_display()` (char unification only, no digit/case folding) is used for stored names/titles, separate from the existing `normalize_fa()` used for search text.
168. **WooCommerce stock sync** matches products by SKU first, then `marketplace_codes.woo`, and only touches products with `manage_stock` set; it is skipped (not an error) when the woo source is inactive or has no `base_url` configured.

## Review 1, part B (2026-12-13)

169. **Scoped Part B down on the user's confirmation**: did all 10 UI items, but skipped Playwright `toHaveScreenshot` baselines and the `docs/screens/before`/`after` folders (verified instead via `tsc --noEmit`, `npm run lint`, and a dev-server compile/smoke check — no Postgres in this sandbox, so pages were only reachable up to the login screen).
170. **`Chart` (components/analytics/chart.tsx) keeps its existing `{type, labels, series, onPick}` props** and is now an ECharts wrapper internally, so its one call site (the report page) needed no changes. The shared theme lives in `components/charts/theme.ts` and resolves CSS custom properties to literal colours at render time, since ECharts cannot consume `var(--token)` strings directly.
171. **Club dashboard got only the tier donut** (members-by-tier, data already in `GET /club/dashboard`); the monthly-joins line and members-vs-non-members revenue bars need a backend aggregation that does not exist, so they were left as a follow-up rather than invented client-side from unrelated data.
172. **Side-rail auto-collapse is per page-type, not global**: a separate localStorage key (`faraz-rail-work`, default collapsed) is used on `/deals`, `/cases`, `/forecast`; everywhere else keeps the existing `faraz-rail` key (default expanded), so a user's choice on one doesn't flip the other.
173. **Kanban/card redesign kept native HTML5 drag-and-drop** (dnd-kit touch support is Part C item 23); the "drag starts after 6 px" nuance from the review is approximated by the browser's own drag threshold rather than reimplemented.

## Review 1, part C (2026-12-13)

174. **Scoped Part C down on the user's confirmation**: did item 2 (split `item-detail.tsx`) and item 3 (lint guards) fully, and item 4 (Didar audit) from reading the code without a live backend; skipped item 1 (dnd-kit touch drag), item 5 (new Playwright e2e) and item 6 (Lighthouse/axe) since all three need a live backend + browser this sandbox does not have.
175. **`item-detail.tsx` split kept the orchestrating page as the single owner of server state** (queries, `patch`/`call`, modal-open flags); every extracted sub-component takes plain props and callbacks rather than its own queries, except the few that already had independent `useQuery` calls before the split (`ClubCard`, `OpportunityProfile`'s `StageTimes`, `CustomFieldsCard`'s field defs) — splitting those further would have meant prop-drilling query results through components that don't otherwise need them.
176. **`field.tsx`/`pickers.tsx` extracted as shared primitives but not yet wired into the person/company profile pages** — the review asked for reuse there too, but that would touch profile pages outside this part's stated scope (splitting `item-detail.tsx`); left as a documented follow-up rather than expanding scope mid-task.
177. **`docs/DIDAR_AUDIT.md` is organised by `DIDAR_FEATURES.md`'s own sections/tables, not line-by-line**, since most of that document's 218 lines are prose description rather than one discrete feature per line; every distinct feature or rule mentioned in it is still covered as its own row.
