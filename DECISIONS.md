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
