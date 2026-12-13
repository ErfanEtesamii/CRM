"""Module 12.3 API: staff desk + customer portal (mobile + OTP, own tickets only)."""
import uuid
from datetime import date, timedelta

import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.deps import db, require
from app.core.visibility import visible
from app.modules.club import service as club
from app.modules.common import bad, nf, public_call
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.pipelines.models import PipelineItem
from app.modules.tickets import service as svc
from app.modules.tickets.models import CATEGORIES, CHANNELS, PRIORITIES, STATUSES, SlaPolicy, TicketMessage, TicketMeta
from app.shared import jalali
from app.shared.search import normalize_phone
from app.shared.storage import storage

router = APIRouter(prefix="/tickets", tags=["tickets"])
public = APIRouter(prefix="/support-portal", tags=["support-portal"])
MANAGE = require("tickets.manage")
ALLOWED = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_FILE, MAX_FILES = 5 * 1024 * 1024, 5


async def _get(session, user, iid) -> tuple[PipelineItem, TicketMeta]:
    item = (await session.execute(visible(select(PipelineItem).where(PipelineItem.id == iid, PipelineItem.deleted_at.is_(None)), user, "case", PipelineItem))).scalar_one_or_none()
    meta = await svc.meta_of(session, iid) if item else None
    if item is None or meta is None:
        raise nf("درخواست پیدا نشد")
    return item, meta


def _row(item: PipelineItem, m: TicketMeta, names: dict | None = None) -> dict:
    return {"id": item.id, "number": item.number, "title": item.title, "person_id": item.person_id, "owner_id": item.owner_id,
            "owner_name": (names or {}).get(item.owner_id), "status": m.status, "status_label": STATUSES[m.status], "category": m.category,
            "category_label": CATEGORIES.get(m.category), "priority": m.priority, "priority_label": PRIORITIES[m.priority], "channel": m.channel,
            "created_at": m.created_at, "first_response_due": m.first_response_due, "resolution_due": m.resolution_due,
            "first_responded_at": m.first_responded_at, "resolved_at": m.resolved_at, "related_deal_id": m.related_deal_id,
            "sla": {"first_warned": m.first_warned, "first_breached": m.first_breached, "resolve_warned": m.resolve_warned, "resolve_breached": m.resolve_breached}}


def _msg(m: TicketMessage, names: dict) -> dict:
    return {"id": m.id, "direction": m.direction, "author": names.get(m.author_user_id), "body": m.body, "at": m.at,
            "attachments": [{"index": i, "name": a.get("name"), "size": a.get("size"), "content_type": a.get("content_type")} for i, a in enumerate(m.attachments or [])]}


async def _save_files(item_id, files: list[UploadFile] | None) -> list[dict]:
    out = []
    for f in (files or [])[:MAX_FILES]:
        ext = ALLOWED.get(f.content_type or "")
        data = await f.read(MAX_FILE + 1)
        if ext is None:
            raise Conflict("فقط عکس (JPG، PNG یا WebP) پیوست می‌شود")
        if len(data) > MAX_FILE:
            raise Conflict("حجم هر عکس حداکثر ۵ مگابایت است")
        key = f"tickets/{item_id}/{uuid.uuid4().hex}.{ext}"
        storage().put(key, data)
        out.append({"key": key, "name": (f.filename or f"photo.{ext}")[:100], "size": len(data), "content_type": f.content_type})
    return out


# ------------------------------------------------------------------ staff

@router.get("")
async def list_tickets(status: str | None = None, priority: str | None = None, category: str | None = None, owner_id: uuid.UUID | None = None,
                       breached: bool = False, limit: int = 100, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    stmt = visible(select(TicketMeta, PipelineItem).join(PipelineItem, PipelineItem.id == TicketMeta.item_id).where(PipelineItem.deleted_at.is_(None)), user, "case", PipelineItem)
    if status:
        stmt = stmt.where(TicketMeta.status == status)
    if priority:
        stmt = stmt.where(TicketMeta.priority == priority)
    if category:
        stmt = stmt.where(TicketMeta.category == category)
    if owner_id:
        stmt = stmt.where(PipelineItem.owner_id == owner_id)
    if breached:
        stmt = stmt.where((TicketMeta.first_breached.is_(True)) | (TicketMeta.resolve_breached.is_(True)))
    rows = (await session.execute(stmt.order_by(TicketMeta.created_at.desc()).limit(min(limit, 500)))).all()
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    return [_row(i, m, names) for m, i in rows]


class TicketIn(BaseModel):
    person_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=250)
    body: str | None = None
    category: str = "other"
    priority: str = "medium"
    channel: str = "phone"
    related_deal_id: uuid.UUID | None = None


@router.post("", status_code=201)
async def create(body: TicketIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    if body.channel not in CHANNELS:
        raise bad(Conflict("کانال نامعتبر است"))
    try:
        item, meta = await svc.create_ticket(session, person_id=body.person_id, subject=body.subject, body=body.body, category=body.category,
                                              priority=body.priority, channel=body.channel, related_deal_id=body.related_deal_id, user=user, owner_id=user.id)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return _row(item, meta)


@router.get("/report")
async def report(start: date | None = None, end: date | None = None, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    end = end or jalali.tehran_today()
    return await svc.report(session, start or end - timedelta(days=30), end)


@router.get("/settings")
async def get_settings_(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    p = await svc.default_policy(session)
    await session.commit()
    return {"texts": await modset.get(session, "tickets"), "sla": {"id": p.id, "targets": p.targets, "day_start": p.day_start, "day_end": p.day_end}}


class SettingsIn(BaseModel):
    portal_sms: str | None = None
    opened_sms: str | None = None
    auto_close_days: int | None = Field(default=None, ge=1, le=30)
    targets: dict | None = None
    day_start: str | None = None
    day_end: str | None = None


@router.put("/settings")
async def put_settings(body: SettingsIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    p = await svc.default_policy(session)
    if body.targets is not None:
        for pr in PRIORITIES:
            t = body.targets.get(pr) or {}
            if not (isinstance(t.get("first"), int) and isinstance(t.get("resolve"), int) and 0 < t["first"] <= t["resolve"]):
                raise bad(Conflict("برای هر اولویت زمان پاسخ اول و زمان حل را (به دقیقه، پاسخ اول کوچک‌تر) وارد کنید"))
        p.targets = {pr: body.targets[pr] for pr in PRIORITIES}
    if body.day_start or body.day_end:
        s, e = body.day_start or p.day_start, body.day_end or p.day_end
        try:
            if svc._hm(e) <= svc._hm(s):
                raise ValueError
        except (ValueError, IndexError):
            raise bad(Conflict("ساعت شروع و پایان نامعتبر است"))
        p.day_start, p.day_end = s, e
    vals = {k: v for k, v in {"portal_sms": body.portal_sms, "opened_sms": body.opened_sms, "auto_close_days": body.auto_close_days}.items() if v is not None}
    await modset.put(session, "tickets", vals)
    await session.commit()
    return {"ok": True}


@router.get("/{iid}")
async def detail(iid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    item, meta = await _get(session, user, iid)
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    msgs = (await session.execute(select(TicketMessage).where(TicketMessage.item_id == iid).order_by(TicketMessage.at))).scalars().all()
    return {**_row(item, meta, names), "messages": [_msg(m, names) for m in msgs]}


class ReplyIn(BaseModel):
    body: str = ""
    internal: bool = False


@router.post("/{iid}/reply")
async def reply(iid: uuid.UUID, body: ReplyIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    item, meta = await _get(session, user, iid)
    try:
        m = await svc.reply(session, item, body.body, "note" if body.internal else "staff", user=user)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"id": m.id, "status": meta.status}


class PatchIn(BaseModel):
    status: str | None = None
    priority: str | None = None
    category: str | None = None
    owner_id: uuid.UUID | None = None


@router.patch("/{iid}")
async def patch(iid: uuid.UUID, body: PatchIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    item, meta = await _get(session, user, iid)
    try:
        await svc.update_meta(session, item, meta, category=body.category, priority=body.priority)
        if body.owner_id:
            from app.modules.pipelines import service as pipe_svc
            await pipe_svc.update_item(session, item, {"owner_id": body.owner_id}, user=user)
        if body.status:
            await svc.set_status(session, item, meta, body.status, user=user)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return _row(item, meta)


@router.get("/{iid}/messages/{mid}/files/{idx}")
async def staff_file(iid: uuid.UUID, mid: uuid.UUID, idx: int, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    await _get(session, user, iid)
    m = await session.get(TicketMessage, mid)
    if m is None or m.item_id != iid or idx >= len(m.attachments or []):
        raise nf()
    a = m.attachments[idx]
    return Response(storage().get(a["key"]), media_type=a.get("content_type") or "application/octet-stream")


# ------------------------------------------------------------------ customer portal

class OtpReq(BaseModel):
    mobile: str


class OtpVerify(BaseModel):
    mobile: str
    code: str


async def _person_by_mobile(session, mobile: str):
    from app.modules.people.models import ContactPhone, Person
    n = normalize_phone(mobile)
    ph = (await session.execute(select(ContactPhone).where(ContactPhone.number_norm == n, ContactPhone.owner_type == "person"))).scalars().first()
    return (await session.get(Person, ph.owner_id) if ph else None), n


@public.post("/otp")
async def portal_otp(body: OtpReq):
    async def fn(session):
        p, n = await _person_by_mobile(session, body.mobile)
        if p is not None:                                  # same answer either way: never reveal who is a customer
            await club.send_otp(session, n, "support")
        return {"sent": True}
    return await public_call(fn, "پورتال پشتیبانی")


@public.post("/login")
async def portal_login(body: OtpVerify):
    async def fn(session):
        p, n = await _person_by_mobile(session, body.mobile)
        await club.verify_otp(session, n, body.code, "support")
        if p is None:
            raise Conflict("مشتری با این شماره پیدا نشد")
        return {"token": svc.portal_token(p.id), "name": p.display_name}
    return await public_call(fn, "پورتال پشتیبانی")


def _pid(request: Request) -> uuid.UUID:
    try:
        return uuid.UUID(svc.decode_portal_token(request.headers.get("authorization", "").removeprefix("Bearer ").strip())["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, detail={"code": "no_token", "message": "ابتدا وارد شوید"})


@public.get("/orders")
async def portal_orders(request: Request):
    pid = _pid(request)

    async def fn(session):
        rows = (await session.execute(select(PipelineItem).where(PipelineItem.person_id == pid, PipelineItem.kind == "deal", PipelineItem.deleted_at.is_(None))
                                      .order_by(PipelineItem.created_at.desc()).limit(30))).scalars().all()
        return [{"id": r.id, "number": r.number, "title": r.title, "date": jalali.format_jalali_date(r.created_at.date())} for r in rows]
    return await public_call(fn, "پورتال پشتیبانی")


async def _own(session, pid, iid) -> tuple[PipelineItem, TicketMeta]:
    item = await session.get(PipelineItem, iid)
    meta = await svc.meta_of(session, iid) if item else None
    if item is None or meta is None or item.person_id != pid or item.deleted_at is not None:
        raise nf("درخواست پیدا نشد")
    return item, meta


@public.get("/tickets")
async def portal_list(request: Request):
    pid = _pid(request)

    async def fn(session):
        rows = (await session.execute(select(TicketMeta, PipelineItem).join(PipelineItem, PipelineItem.id == TicketMeta.item_id).where(
            PipelineItem.person_id == pid, PipelineItem.deleted_at.is_(None)).order_by(TicketMeta.created_at.desc()))).all()
        return [{"id": i.id, "number": i.number, "title": i.title, "status": m.status, "status_label": STATUSES[m.status],
                 "created": jalali.format_jalali_date(m.created_at.date())} for m, i in rows]
    return await public_call(fn, "پورتال پشتیبانی")


@public.post("/tickets", status_code=201)
async def portal_create(request: Request, subject: str = Form(""), body: str = Form(""), category: str = Form("other"), related_deal_id: uuid.UUID | None = Form(None),
                        files: list[UploadFile] = File(default=[])):
    pid = _pid(request)

    async def fn(session):
        tmp = uuid.uuid4()
        atts = await _save_files(tmp, files)
        item, meta = await svc.create_ticket(session, person_id=pid, subject=subject, body=body, category=category, channel="portal",
                                              related_deal_id=related_deal_id, attachments=atts)
        return {"id": item.id, "number": item.number}
    return await public_call(fn, "پورتال پشتیبانی")


@public.get("/tickets/{iid}")
async def portal_detail(iid: uuid.UUID, request: Request):
    pid = _pid(request)

    async def fn(session):
        item, meta = await _own(session, pid, iid)
        names = dict((await session.execute(select(User.id, User.full_name))).all())
        msgs = (await session.execute(select(TicketMessage).where(TicketMessage.item_id == iid, TicketMessage.direction != "note").order_by(TicketMessage.at))).scalars().all()
        return {"id": item.id, "number": item.number, "title": item.title, "status": meta.status, "status_label": STATUSES[meta.status],
                "messages": [{**_msg(m, names), "author": "شما" if m.direction == "customer" else "پشتیبانی فرازهنر"} for m in msgs]}
    return await public_call(fn, "پورتال پشتیبانی")


@public.post("/tickets/{iid}/reply")
async def portal_reply(iid: uuid.UUID, request: Request, body: str = Form(""), files: list[UploadFile] = File(default=[])):
    pid = _pid(request)

    async def fn(session):
        item, meta = await _own(session, pid, iid)
        atts = await _save_files(iid, files)
        await svc.reply(session, item, body, "customer", attachments=atts)
        return {"ok": True}
    return await public_call(fn, "پورتال پشتیبانی")


@public.get("/tickets/{iid}/messages/{mid}/files/{idx}")
async def portal_file(iid: uuid.UUID, mid: uuid.UUID, idx: int, request: Request):
    pid = _pid(request)

    async def fn(session):
        await _own(session, pid, iid)
        m = await session.get(TicketMessage, mid)
        if m is None or m.item_id != iid or m.direction == "note" or idx >= len(m.attachments or []):
            raise nf()
        a = m.attachments[idx]
        return Response(storage().get(a["key"]), media_type=a.get("content_type") or "application/octet-stream")
    return await public_call(fn, "پورتال پشتیبانی")
