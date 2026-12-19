"""Module 7 API: lines, templates, messages and threads, send dialog, batches with review, inbound rules,
settings, and the public gateway webhook."""
import hmac
from datetime import datetime
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.deps import current_user, db, require
from app.core.visibility import can, visible
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.people.models import ContactGroupMember, Person
from app.modules.sms import drivers
from app.modules.sms import service as svc
from app.modules.sms.models import (ACTION_KINDS, BATCH_STATUSES, DRIVER_LABELS, MATCH_KINDS, MESSAGE_STATUSES, SmsBatch,
                                    SmsInboundRule, SmsLine, SmsMessage, SmsSettings, SmsTemplate, TEMPLATE_KINDS)
from app.shared import jalali
from app.shared.search import normalize_fa, normalize_phone

router = APIRouter(tags=["sms"])
public = APIRouter(tags=["sms-public"])
PAGE = 50


def _404(what="مورد"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد"})


def _line_out(l: SmsLine) -> dict:
    return {"id": str(l.id), "name": l.name, "number": l.number, "driver": l.driver,
            "driver_label": DRIVER_LABELS.get(l.driver), "config": svc.mask_config(l.driver_config),
            "send_interval_sec": l.send_interval_sec, "daily_limit": l.daily_limit, "is_default": l.is_default,
            "receives_inbound": l.receives_inbound, "active": l.active,
            "last_send_at": l.last_send_at.isoformat() if l.last_send_at else None}


@router.get("/sms/meta")
async def meta(user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    return {"placeholders": svc.PLACEHOLDERS, "drivers": DRIVER_LABELS, "template_kinds": TEMPLATE_KINDS,
            "statuses": MESSAGE_STATUSES, "batch_statuses": BATCH_STATUSES, "match_kinds": MATCH_KINDS,
            "action_kinds": ACTION_KINDS, "can_manage": can(user, "sms.manage"), "can_approve": can(user, "sms.approve"),
            "can_review": await svc.can_review(session, user)}


# ======================= lines =======================

class LineIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    number: str | None = None
    driver: str | None = None
    config: dict | None = None
    send_interval_sec: int | None = Field(default=None, ge=0, le=3600)
    daily_limit: int | None = Field(default=None, ge=0)
    is_default: bool | None = None
    receives_inbound: bool | None = None
    active: bool | None = None


@router.get("/sms/lines")
async def list_lines(user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(SmsLine).where(SmsLine.tenant_id == current_tenant_id())
                                  .order_by(SmsLine.created_at))).scalars().all()
    return {"items": [_line_out(r) for r in rows]}


async def _apply_line(session, l: SmsLine, body: LineIn):
    d = body.model_dump(exclude_unset=True)
    if "driver" in d and d["driver"] not in drivers.DRIVERS:
        raise Conflict("نوع خط نامعتبر است")
    cfg = d.pop("config", None)
    for k, v in d.items():
        setattr(l, k, v)
    if cfg is not None:
        l.driver_config = svc.merge_config(l.driver_config, cfg)
    if l.driver == "android_gateway" and l.receives_inbound and not (l.driver_config or {}).get("webhook_token"):
        l.driver_config = {**(l.driver_config or {}), "webhook_token": secrets.token_urlsafe(18)}
    if l.is_default:
        from sqlalchemy import update
        await session.execute(update(SmsLine).where(SmsLine.tenant_id == current_tenant_id(), SmsLine.id != l.id)
                              .values(is_default=False))


@router.post("/sms/lines", status_code=201)
async def create_line(body: LineIn, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    if not body.name:
        raise Conflict("نام خط لازم است")
    first = (await session.execute(select(func.count()).select_from(SmsLine).where(
        SmsLine.tenant_id == current_tenant_id()))).scalar_one() == 0
    l = SmsLine(name=body.name, driver="android_gateway")
    session.add(l)
    await _apply_line(session, l, body)
    if first:
        l.is_default = True
    await session.commit()
    return _line_out(l)


async def _line(session, lid) -> SmsLine:
    l = await session.get(SmsLine, lid)
    if l is None or l.tenant_id != current_tenant_id():
        raise _404("خط")
    return l


@router.patch("/sms/lines/{lid}")
async def update_line(lid: uuid.UUID, body: LineIn, user=Depends(require("sms.manage")),
                      session: AsyncSession = Depends(db)):
    l = await _line(session, lid)
    await _apply_line(session, l, body)
    await session.commit()
    return _line_out(l)


@router.delete("/sms/lines/{lid}", status_code=204)
async def delete_line(lid: uuid.UUID, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    l = await _line(session, lid)
    used = (await session.execute(select(func.count()).select_from(SmsMessage).where(SmsMessage.line_id == l.id))).scalar_one()
    if used:
        l.active = False                     # history keeps its line; only switched off
    else:
        await session.delete(l)
    await session.commit()


@router.post("/sms/lines/{lid}/test")
async def test_line(lid: uuid.UUID, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    l = await _line(session, lid)
    return {"ok": await svc.drivers.get_driver(l).health()}


# ======================= templates =======================

class TemplateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    kind: str | None = None
    body: str | None = None
    line_id: uuid.UUID | None = None
    active: bool | None = None


def _tpl_out(t: SmsTemplate) -> dict:
    return {"id": str(t.id), "title": t.title, "kind": t.kind, "kind_label": TEMPLATE_KINDS.get(t.kind), "body": t.body,
            "line_id": str(t.line_id) if t.line_id else None, "active": t.active, **svc.count_parts(t.body)}


@router.get("/sms/templates")
async def list_templates(kind: str | None = None, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    q = select(SmsTemplate).where(SmsTemplate.tenant_id == current_tenant_id())
    if kind:
        q = q.where(SmsTemplate.kind == kind)
    rows = (await session.execute(q.order_by(SmsTemplate.kind, SmsTemplate.title))).scalars().all()
    return {"items": [_tpl_out(r) for r in rows]}


@router.post("/sms/templates", status_code=201)
async def create_template(body: TemplateIn, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    if not body.title or not body.body:
        raise Conflict("عنوان و متن لازم است")
    if body.kind and body.kind not in TEMPLATE_KINDS:
        raise Conflict("نوع نامعتبر است")
    text, unknown = svc.convert_didar(body.body)
    t = SmsTemplate(title=body.title, kind=body.kind or "canned_reply", body=text, line_id=body.line_id)
    session.add(t)
    await session.commit()
    return {**_tpl_out(t), "unconverted": unknown}


@router.patch("/sms/templates/{tid}")
async def update_template(tid: uuid.UUID, body: TemplateIn, user=Depends(require("sms.manage")),
                          session: AsyncSession = Depends(db)):
    t = await session.get(SmsTemplate, tid)
    if t is None or t.tenant_id != current_tenant_id():
        raise _404("پیامک آماده")
    d = body.model_dump(exclude_unset=True)
    if d.get("body"):
        d["body"] = svc.convert_didar(d["body"])[0]
    for k, v in d.items():
        setattr(t, k, v)
    await session.commit()
    return _tpl_out(t)


@router.delete("/sms/templates/{tid}", status_code=204)
async def delete_template(tid: uuid.UUID, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    t = await session.get(SmsTemplate, tid)
    if t is None or t.tenant_id != current_tenant_id():
        raise _404("پیامک آماده")
    await session.delete(t)
    await session.commit()


class PreviewIn(BaseModel):
    body: str
    person_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None


@router.post("/sms/templates/preview")
async def preview_template(body: PreviewIn, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    ctx = await svc.build_context(session, person_id=body.person_id, item_id=body.item_id, user=user)
    text, missing = svc.render(svc.convert_didar(body.body)[0], ctx)
    return {"text": text, "missing": missing, **svc.count_parts(text)}


# ======================= messages and threads =======================

def _msg_out(m: SmsMessage, names: dict) -> dict:
    return {"id": str(m.id), "direction": m.direction, "number": m.number, "line_id": str(m.line_id) if m.line_id else None,
            "person_id": str(m.person_id) if m.person_id else None, "name": names.get(m.person_id) or m.recipient_name,
            "item_id": str(m.item_id) if m.item_id else None, "body": m.body, "status": m.status,
            "status_label": MESSAGE_STATUSES.get(m.status), "kind": m.kind, "parts": m.parts, "error": m.error,
            "batch_id": str(m.batch_id) if m.batch_id else None, "attempts": m.attempts,
            "scheduled_at": m.scheduled_at.isoformat() if m.scheduled_at else None,
            "sent_at": m.sent_at.isoformat() if m.sent_at else None,
            "created_at": m.created_at.isoformat(), "read": m.read_at is not None, "actions": m.action_log or []}


async def _names(session, msgs) -> dict:
    ids = {m.person_id for m in msgs if m.person_id}
    if not ids:
        return {}
    rows = (await session.execute(select(Person.id, Person.display_name).where(Person.id.in_(ids)))).all()
    return {i: n for i, n in rows}


@router.get("/sms/messages")
async def list_messages(folder: str = "inbox", line_id: uuid.UUID | None = None, unread: bool = False,
                        q: str | None = None, page: int = 1, user=Depends(require("sms.panel")),
                        session: AsyncSession = Depends(db)):
    """folder: inbox | sent | scheduled | review."""
    st = select(SmsMessage).where(SmsMessage.tenant_id == current_tenant_id())
    if folder == "inbox":
        st = st.where(SmsMessage.direction == "in")
        if unread:
            st = st.where(SmsMessage.read_at.is_(None))
    elif folder == "sent":
        st = st.where(SmsMessage.direction == "out", SmsMessage.status.in_(("sent", "delivered", "failed")))
    elif folder == "scheduled":
        st = st.where(SmsMessage.direction == "out", SmsMessage.status == "queued")
    elif folder == "review":
        st = st.where(SmsMessage.status == "pending_review")
    if line_id:
        st = st.where(SmsMessage.line_id == line_id)
    if q and q.strip():
        n = normalize_phone(q)
        st = st.where(or_(SmsMessage.body.ilike(f"%{normalize_fa(q.strip())}%"), SmsMessage.number.like(f"%{n}%") if n else False))
    total = (await session.execute(select(func.count()).select_from(st.subquery()))).scalar_one()
    rows = (await session.execute(st.order_by(SmsMessage.created_at.desc()).limit(PAGE).offset((page - 1) * PAGE))).scalars().all()
    names = await _names(session, rows)
    unread_n = (await session.execute(select(func.count()).select_from(SmsMessage).where(
        SmsMessage.tenant_id == current_tenant_id(), SmsMessage.direction == "in", SmsMessage.read_at.is_(None)))).scalar_one()
    return {"total": total, "page": page, "unread": unread_n, "items": [_msg_out(m, names) for m in rows]}


@router.get("/sms/counts")
async def counts(user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    def c(*w):
        return select(func.count()).select_from(SmsMessage).where(SmsMessage.tenant_id == current_tenant_id(), *w)
    return {"inbox": (await session.execute(c(SmsMessage.direction == "in", SmsMessage.read_at.is_(None)))).scalar_one(),
            "scheduled": (await session.execute(c(SmsMessage.direction == "out", SmsMessage.status == "queued"))).scalar_one(),
            "review": (await session.execute(c(SmsMessage.status == "pending_review"))).scalar_one(),
            "batches_waiting": (await session.execute(select(func.count()).select_from(SmsBatch).where(
                SmsBatch.tenant_id == current_tenant_id(), SmsBatch.status == "awaiting_approval"))).scalar_one(),
            **(await _today(session, c))}


async def _today(session, c) -> dict:
    from app.shared import jalali
    t0 = jalali.local_day_start_utc(jalali.tehran_today())
    return {"sent_today": (await session.execute(c(SmsMessage.direction == "out", SmsMessage.sent_at >= t0))).scalar_one(),
            "failed_today": (await session.execute(c(SmsMessage.direction == "out", SmsMessage.status == "failed", SmsMessage.created_at >= t0))).scalar_one(),
            "received_today": (await session.execute(c(SmsMessage.direction == "in", SmsMessage.created_at >= t0))).scalar_one()}


@router.get("/sms/threads")
async def thread(number: str, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    n = normalize_phone(number)
    rows = (await session.execute(select(SmsMessage).where(
        SmsMessage.tenant_id == current_tenant_id(), SmsMessage.number == n,
        SmsMessage.status.notin_(("cancelled", "draft"))).order_by(SmsMessage.created_at).limit(300))).scalars().all()
    for m in rows:
        if m.direction == "in" and m.read_at is None:
            m.read_at = utcnow()
    p = await svc.person_by_number(session, n)
    names = await _names(session, rows)
    await session.commit()
    return {"number": n, "person": {"id": str(p.id), "name": p.display_name} if p else None,
            "items": [_msg_out(m, names) for m in rows]}


@router.post("/sms/messages/{mid}/read", status_code=204)
async def mark_read(mid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    m = await session.get(SmsMessage, mid)
    if m is None or m.tenant_id != current_tenant_id():
        raise _404("پیامک")
    m.read_at = m.read_at or utcnow()
    await session.commit()


@router.post("/sms/messages/{mid}/cancel", status_code=204)
async def cancel_message(mid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    m = await session.get(SmsMessage, mid)
    if m is None or m.tenant_id != current_tenant_id():
        raise _404("پیامک")
    await svc.remove_message(session, m, user)
    await session.commit()


@router.get("/sms/timeline")
async def sms_timeline(person_id: uuid.UUID | None = None, item_id: uuid.UUID | None = None,
                       user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Messages shown on a person's or deal's timeline; visible to whoever may see the record."""
    from app.modules.pipelines.models import PipelineItem
    if not (person_id or item_id):
        raise HTTPException(422, detail={"code": "target", "message": "مورد را مشخص کنید"})
    if person_id and not (await session.execute(visible(select(Person.id).where(Person.id == person_id), user,
                                                         "person", Person))).first():
        raise _404("شخص")
    if item_id:
        it = await session.get(PipelineItem, item_id)
        if it is None or not (await session.execute(visible(select(PipelineItem.id).where(
                PipelineItem.id == item_id), user, it.kind, PipelineItem))).first():
            raise _404("رکورد")
    conds = []
    if person_id:
        conds.append(SmsMessage.person_id == person_id)
    if item_id:
        conds.append(SmsMessage.item_id == item_id)
    rows = (await session.execute(select(SmsMessage).where(
        SmsMessage.tenant_id == current_tenant_id(), or_(*conds),
        SmsMessage.status.in_(("sent", "delivered", "failed", "received"))).order_by(SmsMessage.created_at.desc())
        .limit(100))).scalars().all()
    return {"items": [_msg_out(m, await _names(session, rows)) for m in rows]}


# ======================= send dialog =======================

class SendIn(BaseModel):
    line_id: uuid.UUID | None = None
    person_ids: list[uuid.UUID] = []
    group_ids: list[uuid.UUID] = []
    numbers: list[str] = []
    audience: dict | None = None
    body: str | None = None
    template_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    scheduled_at: datetime | None = None
    marketing: bool = False
    as_batch: bool = False
    name: str | None = None
    confirm_long: bool = False


async def _expand_people(session, user, body: SendIn) -> list:
    ids = list(body.person_ids)
    if body.group_ids:
        ids += list((await session.execute(select(ContactGroupMember.member_id).where(
            ContactGroupMember.group_id.in_(body.group_ids)))).scalars().all())
    if body.audience:
        from app.shared.filter_engine import apply_filter
        ids += list((await session.execute(apply_filter(select(Person.id), body.audience, "person", user))).scalars().all())
    return list(dict.fromkeys(ids))


async def _source(session, body: SendIn) -> tuple[str, uuid.UUID | None]:
    tpl = await session.get(SmsTemplate, body.template_id) if body.template_id else None
    text = body.body or (tpl.body if tpl else None)
    if not text:
        raise Conflict("متن یا قالب پیامک را مشخص کنید")
    return svc.convert_didar(text)[0], tpl.id if tpl else None


@router.post("/sms/send/preview")
async def send_preview(body: SendIn, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    text, _ = await _source(session, body)
    pids = await _expand_people(session, user, body)
    st = await svc.get_settings(session)
    total = len(pids) + len(body.numbers)
    samples = []
    for pid in pids[:3]:
        t, missing = svc.render(text, await svc.build_context(session, person_id=pid, item_id=body.item_id, user=user))
        samples.append({"person_id": str(pid), "text": t, "missing": missing, **svc.count_parts(t)})
    if not samples and body.numbers:
        t, missing = svc.render(text, await svc.build_context(session, item_id=body.item_id, user=user))
        samples.append({"person_id": None, "text": t, "missing": missing, **svc.count_parts(t)})
    parts = max((s["parts"] for s in samples), default=svc.count_parts(text)["parts"])
    return {"recipients": total, "samples": samples, "parts_each": parts, "total_parts": parts * total,
            "needs_approval": total > st.bulk_approval_threshold, "threshold": st.bulk_approval_threshold}


@router.post("/sms/send")
async def send(body: SendIn, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    text, tpl_id = await _source(session, body)
    pids = await _expand_people(session, user, body)
    st = await svc.get_settings(session)
    total = len(pids) + len(body.numbers)
    if total == 0:
        raise Conflict("گیرنده‌ای انتخاب نشده است")
    if body.as_batch or total > st.bulk_approval_threshold:
        batch = await svc.create_batch(session, user=user, name=body.name or f"ارسال {jalali.fa_digits(total)} نفره",
                                       body=text, template_id=tpl_id, line_id=body.line_id, person_ids=pids,
                                       numbers=body.numbers, marketing=True)
        await session.commit()
        return {"mode": "batch", "batch_id": str(batch.id), "status": batch.status, "total": batch.total}
    line = await session.get(SmsLine, body.line_id) if body.line_id else None
    queued, skipped = 0, {}
    targets = [(await svc.primary_mobile(session, pid), pid) for pid in pids] + \
              [(n, (await svc.person_by_number(session, n)).id if await svc.person_by_number(session, n) else None) for n in body.numbers]
    for number, pid in targets:
        if not number:
            skipped["no_mobile"] = skipped.get("no_mobile", 0) + 1
            continue
        ctx = await svc.build_context(session, person_id=pid, item_id=body.item_id, user=user)
        t, _ = svc.render(text, ctx)
        try:
            await svc.enqueue(session, number=number, body=t, user=user, line=line, person_id=pid,
                              item_id=body.item_id, template_id=tpl_id, kind="manual", marketing=body.marketing,
                              scheduled_at=body.scheduled_at, confirm_long=body.confirm_long)
            queued += 1
        except svc.Skip as e:
            skipped[e.reason] = skipped.get(e.reason, 0) + 1
    if queued == 0 and skipped:
        raise Conflict("پیامکی در صف نرفت: " + "، ".join(f"{k} ({v})" for k, v in skipped.items()))
    await session.commit()
    return {"mode": "direct", "queued": queued, "skipped": skipped}


# ======================= batches =======================

def _batch_out(b: SmsBatch, counts: dict | None = None) -> dict:
    return {"id": str(b.id), "name": b.name, "status": b.status, "status_label": BATCH_STATUSES.get(b.status),
            "total": b.total, "line_id": str(b.line_id) if b.line_id else None, "review_required": b.review_required,
            "stop_on_error": b.stop_on_error, "pause_reason": b.pause_reason, "report": b.report,
            "body": b.body, "created_at": b.created_at.isoformat(), "requested_by": str(b.requested_by) if b.requested_by else None,
            "approved_by": str(b.approved_by) if b.approved_by else None, "counts": counts}


async def _batch(session, bid) -> SmsBatch:
    b = await session.get(SmsBatch, bid)
    if b is None or b.tenant_id != current_tenant_id():
        raise _404("دسته")
    return b


@router.get("/sms/batches")
async def list_batches(status: str | None = None, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    q = select(SmsBatch).where(SmsBatch.tenant_id == current_tenant_id())
    if status:
        q = q.where(SmsBatch.status == status)
    rows = (await session.execute(q.order_by(SmsBatch.created_at.desc()).limit(100))).scalars().all()
    return {"items": [_batch_out(b, await svc.batch_counts(session, b.id)) for b in rows]}


@router.post("/sms/batches", status_code=201)
async def create_batch(body: SendIn, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    text, tpl_id = await _source(session, body)
    pids = await _expand_people(session, user, body)
    b = await svc.create_batch(session, user=user, name=body.name or "دسته‌ی پیامک", body=text, template_id=tpl_id,
                               line_id=body.line_id, person_ids=pids, numbers=body.numbers, marketing=True)
    await session.commit()
    return _batch_out(b, await svc.batch_counts(session, b.id))


@router.get("/sms/batches/{bid}")
async def get_batch(bid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    b = await _batch(session, bid)
    rows = (await session.execute(select(SmsMessage).where(SmsMessage.batch_id == b.id, SmsMessage.status != "cancelled")
                                  .order_by(SmsMessage.created_at, SmsMessage.id).limit(2000))).scalars().all()
    names = await _names(session, rows)
    st = await svc.get_settings(session)
    return {**_batch_out(b, await svc.batch_counts(session, b.id)), "messages": [_msg_out(m, names) for m in rows],
            "threshold": st.bulk_approval_threshold, "can_review": await svc.can_review(session, user),
            "can_approve": can(user, "sms.approve")}


class NameIn(BaseModel):
    name: str


@router.patch("/sms/messages/{mid}/name")
async def edit_name(mid: uuid.UUID, body: NameIn, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    m = await session.get(SmsMessage, mid)
    if m is None or m.tenant_id != current_tenant_id():
        raise _404("پیامک")
    await svc.edit_recipient_name(session, m, body.name, user)
    await session.commit()
    return _msg_out(m, await _names(session, [m]))


async def _batch_action(bid, session, user, fn):
    b = await _batch(session, bid)
    await fn(b)
    await session.commit()
    return _batch_out(b, await svc.batch_counts(session, b.id))


@router.post("/sms/batches/{bid}/send")
async def batch_send(bid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    return await _batch_action(bid, session, user, lambda b: svc.send_batch(session, b, user))


@router.post("/sms/batches/{bid}/approve")
async def batch_approve(bid: uuid.UUID, user=Depends(require("sms.approve")), session: AsyncSession = Depends(db)):
    return await _batch_action(bid, session, user, lambda b: svc.approve_batch(session, b, user))


@router.post("/sms/batches/{bid}/pause")
async def batch_pause(bid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    return await _batch_action(bid, session, user, lambda b: svc.pause_batch(session, b, "توقف دستی"))


@router.post("/sms/batches/{bid}/resume")
async def batch_resume(bid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    return await _batch_action(bid, session, user, lambda b: svc.resume_batch(session, b, user))


@router.post("/sms/batches/{bid}/cancel")
async def batch_cancel(bid: uuid.UUID, user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    return await _batch_action(bid, session, user, lambda b: svc.cancel_batch(session, b, user))


# ======================= inbound rules and settings =======================

class RuleIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    active: bool | None = None
    line_ids: list[uuid.UUID] | None = None
    match_kind: str | None = None
    match_text: str | None = None
    sender_prefixes: list[str] | None = None
    sender_must_be_contact: bool | None = None
    sender_group_ids: list[uuid.UUID] | None = None
    actions: list[dict] | None = None
    order: int | None = None


def _rule_out(r: SmsInboundRule) -> dict:
    return {"id": str(r.id), "title": r.title, "active": r.active, "line_ids": r.line_ids, "match_kind": r.match_kind,
            "match_text": r.match_text, "sender_prefixes": r.sender_prefixes, "sender_must_be_contact": r.sender_must_be_contact,
            "sender_group_ids": r.sender_group_ids, "actions": r.actions, "order": r.order}


def _check_rule(d: dict):
    if d.get("match_kind") and d["match_kind"] not in MATCH_KINDS:
        raise Conflict("شرط متن نامعتبر است")
    for a in d.get("actions") or []:
        if (a.get("kind") or a.get("type")) not in ACTION_KINDS:
            raise Conflict("عمل نامعتبر است")
        if (a.get("kind") or a.get("type")) == "call_url" and not str(a.get("url", "")).startswith(("http://", "https://")):
            raise Conflict("آدرس فراخوانی باید با http یا https شروع شود")


@router.get("/sms/rules")
async def list_rules(user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(SmsInboundRule).where(SmsInboundRule.tenant_id == current_tenant_id())
                                  .order_by(SmsInboundRule.order, SmsInboundRule.created_at))).scalars().all()
    return {"items": [_rule_out(r) for r in rows]}


@router.post("/sms/rules", status_code=201)
async def create_rule(body: RuleIn, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    d = body.model_dump(exclude_unset=True, mode="json")
    if not d.get("title"):
        raise Conflict("عنوان قانون لازم است")
    _check_rule(d)
    r = SmsInboundRule(**d)
    session.add(r)
    await session.commit()
    return _rule_out(r)


@router.patch("/sms/rules/{rid}")
async def update_rule(rid: uuid.UUID, body: RuleIn, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    r = await session.get(SmsInboundRule, rid)
    if r is None or r.tenant_id != current_tenant_id():
        raise _404("قانون")
    d = body.model_dump(exclude_unset=True, mode="json")
    _check_rule(d)
    for k, v in d.items():
        setattr(r, k, v)
    await session.commit()
    return _rule_out(r)


@router.delete("/sms/rules/{rid}", status_code=204)
async def delete_rule(rid: uuid.UUID, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    r = await session.get(SmsInboundRule, rid)
    if r is None or r.tenant_id != current_tenant_id():
        raise _404("قانون")
    await session.delete(r)
    await session.commit()


class SettingsIn(BaseModel):
    bulk_approval_threshold: int | None = Field(default=None, ge=1, le=100000)
    quiet_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    reviewers: list[uuid.UUID] | None = None
    report_recipients: list[uuid.UUID] | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=10)


def _settings_out(s: SmsSettings) -> dict:
    return {"bulk_approval_threshold": s.bulk_approval_threshold, "quiet_start": s.quiet_start, "quiet_end": s.quiet_end,
            "reviewers": s.reviewers, "report_recipients": s.report_recipients, "max_attempts": s.max_attempts}


@router.get("/sms/settings")
async def get_settings_(user=Depends(require("sms.panel")), session: AsyncSession = Depends(db)):
    s = await svc.get_settings(session)
    await session.commit()
    return _settings_out(s)


@router.put("/sms/settings")
async def put_settings(body: SettingsIn, user=Depends(require("sms.manage")), session: AsyncSession = Depends(db)):
    s = await svc.get_settings(session)
    for k, v in body.model_dump(exclude_unset=True, mode="json").items():
        setattr(s, k, v)
    await session.commit()
    return _settings_out(s)


class ConvertIn(BaseModel):
    text: str


@router.post("/sms/convert-didar")
async def convert_didar(body: ConvertIn, user=Depends(require("sms.panel"))):
    text, unknown = svc.convert_didar(body.text)
    return {"text": text, "unconverted": unknown}


# ======================= gateway webhook (no login) =======================

@public.post("/sms/webhook/{line_id}/{token}")
async def gateway_webhook(line_id: uuid.UUID, token: str, request: Request):
    """Android gateway app events: sms:received (inbound), sms:delivered / sms:failed (status)."""
    from app.core.db import sessionmaker
    async with sessionmaker()() as session:
        line = await session.get(SmsLine, line_id)
        expected = (line.driver_config or {}).get("webhook_token") if line else None
        if line is None or not expected or not hmac.compare_digest(str(expected), token) or not line.active:
            raise _404("خط")
        set_tenant(line.tenant_id)
        set_actor(Actor(type="system", name="گیت‌وی پیامک"))
        try:
            data = await request.json()
        except ValueError:
            raise HTTPException(422, detail={"code": "bad_json", "message": "بدنه نامعتبر است"})
        event, payload = str(data.get("event", "")), data.get("payload") or {}
        if event == "sms:received":
            if not line.receives_inbound:
                return {"ok": True, "ignored": True}
            await svc.receive_inbound(session, line, str(payload.get("phoneNumber", "")), str(payload.get("message", "")),
                                      provider_id=str(data.get("id") or payload.get("messageId") or "") or None)
        elif event in ("sms:delivered", "sms:failed", "sms:sent"):
            mid = str(payload.get("messageId") or "")
            m = (await session.execute(select(SmsMessage).where(SmsMessage.line_id == line.id,
                                                                SmsMessage.provider_message_id == mid))).scalar_one_or_none() if mid else None
            if m is not None:
                if event == "sms:delivered":
                    m.status, m.delivered_at = "delivered", utcnow()
                elif event == "sms:failed":
                    m.status, m.error = "failed", str(payload.get("reason", "failed"))[:200]
        await session.commit()
    return {"ok": True}
