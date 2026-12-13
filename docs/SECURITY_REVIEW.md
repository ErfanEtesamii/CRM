# Security review and dependency audit (Part 12)

## Dependency audit (2026-12-13)
- Backend: `pip-audit -r requirements.txt` — no known vulnerabilities.
- Frontend: `npm audit` (including dev) — 0 vulnerabilities, after upgrading Next.js 15.1.6 → 15.5.29 and forcing postcss ≥ 8.5.35 (`overrides`).
- Re-run both before every release.

## OWASP Top 10 (2021) mapping
| Risk | What we do | Evidence |
|---|---|---|
| A01 Broken access control | permissions (`can`) + visibility groups on every query (`visible`); tenant mixin; Open API scopes; sandbox tenant isolated | `test_visibility.py`, `test_ai_api.py` (scopes, sandbox), `test_tickets_warranty.py` (portal sees only own) |
| A02 Cryptographic failures | salted password hashes (`core/security.py`); API tokens and webhook secrets stored hashed/encrypted; HTTPS + HSTS in production | `test_auth.py`, `test_hardening.py` |
| A03 Injection | SQLAlchemy parameterised queries only; filter engine whitelists fields/operators; React escapes output | `test_filter_engine.py`, `test_hardening.py` |
| A04 Insecure design | rate limits on login/OTP/public forms; honeypot; idempotency keys; destructive actions require confirmation | `test_forms_surveys.py`, `test_ai_api.py` |
| A05 Misconfiguration | start-up guard refuses weak/default secrets, localhost CORS, http base URL, inline jobs; security headers; only Caddy exposes ports; `seed` refuses production | `test_hardening.py` |
| A06 Vulnerable components | audits above | this file |
| A07 Auth failures | lockout/rate limit, short access tokens + refresh, sessions listable/revocable, IP restriction setting | `test_auth.py` |
| A08 Integrity failures | webhooks signed (HMAC-SHA256 + timestamp tolerance); lockfiles committed; backups checksummed | `test_ai_api.py`, `deploy/backup.sh` |
| A09 Logging failures | audit log on audited models; secrets/tokens/OTP/query secrets redacted by the logging filter | `test_audit_and_deactivate.py`, `test_hardening.py` |
| A10 SSRF | `safe_url` blocks private/loopback/metadata addresses for webhooks, SMS gateway and sync URLs; https required for webhooks | `test_ai_api.py`, `test_sms.py` |

## Other controls
- Request body limit 30 MB (413); `Cache-Control: no-store` on API responses; `X-Frame-Options: DENY` except the public form page; service worker never caches `/api`.
- Tests never send real SMS or call real marketplace APIs (fakes only).

## Known residual risks / to do on the real environment
- No external penetration test was performed; this is a code-level review.
- TLS/headers should be re-checked from outside once the domain is live (e.g. securityheaders.com, ssllabs).
- 2FA for staff is not implemented (not in the SPEC); recommended for owner/admin accounts later.
