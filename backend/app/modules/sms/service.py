"""Module 7 service: placeholders, queueing, per-line sender with spacing, offline safety, batches with
review and approval, inbound rules, opt-out. Real sending only goes through drivers (tests use FakeDriver)."""
import asyncio
import ipaddress
import logging
import math
import re
import socket
from datetime import datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.events import emit, subscribe
from app.core.visibility import can
from app.modules.billing import service as billing
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.people import service as people
from app.modules.people.models import ContactEmail, ContactGroupMember, ContactPhone, Person
from app.modules.pipelines.models import DealLine, PipelineItem
from app.modules.sms import drivers
from app.modules.sms.models import SmsBatch, SmsInboundRule, SmsLine, SmsMessage, SmsSettings, SmsTemplate
from app.shared import jalali
from app.shared.notifications import notify
from app.shared.search import normalize_fa, normalize_phone

log = logging.getLogger("sms")
TZ = ZoneInfo("Asia/Tehran")
require = billing.require
OPT_OUT_WORDS = {"لغو", "11", "لغو۱۱", "stop"}
MOBILE_RE = re.compile(r"^09\d{9}$")


class Skip(Conflict):
    """A recipient that is not queued (opt-out, duplicate, invalid number …)."""
    def __init__(self, reason: str, text: str):
        super().__init__(text)
        self.reason = reason


# ---------------------------------------------------------------- placeholders (SPEC 7.2)

PLACEHOLDERS = {
    "person.first_name": "نام", "person.last_name": "نام خانوادگی", "person.display_name": "نام نمایشی",
    "deal.number": "شماره معامله", "deal.title": "عنوان معامله", "deal.amount": "مبلغ معامله",
    "shipment.tracking_code": "کد رهگیری", "shipment.carrier": "شرکت حمل", "order.platform": "پلتفرم سفارش",
    "club.points": "امتیاز باشگاه", "club.tier": "سطح باشگاه", "coupon.code": "کد تخفیف",
    "coupon.expires_at": "انقضای کد تخفیف", "invoice.link": "لینک فاکتور", "installment.amount": "مبلغ قسط",
    "installment.due_date": "سررسید قسط", "company.name": "نام شرکت", "user.name": "نام کاربر",
    "deal.products": "نام محصولات", "date.today": "تاریخ امروز",
}
_PH_RE = re.compile(r"\{\{\s*([a-z_]+\.[a-z_]+)\s*\}\}")
DIDAR_MAP = {
    "contact.FirstName": "person.first_name", "contact.LastName": "person.last_name",
    "contact.FullName": "person.display_name", "contact.DisplayName": "person.display_name",
    "person.FirstName": "person.first_name", "person.LastName": "person.last_name",
    "deal.Title": "deal.title", "deal.Products": "deal.products", "deal.Number": "deal.number", "deal.Amount": "deal.amount",
    "company.Name": "company.name", "user.FullName": "user.name", "user.Name": "user.name",
}
_DIDAR_RE = re.compile(r"\[\*\s*([\w.]+)\s*\*\]")


def convert_didar(text: str) -> tuple[str, list[str]]:
    """'[*contact.FirstName*]' -> '{{person.first_name}}'. Returns (converted, unknown keys left as they were)."""
    unknown: list[str] = []

    def sub(m):
        k = DIDAR_MAP.get(m.group(1))
        if k is None:
            unknown.append(m.group(1))
            return m.group(0)
        return "{{" + k + "}}"
    return _DIDAR_RE.sub(sub, text or ""), unknown


def render(body: str, ctx: dict) -> tuple[str, list[str]]:
    """Missing values render as empty text; the keys that were missing are returned for the preview."""
    missing: list[str] = []

    def sub(m):
        key = m.group(1)
        v = ctx.get(key)
        if v in (None, ""):
            missing.append(key)
            return ""
        return str(v)
    return re.sub(r"[ \t]{2,}", " ", _PH_RE.sub(sub, body or "")).strip(), missing


def count_parts(text: str) -> dict:
    """Persian (UCS-2): 70 chars single, 67 per part; plain ASCII (GSM): 160 / 153."""
    n = len(text)
    ucs2 = any(ord(c) > 127 for c in text)
    single, multi = (70, 67) if ucs2 else (160, 153)
    parts = 0 if n == 0 else (1 if n <= single else math.ceil(n / multi))
    return {"chars": n, "parts": parts, "encoding": "ucs2" if ucs2 else "gsm"}


async def build_context(session, *, person_id=None, item_id=None, user=None, extra: dict | None = None) -> dict:
    ctx: dict = {"date.today": jalali.format_jalali_date(jalali.tehran_today())}
    item = await session.get(PipelineItem, item_id) if item_id else None
    if item is not None and person_id is None:
        person_id = item.person_id
    p = await session.get(Person, person_id) if person_id else None
    if p is not None:
        ctx.update({"person.first_name": p.first_name, "person.last_name": p.last_name,
                    "person.display_name": p.display_name})
    if item is not None:
        ctx.update({"deal.number": jalali.fa_digits(item.number), "deal.title": item.title,
                    "deal.amount": jalali.fa_digits(f"{item.amount:,}")})
        titles = (await session.execute(select(DealLine.title_snapshot).where(DealLine.item_id == item.id)
                                        .order_by(DealLine.order))).scalars().all()
        if titles:
            ctx["deal.products"] = "، ".join(titles)
        if item.company_id:
            from app.modules.people.models import Company
            c = await session.get(Company, item.company_id)
            if c is not None:
                ctx["company.name"] = c.name
    if user is not None:
        ctx["user.name"] = getattr(user, "full_name", None)
    ctx.update({k: v for k, v in (extra or {}).items() if v is not None})
    return ctx


# ---------------------------------------------------------------- settings, lines

async def get_settings(session) -> SmsSettings:
    s = (await session.execute(select(SmsSettings).where(SmsSettings.tenant_id == current_tenant_id()))).scalar_one_or_none()
    if s is None:
        s = SmsSettings()
        session.add(s)
        await session.flush()
    return s


async def default_line(session) -> SmsLine | None:
    rows = (await session.execute(select(SmsLine).where(
        SmsLine.tenant_id == current_tenant_id(), SmsLine.active.is_(True))
        .order_by(SmsLine.is_default.desc(), SmsLine.created_at))).scalars().all()
    return rows[0] if rows else None


def in_quiet_hours(now: datetime, start: str, end: str) -> bool:
    t = now.astimezone(TZ).strftime("%H:%M")
    if start == end:
        return False
    return (start <= t < end) if start < end else (t >= start or t < end)


def mask_config(cfg: dict) -> dict:
    out = dict(cfg or {})
    for k in ("password", "api_key", "webhook_token"):
        if out.get(k):
            out[k] = "••••" + str(out[k])[-3:]
    return out


def merge_config(old: dict, new: dict | None) -> dict:
    """A masked secret sent back by the form keeps the stored value."""
    merged = dict(old or {})
    for k, v in (new or {}).items():
        if isinstance(v, str) and v.startswith("••••") and merged.get(k):
            continue
        merged[k] = v
    return merged


# ---------------------------------------------------------------- number helpers

def valid_mobile(n: str) -> bool:
    return bool(MOBILE_RE.match(n or ""))


async def person_by_number(session, number: str) -> Person | None:
    n = normalize_phone(number)
    if not n:
        return None
    row = (await session.execute(select(Person).join(ContactPhone, and_(
        ContactPhone.owner_id == Person.id, ContactPhone.owner_type == "person")).where(
        ContactPhone.number_norm == n, Person.deleted_at.is_(None), Person.tenant_id == current_tenant_id())
        .order_by(ContactPhone.is_primary.desc()).limit(1))).scalar_one_or_none()
    return row


async def primary_mobile(session, person_id) -> str | None:
    rows = (await session.execute(select(ContactPhone).where(
        ContactPhone.owner_type == "person", ContactPhone.owner_id == person_id, ContactPhone.kind == "mobile")
        .order_by(ContactPhone.is_primary.desc(), ContactPhone.id))).scalars().all()
    for r in rows:
        if valid_mobile(r.number_norm):
            return r.number_norm
    return None


# ---------------------------------------------------------------- queueing

async def enqueue(session, *, number: str, body: str, user=None, line: SmsLine | None = None, person_id=None,
                  item_id=None, template_id=None, batch: SmsBatch | None = None, kind: str = "manual",
                  marketing: bool = False, scheduled_at: datetime | None = None, priority: int = 0,
                  confirm_long: bool = False, status: str = "queued", recipient_name: str | None = None,
                  dedupe: bool = True) -> SmsMessage:
    n = normalize_phone(number)
    if not valid_mobile(n):
        raise Skip("invalid_number", f"شماره «{number}» موبایل معتبر نیست")
    body = (body or "").strip()
    if not body:
        raise Conflict("متن پیامک خالی است")
    if marketing and not await people.sms_allowed(session, n):
        raise Skip("opt_out", f"{n} دریافت پیامک تبلیغاتی را لغو کرده است")
    st = await get_settings(session)
    pc = count_parts(body)
    if pc["parts"] > st.max_parts_without_confirm and not confirm_long:
        raise Conflict(f"متن پیامک {jalali.fa_digits(pc['parts'])} بخش است؛ برای ارسال تأیید کنید")
    if line is None:
        if template_id:
            t = await session.get(SmsTemplate, template_id)
            if t is not None and t.line_id:
                line = await session.get(SmsLine, t.line_id)
        line = line or await default_line(session)
    if line is None:
        raise Conflict("هیچ خط پیامک فعالی تعریف نشده است")
    key = f"{template_id}:{n}:{item_id}" if (template_id and item_id) else None
    if key and dedupe:
        dup = (await session.execute(select(SmsMessage.id).where(
            SmsMessage.dedupe_key == key, SmsMessage.direction == "out",
            SmsMessage.status.notin_(("failed", "cancelled"))).limit(1))).first()
        if dup:
            raise Skip("duplicate", "همین پیامک قبلاً برای این شماره و این مورد ثبت شده است")
    if person_id is None:
        p = await person_by_number(session, n)
        person_id = p.id if p else None
    m = SmsMessage(direction="out", line_id=line.id, number=n, person_id=person_id, item_id=item_id,
                   template_id=template_id, batch_id=batch.id if batch else None, body=body, status=status,
                   kind=kind, marketing=marketing, priority=priority, parts=pc["parts"], scheduled_at=scheduled_at,
                   dedupe_key=key, created_by=getattr(user, "id", None), recipient_name=recipient_name)
    session.add(m)
    await session.flush()
    return m


async def send_text(session, number: str, text: str, *, user=None, kind="manual", marketing=False, priority=0,
                    person_id=None, item_id=None, template_id=None) -> SmsMessage | None:
    """Convenience for other modules; returns None when no active line exists or the recipient is skipped."""
    try:
        return await enqueue(session, number=number, body=text, user=user, kind=kind, marketing=marketing,
                             priority=priority, person_id=person_id, item_id=item_id, template_id=template_id)
    except Skip as e:
        log.info("sms skipped: %s", e.reason)
    except Conflict as e:
        log.warning("sms not queued: %s", e)
    return None


async def _billing_sender(session, mobile: str, text: str):
    """Registered in billing.SMS_SENDERS: proforma links and OTP codes are transactional."""
    from app.core.config import get_settings as app_settings
    text = text.replace("{BASE_URL}", app_settings().public_base_url.rstrip("/"))
    is_otp = "کد تأیید" in text
    await send_text(session, mobile, text, kind="otp" if is_otp else "quote_link", priority=10 if is_otp else 5)


billing.SMS_SENDERS.append(_billing_sender)


@subscribe("sms.requested")
async def _on_sms_requested(session, evt):
    p = evt.payload or {}
    if p.get("kind") != "payment_reminder" or not p.get("person_id"):
        return                      # proforma links go through SMS_SENDERS
    number = await primary_mobile(session, p["person_id"])
    if not number:
        return
    due = p.get("due_date")
    from datetime import date as _d
    extra = {"installment.amount": jalali.fa_digits(f"{int(p.get('amount') or 0):,}"),
             "installment.due_date": jalali.format_jalali_date(_d.fromisoformat(due)) if due else None}
    ctx = await build_context(session, person_id=p["person_id"], item_id=p.get("item_id"), extra=extra)
    tpl = await session.get(SmsTemplate, p["template_id"]) if p.get("template_id") else None
    body = tpl.body if tpl else "یادآوری: قسط {{installment.amount}} ریال در تاریخ {{installment.due_date}} سررسید می‌شود."
    text, _ = render(body, ctx)
    await send_text(session, number, text, kind="payment_reminder", person_id=p["person_id"],
                    item_id=p.get("item_id"), template_id=tpl.id if tpl else None, priority=3)


# ---------------------------------------------------------------- sender (one per line, with spacing)

async def check_internet() -> bool:
    for host in ("1.1.1.1", "8.8.8.8"):
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(host, 443), 3)
            w.close()
            return True
        except Exception:  # noqa: BLE001
            continue
    return False


INTERNET_CHECK = check_internet      # tests replace this


def _day_start(now: datetime) -> datetime:
    return now.astimezone(TZ).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(now.tzinfo)


async def _next_queued(session, line: SmsLine, now: datetime, quiet: bool) -> SmsMessage | None:
    q = (select(SmsMessage).outerjoin(SmsBatch, SmsBatch.id == SmsMessage.batch_id)
         .where(SmsMessage.line_id == line.id, SmsMessage.direction == "out", SmsMessage.status == "queued",
                or_(SmsMessage.scheduled_at.is_(None), SmsMessage.scheduled_at <= now),
                or_(SmsMessage.batch_id.is_(None), SmsBatch.status == "sending")))
    if quiet:
        q = q.where(SmsMessage.marketing.is_(False))
    return (await session.execute(q.order_by(SmsMessage.priority.desc(), SmsMessage.created_at, SmsMessage.id)
                                  .limit(1).with_for_update(of=SmsMessage, skip_locked=True))).scalar_one_or_none()


async def send_next(session, line_id, *, now: datetime | None = None) -> str:
    """One tick of a line's sender. Returns what happened: sent | failed | retry | paused | idle | wait |
    offline | limit | inactive | busy. Only one tick can hold a line at a time (row lock), so a line never
    sends two messages at once."""
    now = now or utcnow()
    line = (await session.execute(select(SmsLine).where(SmsLine.id == line_id).with_for_update(skip_locked=True))
            ).scalar_one_or_none()
    if line is None:
        return "busy"
    if not line.active:
        return "inactive"
    if line.last_send_at and now - line.last_send_at < timedelta(seconds=line.send_interval_sec):
        return "wait"
    st = await get_settings(session)
    if line.daily_limit:
        sent_today = (await session.execute(select(func.count()).select_from(SmsMessage).where(
            SmsMessage.line_id == line.id, SmsMessage.direction == "out", SmsMessage.sent_at >= _day_start(now)))).scalar_one()
        if sent_today >= line.daily_limit:
            return "limit"
    msg = await _next_queued(session, line, now, in_quiet_hours(now, st.quiet_start, st.quiet_end))
    if msg is None:
        return "idle"
    drv = drivers.get_driver(line)
    if drv.needs_internet and not await INTERNET_CHECK():
        return "offline"                      # waiting for the network never burns an attempt
    res = await drv.send(msg.number, msg.body)
    line.last_send_at = now
    batch = await session.get(SmsBatch, msg.batch_id) if msg.batch_id else None
    if res.ok:
        msg.status, msg.sent_at, msg.provider_message_id, msg.error = "sent", now, res.provider_id, None
        msg.attempts += 1
        emit(session, "sms.sent", "sms_messages", msg.id, {"person_id": msg.person_id, "item_id": msg.item_id,
                                                           "number": msg.number, "kind": msg.kind})
        await _finish_batch_if_done(session, batch)
        return "sent"
    msg.attempts += 1
    msg.error = res.error
    if batch is not None and batch.stop_on_error:
        await pause_batch(session, batch, reason=res.error or "error", automatic=True)
        return "paused"                       # the rest stay queued
    if not res.retryable or msg.attempts >= st.max_attempts:
        msg.status = "failed"
        await _finish_batch_if_done(session, batch)
        return "failed"
    return "retry"


async def run_all_lines(session, *, now: datetime | None = None) -> dict:
    """Cron entry: one tick for every active line of the tenant."""
    ids = (await session.execute(select(SmsLine.id).where(
        SmsLine.tenant_id == current_tenant_id(), SmsLine.active.is_(True)))).scalars().all()
    out = {}
    for lid in ids:
        out[str(lid)] = await send_next(session, lid, now=now)
        await session.commit()
    return out


async def refresh_delivery(session, line: SmsLine, limit: int = 50) -> int:
    drv = drivers.get_driver(line)
    rows = (await session.execute(select(SmsMessage).where(
        SmsMessage.line_id == line.id, SmsMessage.status == "sent", SmsMessage.provider_message_id.isnot(None),
        SmsMessage.sent_at >= utcnow() - timedelta(days=2)).limit(limit))).scalars().all()
    n = 0
    for m in rows:
        st = await drv.status(m.provider_message_id)
        if st.state == "delivered":
            m.status, m.delivered_at = "delivered", utcnow()
            n += 1
        elif st.state == "failed":
            m.status, m.error = "failed", st.error
            n += 1
    return n


# ---------------------------------------------------------------- batches (SPEC 7.5)

async def can_review(session, user) -> bool:
    if user is None or can(user, "sms.approve") or can(user, "sms.manage"):
        return True
    st = await get_settings(session)
    return str(user.id) in [str(x) for x in st.reviewers or []]


async def _notify_recipients(session, batch: SmsBatch, title: str, body: str):
    st = await get_settings(session)
    ids = {str(x) for x in (st.report_recipients or [])}
    if batch.requested_by:
        ids.add(str(batch.requested_by))
    for uid in ids:
        u = await session.get(User, uid)
        if u is not None:
            await notify(session, u, "system", title, body, link=f"/sms/batches/{batch.id}")


async def batch_counts(session, batch_id) -> dict:
    rows = (await session.execute(select(SmsMessage.status, func.count()).where(
        SmsMessage.batch_id == batch_id).group_by(SmsMessage.status))).all()
    c = {s: n for s, n in rows}
    return {"sent": c.get("sent", 0) + c.get("delivered", 0), "failed": c.get("failed", 0),
            "remaining": c.get("queued", 0) + c.get("sending", 0), "review": c.get("pending_review", 0) + c.get("draft", 0),
            "cancelled": c.get("cancelled", 0), "total": sum(c.values()) - c.get("cancelled", 0)}


# Part 7: async (session, batch) called when a batch finishes.
BATCH_DONE_HOOKS: list = []


async def _finish_batch_if_done(session, batch: SmsBatch | None):
    if batch is None or batch.status != "sending":
        return
    await session.flush()
    c = await batch_counts(session, batch.id)
    if c["remaining"] > 0:
        return
    errors = {}
    for e, n in (await session.execute(select(SmsMessage.error, func.count()).where(
            SmsMessage.batch_id == batch.id, SmsMessage.status == "failed").group_by(SmsMessage.error))).all():
        errors[e or "unknown"] = n
    batch.status, batch.finished_at = "done", utcnow()
    batch.report = {**(batch.report or {}), "sent": c["sent"], "failed": c["failed"], "remaining": 0, "errors": errors}
    for hook in BATCH_DONE_HOOKS:       # Part 7: the bots post the final report
        await hook(session, batch)
    await _notify_recipients(session, batch, f"گزارش ارسال «{batch.name}»",
                             f"ارسال‌شده: {jalali.fa_digits(c['sent'])} — ناموفق: {jalali.fa_digits(c['failed'])}")


async def create_batch(session, *, user, name: str, body: str | None = None, template_id=None, line_id=None,
                       person_ids: list | None = None, audience: dict | None = None, numbers: list[str] | None = None,
                       marketing: bool = True, review_required: bool = True, stop_on_error: bool = True,
                       extra_ctx: dict | None = None) -> SmsBatch:
    require(user, "sms.panel")
    tpl = await session.get(SmsTemplate, template_id) if template_id else None
    source = body or (tpl.body if tpl else None)
    if not source:
        raise Conflict("متن یا قالب پیامک را مشخص کنید")
    line = await session.get(SmsLine, line_id) if line_id else (
        await session.get(SmsLine, tpl.line_id) if tpl and tpl.line_id else await default_line(session))
    if line is None:
        raise Conflict("هیچ خط پیامک فعالی تعریف نشده است")
    pids = list(person_ids or [])
    if audience:
        from app.shared.filter_engine import apply_filter
        pids += list((await session.execute(apply_filter(select(Person.id), audience, "person", user))).scalars().all())
    batch = SmsBatch(name=name, line_id=line.id, template_id=tpl.id if tpl else None, body=source, audience=audience,
                     requested_by=getattr(user, "id", None), marketing=marketing, review_required=review_required,
                     stop_on_error=stop_on_error, status="draft", report={"skipped": {}})
    session.add(batch)
    await session.flush()
    skipped: dict[str, int] = {}
    seen: set[str] = set()
    state = "pending_review" if review_required else "draft"

    async def add(number, person_id=None):
        n = normalize_phone(number)
        if n in seen:
            skipped["duplicate"] = skipped.get("duplicate", 0) + 1
            return
        seen.add(n)
        ctx = await build_context(session, person_id=person_id, user=user, extra=extra_ctx)
        text, _ = render(source, ctx)
        p = await session.get(Person, person_id) if person_id else None
        try:
            await enqueue(session, number=n, body=text, user=user, line=line, person_id=person_id,
                          template_id=tpl.id if tpl else None, batch=batch, kind="batch", marketing=marketing,
                          status=state, recipient_name=p.display_name if p else None, confirm_long=True, dedupe=False)
        except Skip as e:
            skipped[e.reason] = skipped.get(e.reason, 0) + 1

    for pid in dict.fromkeys(pids):
        n = await primary_mobile(session, pid)
        if n is None:
            skipped["no_mobile"] = skipped.get("no_mobile", 0) + 1
            continue
        await add(n, pid)
    for raw in numbers or []:
        p = await person_by_number(session, raw)
        await add(raw, p.id if p else None)
    batch.total = (await batch_counts(session, batch.id))["total"]
    batch.report = {"skipped": skipped}
    if batch.total == 0:
        raise Conflict("هیچ گیرنده‌ی معتبری پیدا نشد")
    return batch


async def edit_recipient_name(session, msg: SmsMessage, name: str, user) -> SmsMessage:
    """Review screen (SPEC 7.3.3): fixing the converted name also fixes the person's display name."""
    require(user, "sms.panel")
    if not await can_review(session, user):
        raise billing.Forbidden("sms.approve")
    if msg.status not in ("pending_review", "draft"):
        raise Conflict("این پیام دیگر قابل ویرایش نیست")
    name = (name or "").strip()
    if not name:
        raise Conflict("نام خالی است")
    msg.recipient_name = name
    if msg.person_id:
        p = await session.get(Person, msg.person_id)
        if p is not None:
            await people.update_person(session, p, {"display_name": name})
    batch = await session.get(SmsBatch, msg.batch_id) if msg.batch_id else None
    if batch and batch.body:
        ctx = await build_context(session, person_id=msg.person_id, user=user)
        if name:
            ctx["person.display_name"] = ctx["person.first_name"] = name      # the reviewed name is the greeting
        msg.body = render(batch.body, ctx)[0]
        msg.parts = count_parts(msg.body)["parts"]
    return msg


async def remove_message(session, msg: SmsMessage, user):
    require(user, "sms.panel")
    if msg.status not in ("pending_review", "draft", "queued"):
        raise Conflict("فقط پیام‌های ارسال‌نشده را می‌توان حذف کرد")
    msg.status = "cancelled"
    batch = await session.get(SmsBatch, msg.batch_id) if msg.batch_id else None
    if batch is not None:
        batch.total = (await batch_counts(session, batch.id))["total"]
        await _finish_batch_if_done(session, batch)


async def approve_batch(session, batch: SmsBatch, user) -> SmsBatch:
    require(user, "sms.approve")
    if batch.status != "awaiting_approval":
        raise Conflict("این دسته در انتظار تأیید نیست")
    batch.status, batch.approved_by = "approved", user.id
    return batch


async def send_batch(session, batch: SmsBatch, user) -> SmsBatch:
    """«ارسال همه»: batches never start by themselves. Over the threshold a person without the approval
    permission only moves the batch to awaiting approval."""
    require(user, "sms.panel")
    st = await get_settings(session)
    if batch.status == "awaiting_approval":
        raise Conflict("این دسته هنوز تأیید نشده است")
    if batch.status not in ("draft", "approved"):
        raise Conflict("این دسته قابل ارسال نیست")
    if batch.status == "draft" and batch.total > st.bulk_approval_threshold:
        if can(user, "sms.approve"):
            batch.approved_by = user.id
        else:
            batch.status = "awaiting_approval"
            return batch
    now = utcnow()
    for m in (await session.execute(select(SmsMessage).where(
            SmsMessage.batch_id == batch.id, SmsMessage.status.in_(("pending_review", "draft"))))).scalars().all():
        m.status = "queued"
    batch.status, batch.started_at, batch.pause_reason = "sending", now, None
    await session.flush()
    await _finish_batch_if_done(session, batch)
    return batch


async def pause_batch(session, batch: SmsBatch, reason: str | None = None, automatic: bool = False):
    if batch.status != "sending":
        raise Conflict("فقط دسته‌ی در حال ارسال را می‌توان متوقف کرد")
    batch.status = "stopped_on_error" if automatic else "paused"
    batch.pause_reason = reason
    if automatic:
        await _notify_recipients(session, batch, "ارسال پیامک متوقف شد", f"{batch.name}: {reason}")


async def resume_batch(session, batch: SmsBatch, user):
    require(user, "sms.panel")
    if batch.status not in ("paused", "stopped_on_error"):
        raise Conflict("این دسته متوقف نشده است")
    batch.status, batch.pause_reason = "sending", None


async def cancel_batch(session, batch: SmsBatch, user):
    require(user, "sms.panel")
    if batch.status in ("done",):
        raise Conflict("این دسته تمام شده است")
    for m in (await session.execute(select(SmsMessage).where(
            SmsMessage.batch_id == batch.id, SmsMessage.status.in_(("pending_review", "draft", "queued"))))).scalars().all():
        m.status = "cancelled"
    batch.status, batch.finished_at = "done", utcnow()
    batch.report = {**(batch.report or {}), "cancelled": True}


# ---------------------------------------------------------------- inbound (SPEC 7.6)

HTTP = drivers.default_http          # tests replace this


def safe_url(url: str) -> bool:
    """call_url must never reach the private network (SSRF)."""
    u = urlparse(url or "")
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def rule_matches(rule: SmsInboundRule, *, line_id, number: str, text: str, person: Person | None,
                 group_ids: set) -> bool:
    if rule.line_ids and str(line_id) not in {str(x) for x in rule.line_ids}:
        return False
    t = normalize_fa(text or "").strip().casefold()
    m = normalize_fa(rule.match_text or "").strip().casefold()
    k = rule.match_kind
    ok = {"any": True, "equals": t == m, "starts_with": t.startswith(m), "ends_with": t.endswith(m),
          "contains": m in t, "not_contains": m not in t}.get(k, False)
    if not ok:
        return False
    if rule.sender_prefixes:
        n = normalize_phone(number)
        if not any(n.startswith("0" + str(p).lstrip("0")) or n.startswith(str(p)) for p in rule.sender_prefixes):
            return False
    if rule.sender_must_be_contact and person is None:
        return False
    if rule.sender_group_ids and not ({str(g) for g in rule.sender_group_ids} & {str(g) for g in group_ids}):
        return False
    return True


async def _run_action(session, act: dict, *, msg: SmsMessage, line: SmsLine, person: Person | None) -> dict:
    kind = act.get("kind") or act.get("type")
    n = msg.number
    if kind == "add_sender_as_person":
        if person is not None:
            return {"action": kind, "result": "exists", "person_id": str(person.id)}
        gids = [act["group_id"]] if act.get("group_id") else []
        p, created, _ = await people.create_person(
            session, first_name="مخاطب", last_name=n, phones=[people.PhoneIn(n, "mobile", True, False)],
            group_ids=gids, source="sms")
        msg.person_id = p.id
        return {"action": kind, "result": "created" if created else "found", "person_id": str(p.id)}
    if kind == "auto_reply":
        tpl = await session.get(SmsTemplate, act.get("template_id")) if act.get("template_id") else None
        if tpl is None:
            return {"action": kind, "result": "no_template"}
        ctx = await build_context(session, person_id=person.id if person else None)
        text, _ = render(tpl.body, ctx)
        r = await send_text(session, n, text, kind="auto_reply", person_id=person.id if person else None,
                            template_id=None, priority=4)
        return {"action": kind, "result": "queued" if r else "skipped"}
    if kind == "forward":
        sent = 0
        for to in act.get("numbers") or []:
            if await send_text(session, to, f"از {n}: {msg.body}", kind="forward", priority=2):
                sent += 1
        return {"action": kind, "result": "queued", "count": sent}
    if kind == "call_url":
        url = act.get("url")
        if not safe_url(url):
            return {"action": kind, "result": "blocked_url"}
        try:
            code, _ = await HTTP((act.get("method") or "POST").upper(), url, json={
                "from": n, "text": msg.body, "line": line.number, "received_at": (msg.created_at or utcnow()).isoformat()}, timeout=10)
        except drivers.NetworkError as e:
            return {"action": kind, "result": "error", "error": str(e)[:100]}
        return {"action": kind, "result": "ok", "status": code}
    if kind == "extract_email_to_profile":
        m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", msg.body or "")
        if not m or person is None:
            return {"action": kind, "result": "nothing"}
        have = list((await session.execute(select(ContactEmail.email).where(
            ContactEmail.owner_type == "person", ContactEmail.owner_id == person.id))).scalars().all())
        if m.group(0).lower() in [h.lower() for h in have]:
            return {"action": kind, "result": "exists"}
        await people.update_person(session, person, {"emails": have + [m.group(0)]})
        return {"action": kind, "result": "added", "email": m.group(0)}
    if kind == "create_case":
        from app.modules.pipelines import service as pv
        it, _ = await pv.create_item(session, kind="case", title=f"پیامک از {person.display_name if person else n}: {(msg.body or '')[:60]}",
                                     pipeline_id=act.get("pipeline_id"), person_id=person.id if person else None,
                                     user=None)
        return {"action": kind, "result": "created", "item_id": str(it.id)}
    if kind == "club_join":
        if person is None:
            return {"action": kind, "result": "no_person"}
        emit(session, "club.join_requested", "people", person.id, {"via": "sms", "number": n})
        return {"action": kind, "result": "requested"}
    return {"action": kind, "result": "unknown_action"}


async def receive_inbound(session, line: SmsLine, from_number: str, text: str, *, provider_id: str | None = None,
                          received_at: datetime | None = None) -> SmsMessage | None:
    n = normalize_phone(from_number)
    if not n:
        return None
    if provider_id:
        dup = (await session.execute(select(SmsMessage.id).where(
            SmsMessage.line_id == line.id, SmsMessage.provider_message_id == provider_id,
            SmsMessage.direction == "in"))).first()
        if dup:
            return None
    person = await person_by_number(session, n)
    msg = SmsMessage(direction="in", line_id=line.id, number=n, person_id=person.id if person else None, body=text or "",
                     status="received", kind="inbound", provider_message_id=provider_id, parts=count_parts(text or "")["parts"],
                     action_log=[])
    if received_at:
        msg.created_at = received_at
    session.add(msg)
    await session.flush()
    log_: list = []
    word = normalize_fa(text or "").strip().casefold().replace(" ", "")
    if word in OPT_OUT_WORDS:
        c = await people.set_sms_opt_out(session, n, True)
        log_.append({"action": "opt_out", "result": "set", "numbers": c})
    group_ids: set = set()
    if person is not None:
        group_ids = set((await session.execute(select(ContactGroupMember.group_id).where(
            ContactGroupMember.member_id == person.id))).scalars().all())
    rules = (await session.execute(select(SmsInboundRule).where(
        SmsInboundRule.tenant_id == current_tenant_id(), SmsInboundRule.active.is_(True))
        .order_by(SmsInboundRule.order, SmsInboundRule.created_at))).scalars().all()
    for r in rules:
        if not rule_matches(r, line_id=line.id, number=n, text=text, person=person, group_ids=group_ids):
            continue
        for act in r.actions or []:
            try:
                res = await _run_action(session, act, msg=msg, line=line, person=person)
            except Exception as e:  # noqa: BLE001 - one broken action must not block the others
                log.exception("sms rule action failed")
                res = {"action": act.get("kind"), "result": "error", "error": str(e)[:100]}
            res["rule"] = r.title
            log_.append(res)
            if msg.person_id and person is None:
                person = await session.get(Person, msg.person_id)
    msg.action_log = log_
    await _notify_inbound(session, msg, person)
    emit(session, "sms.received", "sms_messages", msg.id, {"person_id": msg.person_id, "number": n})
    return msg


async def _notify_inbound(session, msg: SmsMessage, person: Person | None):
    target = None
    if person is not None and person.owner_id:
        target = await session.get(User, person.owner_id)
    if target is None:
        st = await get_settings(session)
        for uid in st.report_recipients or []:
            target = await session.get(User, uid)
            if target:
                break
    if target is not None:
        who = person.display_name if person else msg.number
        await notify(session, target, "related", f"پیامک تازه از {who}", (msg.body or "")[:120], link="/sms")
