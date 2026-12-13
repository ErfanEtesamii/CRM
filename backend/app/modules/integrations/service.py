"""Module 12.7 — API tokens (scoped, rate-limited), idempotency, webhook fan-out/delivery/retry, sandbox tenant."""
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta

from sqlalchemy import delete, select

from app.core.base import utcnow
from app.core.events import subscribe
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.identity.service import Conflict
from app.modules.integrations.models import ApiToken, IdempotencyKey, WebhookDelivery, WebhookSubscription

log = logging.getLogger(__name__)

RESOURCES = ["people", "companies", "deals", "cases", "pipelines", "activities", "notes", "products", "invoices", "payments", "sms", "club", "forms",
             "tickets", "users", "custom_fields"]
SCOPES = [f"{r}:{m}" for r in RESOURCES for m in ("read", "write")]
TOKEN_PREFIX = {"live": "fz_live_", "test": "fz_test_"}

# Public event name -> internal event types that produce it (None = same name).
WEBHOOK_EVENTS = ["person.created", "person.updated", "company.created", "deal.created", "deal.stage_changed", "deal.won", "deal.lost", "case.created",
                  "case.closed", "activity.completed", "sms.received", "form.submitted", "club.points_earned", "club.coupon_issued", "club.joined",
                  "ticket.created", "ticket.status_changed", "survey.responded", "warranty.activated", "payment.paid", "invoice.issued"]


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def validate_scopes(scopes: list[str]) -> list[str]:
    out = []
    for s in scopes or []:
        if s == "*:read":
            out += [f"{r}:read" for r in RESOURCES]
        elif s == "*:write":
            out += [f"{r}:write" for r in RESOURCES] + [f"{r}:read" for r in RESOURCES]
        elif s in SCOPES:
            out.append(s)
        else:
            raise Conflict(f"دسترسی ناشناخته: {s}")
    if not out:
        raise Conflict("دست‌کم یک دسترسی انتخاب کنید")
    return sorted(set(out))


async def create_token(session, *, name: str, scopes: list[str], user_id, rate_limit: int = 120, expires_days: int | None = None,
                       sandbox: bool = False, created_by=None) -> tuple[ApiToken, str]:
    raw = TOKEN_PREFIX["test" if sandbox else "live"] + secrets.token_urlsafe(32)
    t = ApiToken(name=name.strip() or "توکن", prefix=raw[:12], token_hash=hash_token(raw), scopes=validate_scopes(scopes), user_id=user_id,
                 rate_limit_per_min=rate_limit, sandbox=sandbox, created_by=created_by,
                 expires_at=utcnow() + timedelta(days=expires_days) if expires_days else None)
    session.add(t)
    await session.flush()
    return t, raw


async def find_token(session, raw: str) -> ApiToken | None:
    if not raw or not raw.startswith("fz_"):
        return None
    t = (await session.execute(select(ApiToken).where(ApiToken.token_hash == hash_token(raw)))).scalar_one_or_none()
    if t is None or not t.active or (t.expires_at and t.expires_at < utcnow()):
        return None
    return t


# ------------------------------------------------------------------ rate limit (per process; see DECISIONS)

_windows: dict = defaultdict(deque)


def rate_check(token_id, limit: int, now: float | None = None) -> int:
    """Returns 0 when allowed, else seconds to wait. Sliding 60-second window."""
    now = time.monotonic() if now is None else now
    w = _windows[token_id]
    while w and now - w[0] >= 60:
        w.popleft()
    if len(w) >= limit:
        return max(int(60 - (now - w[0])) + 1, 1)
    w.append(now)
    return 0


def reset_rate_limits():
    _windows.clear()


# ------------------------------------------------------------------ idempotency

def request_hash(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b"\n" + path.encode() + b"\n" + body).hexdigest()


async def idempotent_begin(session, token: ApiToken, key: str, method: str, path: str, body: bytes):
    """Returns ('replay', status, data) | ('new', row). Raises Conflict for a reused key with another body or a request still running."""
    h = request_hash(method, path, body)
    row = (await session.execute(select(IdempotencyKey).where(IdempotencyKey.token_id == token.id, IdempotencyKey.key == key).with_for_update())).scalar_one_or_none()
    if row is not None and row.created_at < utcnow() - timedelta(hours=24):
        await session.delete(row)
        await session.flush()
        row = None
    if row is not None:
        if row.request_hash != h:
            raise Conflict("این Idempotency-Key قبلاً با درخواست دیگری استفاده شده است")
        if row.status_code is None:
            raise Conflict("درخواست قبلی با این کلید هنوز در حال اجراست")
        return "replay", row.status_code, row.response
    row = IdempotencyKey(token_id=token.id, key=key[:200], method=method, path=path[:300], request_hash=h)
    session.add(row)
    await session.flush()
    return "new", row


async def purge_idempotency(session) -> int:
    r = await session.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < utcnow() - timedelta(hours=24)))
    return r.rowcount or 0


# ------------------------------------------------------------------ webhooks

def sign(secret: str, body: str, ts: int | None = None) -> str:
    """Header value: t=<unix>,v1=<hex HMAC-SHA256 of "<t>.<body>">. Receivers recompute and compare."""
    ts = ts or int(time.time())
    mac = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def verify_signature(secret: str, body: str, header: str, tolerance: int = 600, now: int | None = None) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        ts, v1 = int(parts["t"]), parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs((now or int(time.time())) - ts) > tolerance:
        return False
    return hmac.compare_digest(v1, hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest())


def check_events(events: list[str]) -> list[str]:
    bad = [e for e in events if e != "*" and e not in WEBHOOK_EVENTS]
    if bad or not events:
        raise Conflict("رویداد نامعتبر: " + "، ".join(bad) if bad else "دست‌کم یک رویداد را انتخاب کنید")
    return sorted(set(events))


async def create_subscription(session, *, name: str, url: str, events: list[str], created_by=None) -> tuple[WebhookSubscription, str]:
    from app.modules.sms.service import safe_url
    if not (url or "").strip().lower().startswith("https://") or not safe_url(url):
        raise Conflict("نشانی نامعتبر یا ناامن است؛ فقط نشانی عمومی با HTTPS پذیرفته می‌شود")
    secret = "whsec_" + secrets.token_urlsafe(24)
    sub = WebhookSubscription(name=name.strip() or "وبهوک", url=url.strip(), events=check_events(events), secret_enc=encrypt_json({"s": secret}), created_by=created_by)
    session.add(sub)
    await session.flush()
    return sub, secret


def public_event_name(evt) -> str | None:
    t = evt.type
    if t == "item.stage_changed":
        kind = (evt.payload or {}).get("kind")
        return f"{kind}.stage_changed" if kind in ("deal", "case") else None
    return t if t in WEBHOOK_EVENTS else None


@subscribe("*")
async def _fanout(session, evt):
    name = public_event_name(evt)
    if name is None or name.startswith("webhook."):
        return
    subs = (await session.execute(select(WebhookSubscription).where(WebhookSubscription.active.is_(True)))).scalars().all()
    for s in subs:
        if "*" in s.events or name in s.events:
            session.add(WebhookDelivery(subscription_id=s.id, event_id=evt.id, event_type=name, occurred_at=evt.created_at or utcnow(),
                                        data={"entity_type": evt.entity_type, "entity_id": str(evt.entity_id) if evt.entity_id else None, **(evt.payload or {})},
                                        status="pending", next_attempt_at=utcnow()))


BACKOFF = [30, 120, 600, 1800, 3600, 7200, 14400, 28800, 28800]      # seconds; the 24 h window ends the series
MAX_AGE = timedelta(hours=24)
DISABLE_AFTER = 100


def body_of(d: WebhookDelivery) -> str:
    return json.dumps({"event_id": str(d.event_id), "type": d.event_type, "occurred_at": d.occurred_at.isoformat(), "data": d.data}, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":"), default=str)


async def _http_post(url: str, headers: dict, body: str) -> int:
    import httpx
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as c:
        r = await c.post(url, content=body.encode(), headers=headers)
        return r.status_code


post = _http_post       # tests replace this; production never reaches a real endpoint from tests


async def deliver(session, d: WebhookDelivery, now: datetime | None = None) -> str:
    from app.modules.sms.service import safe_url
    now = now or utcnow()
    sub = await session.get(WebhookSubscription, d.subscription_id)
    if sub is None or not sub.active:
        d.status, d.last_error = "dead", "اشتراک غیرفعال است"
        return d.status
    body = body_of(d)
    secret = decrypt_json(sub.secret_enc).get("s", "")
    headers = {"Content-Type": "application/json", "User-Agent": "FarazCRM-Webhook/1", "X-Faraz-Event": d.event_type, "X-Faraz-Delivery": str(d.id),
               "X-Faraz-Signature": sign(secret, body)}
    d.attempts += 1
    d.first_attempt_at = d.first_attempt_at or now
    code, err = None, None
    try:
        if not safe_url(sub.url):
            raise ValueError("نشانی ناامن")
        code = await post(sub.url, headers, body)
    except Exception as e:  # noqa: BLE001 - the error text is stored; the secret is never part of it
        err = type(e).__name__
    d.last_status_code, d.last_error = code, (err or (f"HTTP {code}" if code and not 200 <= code < 300 else None))
    if code is not None and 200 <= code < 300:
        d.status, d.delivered_at, d.next_attempt_at = "ok", now, None
        sub.consecutive_failures = 0
        return "ok"
    sub.consecutive_failures += 1
    if now - d.first_attempt_at >= MAX_AGE or d.attempts > len(BACKOFF):
        d.status, d.next_attempt_at = "dead", None
    else:
        d.status, d.next_attempt_at = "failed", now + timedelta(seconds=BACKOFF[min(d.attempts - 1, len(BACKOFF) - 1)])
    if sub.consecutive_failures >= DISABLE_AFTER and sub.active:
        sub.active, sub.disabled_reason = False, f"غیرفعال خودکار پس از {DISABLE_AFTER} شکست پیاپی"
        from app.modules.integrations import settings as modset
        await modset.notify_users(session, [sub.created_by], f"وبهوک «{sub.name}» غیرفعال شد", sub.disabled_reason, "/settings/api", important=True)
    return d.status


async def delivery_tick(session, now: datetime | None = None, batch: int = 100) -> int:
    now = now or utcnow()
    rows = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.status.in_(("pending", "failed")), WebhookDelivery.next_attempt_at <= now)
                                  .order_by(WebhookDelivery.next_attempt_at).limit(batch).with_for_update(skip_locked=True))).scalars().all()
    for d in rows:
        await deliver(session, d, now)
    return len(rows)


async def purge_deliveries(session, days: int = 30) -> int:
    r = await session.execute(delete(WebhookDelivery).where(WebhookDelivery.created_at < utcnow() - timedelta(days=days), WebhookDelivery.status.in_(("ok", "dead"))))
    return r.rowcount or 0
