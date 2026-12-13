"""Module 12.3 — ticketing: support pipeline, SLA (business hours + holidays), replies, auto close, CSAT, reports."""
import logging
import statistics
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import jwt
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.events import emit, subscribe
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.pipelines import service as pipe_svc
from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
from app.modules.tickets.models import (CATEGORIES, PRIORITIES, STAGE_NAMES, STATUSES, SlaPolicy, TicketMessage, TicketMeta)
from app.shared import jalali

log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Tehran")
SUPPORT_PIPELINE = "پشتیبانی"
OPEN_STATUSES = ("new", "in_progress", "waiting")
DEFAULT_TARGETS = {"low": {"first": 480, "resolve": 4320}, "medium": {"first": 240, "resolve": 2880},
                   "high": {"first": 120, "resolve": 1440}, "urgent": {"first": 30, "resolve": 480}}
WARN_RATIO = 0.8


# ------------------------------------------------------------------ SLA arithmetic

def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def add_business_minutes(start: datetime, minutes: int, *, day_start: str = "09:00", day_end: str = "17:00", holidays: set[date] | None = None) -> datetime:
    """Adds working minutes: only inside [day_start, day_end] on business days (Friday and listed holidays are closed).
    A ticket created at night starts counting at the next opening."""
    holidays = holidays or set()
    t0, t1 = _hm(day_start), _hm(day_end)
    if t1 <= t0:
        raise ValueError("day_end must be after day_start")
    cur = start.astimezone(TZ)
    left = int(minutes)
    for _ in range(4000):                                   # hard stop: ~10 years of days
        d = cur.date()
        if not jalali.is_business_day(d, holidays):
            cur = datetime.combine(d + timedelta(days=1), t0, TZ)
            continue
        open_, close_ = datetime.combine(d, t0, TZ), datetime.combine(d, t1, TZ)
        if cur < open_:
            cur = open_
        if cur >= close_:
            cur = datetime.combine(d + timedelta(days=1), t0, TZ)
            continue
        avail = int((close_ - cur).total_seconds() // 60)
        if left <= avail:
            return (cur + timedelta(minutes=left)).astimezone(utcnow().tzinfo)
        left -= avail
        cur = datetime.combine(d + timedelta(days=1), t0, TZ)
    raise ValueError("SLA does not terminate")


async def holidays(session) -> set[date]:
    from app.shared.models import Holiday
    return set((await session.execute(select(Holiday.day))).scalars().all())


async def default_policy(session) -> SlaPolicy:
    p = (await session.execute(select(SlaPolicy).where(SlaPolicy.is_default.is_(True)))).scalars().first()
    if p is None:
        p = SlaPolicy(name="پیش‌فرض", targets=DEFAULT_TARGETS, is_default=True)
        session.add(p)
        await session.flush()
    return p


async def due_times(session, policy: SlaPolicy, priority: str, start: datetime) -> tuple[datetime, datetime]:
    t = {**DEFAULT_TARGETS, **(policy.targets or {})}.get(priority) or DEFAULT_TARGETS["medium"]
    hol = await holidays(session)
    kw = {"day_start": policy.day_start, "day_end": policy.day_end, "holidays": hol}
    return add_business_minutes(start, int(t["first"]), **kw), add_business_minutes(start, int(t["resolve"]), **kw)


# ------------------------------------------------------------------ pipeline

async def support_pipeline(session) -> Pipeline:
    pl = (await session.execute(select(Pipeline).where(Pipeline.kind == "case", Pipeline.name == SUPPORT_PIPELINE))).scalars().first()
    if pl is None:
        pl = await pipe_svc.save_pipeline(session, kind="case", name=SUPPORT_PIPELINE,
                                          stages_in=[pipe_svc.StageIn(name=STAGE_NAMES[k]) for k in ("new", "in_progress", "waiting", "resolved", "closed")])
    return pl


async def _stage_for(session, status: str) -> Stage:
    pl = await support_pipeline(session)
    st = (await session.execute(select(Stage).where(Stage.pipeline_id == pl.id, Stage.name == STAGE_NAMES[status]))).scalars().first()
    if st is None:
        raise Conflict(f"مرحله‌ی «{STAGE_NAMES[status]}» در کاریز پشتیبانی پیدا نشد")
    return st


async def meta_of(session, item_id, lock: bool = False) -> TicketMeta | None:
    stmt = select(TicketMeta).where(TicketMeta.item_id == item_id)
    return (await session.execute(stmt.with_for_update() if lock else stmt)).scalar_one_or_none()


# ------------------------------------------------------------------ create / reply / status

async def create_ticket(session, *, person_id, subject: str, body: str | None = None, category: str = "other", priority: str = "medium",
                        channel: str = "staff", related_deal_id=None, attachments: list | None = None, user=None, owner_id=None) -> tuple[PipelineItem, TicketMeta]:
    if category not in CATEGORIES:
        raise Conflict("دسته‌بندی نامعتبر است")
    if priority not in PRIORITIES:
        raise Conflict("اولویت نامعتبر است")
    if not (subject or "").strip():
        raise Conflict("موضوع درخواست را بنویسید")
    if related_deal_id is not None:
        deal = await session.get(PipelineItem, related_deal_id)
        if deal is None or deal.person_id != person_id:
            raise Conflict("این سفارش به شما تعلق ندارد")
    pl = await support_pipeline(session)
    item, _ = await pipe_svc.create_item(session, kind="case", title=f"{CATEGORIES[category]} — {subject.strip()}"[:300], pipeline_id=pl.id, user=None,
                                         owner_id=owner_id, person_id=person_id, description=(body or "")[:5000] or None)
    policy = await default_policy(session)
    now = utcnow()
    first_due, res_due = await due_times(session, policy, priority, now)
    meta = TicketMeta(item_id=item.id, category=category, priority=priority, channel=channel, status="new", sla_policy_id=policy.id, created_at=now,
                      first_response_due=first_due, resolution_due=res_due, related_deal_id=related_deal_id)
    session.add(meta)
    if body:
        session.add(TicketMessage(item_id=item.id, direction="customer" if channel == "portal" else "staff", author_user_id=user.id if user else None,
                                  body=body, attachments=attachments or [], at=now))
        if channel != "portal":
            meta.first_responded_at = None
    await session.flush()
    emit(session, "ticket.created", "pipeline_items", item.id, {"person_id": str(person_id), "category": category, "priority": priority, "channel": channel})
    await _sms(session, person_id, item, "opened_sms")
    return item, meta


async def _sms(session, person_id, item, key: str):
    from app.modules.sms import service as sms
    if not person_id:
        return
    mobile = await sms.primary_mobile(session, person_id)
    if not mobile:
        return
    cfg = await modset.get(session, "tickets")
    link = f"{get_settings().public_base_url.rstrip('/')}/support"
    await sms.send_text(session, mobile, cfg[key].replace("{number}", str(item.number)).replace("{link}", link), kind="auto", person_id=person_id, item_id=item.id)


async def reply(session, item: PipelineItem, body: str, direction: str, *, user=None, attachments: list | None = None) -> TicketMessage:
    meta = await meta_of(session, item.id, lock=True)
    if meta is None:
        raise Conflict("این کارت تیکت نیست")
    if direction not in ("customer", "staff", "note"):
        raise Conflict("نوع پیام نامعتبر است")
    if not (body or "").strip() and not attachments:
        raise Conflict("متن پیام را بنویسید")
    if meta.status == "closed":
        raise Conflict("این درخواست بسته شده است؛ درخواست تازه‌ای ثبت کنید")
    now = utcnow()
    msg = TicketMessage(item_id=item.id, direction=direction, author_user_id=user.id if user else None, body=(body or "").strip(), attachments=attachments or [], at=now)
    session.add(msg)
    if direction == "staff":
        if meta.first_responded_at is None:
            meta.first_responded_at = now
        await set_status(session, item, meta, "waiting", user=user)
        await _sms(session, item.person_id, item, "portal_sms")
    elif direction == "customer":
        meta.customer_last_reply_at = now
        if meta.status in ("resolved", "waiting"):
            meta.resolved_at = meta.auto_close_at = None
            await set_status(session, item, meta, "in_progress", user=None)
        await modset.notify_users(session, [item.owner_id, await modset.manager_of(session, item.owner_id)], f"پاسخ تازه‌ی مشتری در درخواست {item.number}", body[:120], f"/cases/{item.id}")
    await session.flush()
    emit(session, "ticket.replied", "pipeline_items", item.id, {"direction": direction})
    return msg


async def set_status(session, item: PipelineItem, meta: TicketMeta, status: str, *, user=None):
    if status not in STATUSES:
        raise Conflict("وضعیت نامعتبر است")
    if meta.status == status:
        return meta
    old = meta.status
    now = utcnow()
    meta.status = status
    if status == "resolved":
        meta.resolved_at = now
        meta.auto_close_at = now + timedelta(days=int((await modset.get(session, "tickets"))["auto_close_days"]))
        if meta.first_responded_at is None:
            meta.first_responded_at = now
    elif status in OPEN_STATUSES:
        meta.resolved_at = meta.auto_close_at = None
    if item.status == "closed" and status != "closed":
        await pipe_svc.reopen(session, item, user=user)
    if item.status == "open":
        st = await _stage_for(session, status)
        await pipe_svc.move_stage(session, item, st.id, user=user)
    if status == "closed" and item.status == "open":
        await pipe_svc.close_case(session, item, user=user)
    await session.flush()
    emit(session, "ticket.status_changed", "pipeline_items", item.id, {"from": old, "to": status})
    if status == "closed":
        await send_csat(session, item)
    return meta


async def update_meta(session, item: PipelineItem, meta: TicketMeta, *, category=None, priority=None):
    if category:
        if category not in CATEGORIES:
            raise Conflict("دسته‌بندی نامعتبر است")
        meta.category = category
    if priority and priority != meta.priority:
        if priority not in PRIORITIES:
            raise Conflict("اولویت نامعتبر است")
        meta.priority = priority
        policy = await session.get(SlaPolicy, meta.sla_policy_id) if meta.sla_policy_id else await default_policy(session)
        fd, rd = await due_times(session, policy, priority, meta.created_at)
        meta.first_response_due, meta.resolution_due = fd, rd
        meta.first_warned = meta.first_breached = meta.resolve_warned = meta.resolve_breached = False


@subscribe("item.stage_changed")
async def _on_stage(session, evt):
    """Kanban drags keep the ticket status in step."""
    meta = await meta_of(session, evt.entity_id)
    if meta is None:
        return
    st = await session.get(Stage, (evt.payload or {}).get("to_stage_id"))
    if st is None:
        return
    status = next((k for k, v in STAGE_NAMES.items() if v == st.name), None)
    if status and status != meta.status:
        item = await session.get(PipelineItem, evt.entity_id)
        meta.status = status
        now = utcnow()
        if status == "resolved":
            meta.resolved_at = now
            meta.auto_close_at = now + timedelta(days=int((await modset.get(session, "tickets"))["auto_close_days"]))
        elif status in OPEN_STATUSES:
            meta.resolved_at = meta.auto_close_at = None
        elif status == "closed" and item and item.status == "open":
            await pipe_svc.close_case(session, item)
            await send_csat(session, item)


async def send_csat(session, item: PipelineItem):
    from app.modules.surveys import service as surveys
    from app.modules.surveys.models import SurveyLink
    if not item.person_id:
        return None
    done = (await session.execute(select(SurveyLink.id).where(SurveyLink.ticket_item_id == item.id).limit(1))).first()
    if done is not None:
        return None
    s = await surveys.ensure_default_csat(session)
    return await surveys.send(session, s, person_id=item.person_id, item_id=item.id, ticket_item_id=item.id, staff_user_id=item.owner_id)


# ------------------------------------------------------------------ worker: SLA flags and auto close

async def _escalate(session, item, meta, what: str, breach: bool):
    ids = [item.owner_id, await modset.manager_of(session, item.owner_id)]
    t = f"{'تأخیر در' if breach else 'نزدیک به تأخیر'} {what} — درخواست {item.number}"
    await modset.notify_users(session, ids, t, item.title, f"/cases/{item.id}", important=breach)
    emit(session, "ticket.sla_breached" if breach else "ticket.sla_warning", "pipeline_items", item.id, {"what": what})


async def sla_tick(session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    out = {"warned": 0, "breached": 0, "closed": 0}
    rows = (await session.execute(select(TicketMeta, PipelineItem).join(PipelineItem, PipelineItem.id == TicketMeta.item_id)
                                  .where(TicketMeta.status.in_(OPEN_STATUSES), PipelineItem.deleted_at.is_(None)))).all()
    for meta, item in rows:
        for what, due, done, warned, breached in (("پاسخ اول", meta.first_response_due, meta.first_responded_at, "first_warned", "first_breached"),
                                                  ("حل مسئله", meta.resolution_due, meta.resolved_at, "resolve_warned", "resolve_breached")):
            if due is None or done is not None:
                continue
            if now >= due and not getattr(meta, breached):
                setattr(meta, breached, True)
                setattr(meta, warned, True)
                await _escalate(session, item, meta, what, True)
                out["breached"] += 1
            elif not getattr(meta, warned) and now >= meta.created_at + (due - meta.created_at) * WARN_RATIO:
                setattr(meta, warned, True)
                await _escalate(session, item, meta, what, False)
                out["warned"] += 1
    due_close = (await session.execute(select(TicketMeta, PipelineItem).join(PipelineItem, PipelineItem.id == TicketMeta.item_id).where(
        TicketMeta.status == "resolved", TicketMeta.auto_close_at <= now, PipelineItem.deleted_at.is_(None)))).all()
    for meta, item in due_close:
        if meta.customer_last_reply_at and meta.resolved_at and meta.customer_last_reply_at > meta.resolved_at:
            continue
        await set_status(session, item, meta, "closed")
        out["closed"] += 1
    return out


# ------------------------------------------------------------------ reports

async def report(session, start: date, end: date) -> dict:
    lo, hi = jalali.local_range_utc(start, end)
    rows = (await session.execute(select(TicketMeta, PipelineItem).join(PipelineItem, PipelineItem.id == TicketMeta.item_id)
                                  .where(TicketMeta.created_at >= lo, TicketMeta.created_at < hi, PipelineItem.deleted_at.is_(None)))).all()
    by_cat: dict = {}
    first, res = [], []
    breached = 0
    for m, it in rows:
        by_cat[m.category] = by_cat.get(m.category, 0) + 1
        if m.first_responded_at:
            first.append((m.first_responded_at - m.created_at).total_seconds() / 60)
        if m.resolved_at:
            res.append((m.resolved_at - m.created_at).total_seconds() / 60)
        if m.first_breached or m.resolve_breached:
            breached += 1
    from app.modules.identity.models import User
    from app.modules.surveys.models import SurveyResponse
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    csat = (await session.execute(select(PipelineItem.owner_id, func.avg(SurveyResponse.csat), func.count()).join(
        PipelineItem, PipelineItem.id == SurveyResponse.ticket_item_id).where(SurveyResponse.csat.is_not(None), SurveyResponse.submitted_at >= lo,
                                                                              SurveyResponse.submitted_at < hi).group_by(PipelineItem.owner_id))).all()
    return {"total": len(rows), "by_category": [{"category": k, "label": CATEGORIES.get(k, k), "count": v} for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1])],
            "median_first_response_min": round(statistics.median(first), 1) if first else None,
            "median_resolution_min": round(statistics.median(res), 1) if res else None,
            "sla_breach_rate": round(breached / len(rows) * 100, 1) if rows else 0.0,
            "csat_by_agent": [{"user_id": u, "name": names.get(u, "بدون مسئول"), "avg": round(float(a), 2), "count": n} for u, a, n in csat]}


# ------------------------------------------------------------------ customer portal identity

PORTAL_TTL = timedelta(hours=12)


def portal_token(person_id) -> str:
    s = get_settings()
    return jwt.encode({"typ": "customer", "sub": str(person_id), "exp": utcnow() + PORTAL_TTL}, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_portal_token(tok: str) -> dict:
    s = get_settings()
    d = jwt.decode(tok, s.jwt_secret, algorithms=[s.jwt_algorithm])
    if d.get("typ") != "customer":
        raise jwt.InvalidTokenError("wrong type")
    return d
