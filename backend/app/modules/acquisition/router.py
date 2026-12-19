"""Customer acquisition API: hub overview, booking links, lead-capture events, occasion reminders, caller ID."""
import secrets
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import current_tenant_id
from app.core.deps import client_ip, current_user, db, require
from app.modules.acquisition import service as svc
from app.modules.acquisition.models import (DEFAULT_WEEKLY, Booking, BookingPage, CallEvent, CaptureEvent, CaptureLead,
                                            OccasionReminder)
from app.modules.common import bad, nf, public_call
from app.core.visibility import can
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.shared import jalali

router = APIRouter(prefix="/acquisition", tags=["acquisition"])
public = APIRouter(prefix="/acquisition-public", tags=["acquisition-public"])
MANAGE = require("acquisition.manage")


def _base() -> str:
    return get_settings().public_base_url.rstrip("/")


def _tid():
    return current_tenant_id()


def _month_start():
    t = jalali.tehran_today()
    s, _ = jalali.month_bounds(t)
    return jalali.local_day_start_utc(s)


# ---------------------------------------------------------------- hub overview

@router.get("/overview")
async def overview(user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Every acquisition channel with this month's count, so the hub shows the whole picture in one card."""
    from app.modules.club.models import ClubMember
    from app.modules.forms.models import FormSubmission, WebForm
    from app.modules.warranty.models import WarrantySerial
    since, tid = _month_start(), _tid()

    async def cnt(q):
        return (await session.execute(q)).scalar_one() or 0
    forms_n = await cnt(select(func.count()).select_from(FormSubmission).where(FormSubmission.tenant_id == tid, FormSubmission.status == "ok",
                                                                               FormSubmission.created_at >= since))
    bookings_n = await cnt(select(func.count()).select_from(Booking).where(Booking.tenant_id == tid, Booking.status == "booked",
                                                                           Booking.created_at >= since))
    leads_n = await cnt(select(func.count()).select_from(CaptureLead).where(CaptureLead.tenant_id == tid, CaptureLead.created_at >= since))
    hot_n = await cnt(select(func.count()).select_from(CaptureLead).where(CaptureLead.tenant_id == tid, CaptureLead.created_at >= since,
                                                                          CaptureLead.rating == "hot"))
    warranty_n = await cnt(select(func.count()).select_from(WarrantySerial).where(WarrantySerial.tenant_id == tid,
                                                                                  WarrantySerial.activated_at >= since))
    club_n = await cnt(select(func.count()).select_from(ClubMember).where(ClubMember.tenant_id == tid, ClubMember.joined_at >= since))
    calls_n = await cnt(select(func.count()).select_from(CallEvent).where(CallEvent.tenant_id == tid, CallEvent.created_at >= since))
    new_callers = await cnt(select(func.count()).select_from(CallEvent).where(CallEvent.tenant_id == tid, CallEvent.created_at >= since,
                                                                              CallEvent.person_id.is_(None)))
    active_forms = await cnt(select(func.count()).select_from(WebForm).where(WebForm.tenant_id == tid, WebForm.active.is_(True)))
    my_page = (await session.execute(select(BookingPage).where(BookingPage.tenant_id == tid, BookingPage.user_id == user.id))).scalar_one_or_none()
    pages_n = await cnt(select(func.count()).select_from(BookingPage).where(BookingPage.tenant_id == tid, BookingPage.active.is_(True)))
    events_n = await cnt(select(func.count()).select_from(CaptureEvent).where(CaptureEvent.tenant_id == tid, CaptureEvent.active.is_(True)))
    tel = await svc.tel_settings(session)
    from app.modules.acquisition import aida
    from app.modules.acquisition.models import ChatSession
    chat_n = await cnt(select(func.count()).select_from(ChatSession).where(ChatSession.tenant_id == tid, ChatSession.messages > 0, ChatSession.created_at >= since))
    chat_leads = await cnt(select(func.count()).select_from(ChatSession).where(ChatSession.tenant_id == tid, ChatSession.status == "lead", ChatSession.created_at >= since))
    total = forms_n + bookings_n + leads_n + warranty_n + club_n + chat_leads
    return {"month": jalali.month_name(jalali.tehran_today()), "total": total,
            "channels": {"forms": {"count": forms_n, "active": active_forms}, "bookings": {"count": bookings_n, "pages": pages_n},
                         "capture": {"count": leads_n, "hot": hot_n, "events": events_n}, "warranty": {"count": warranty_n},
                         "club": {"count": club_n}, "calls": {"count": calls_n, "new": new_callers, "enabled": bool(tel.get("enabled"))},
                         "chat": {"count": chat_n, "leads": chat_leads, "enabled": bool((await aida.settings(session)).get("enabled"))}},
            "my_booking": _page_out(my_page) if my_page else None}


# ---------------------------------------------------------------- booking pages

class PageIn(BaseModel):
    slug: str = Field(min_length=3, max_length=60)
    title: str = Field(min_length=2, max_length=150)
    intro: str | None = None
    duration_min: int = Field(30, ge=10, le=240)
    buffer_min: int = Field(0, ge=0, le=120)
    horizon_days: int = Field(14, ge=1, le=60)
    min_notice_hours: int = Field(2, ge=0, le=168)
    weekly: dict = Field(default_factory=lambda: dict(DEFAULT_WEEKLY))
    location: str | None = None
    activity_type_id: uuid.UUID | None = None
    confirmation_sms: str | None = None
    active: bool = True
    user_id: uuid.UUID | None = None


def _page_out(p: BookingPage, stats: dict | None = None) -> dict:
    return {"id": p.id, "user_id": p.user_id, "slug": p.slug, "title": p.title, "intro": p.intro, "duration_min": p.duration_min,
            "buffer_min": p.buffer_min, "horizon_days": p.horizon_days, "min_notice_hours": p.min_notice_hours, "weekly": p.weekly,
            "location": p.location, "activity_type_id": p.activity_type_id, "confirmation_sms": p.confirmation_sms, "active": p.active,
            "link": f"{_base()}/b/{p.slug}", **(stats or {})}


def _check_weekly(w: dict) -> dict:
    out = {}
    for k in map(str, range(7)):
        wins = []
        for x in (w or {}).get(k) or []:
            try:
                a, b = svc._hm(x[0]), svc._hm(x[1])
            except (ValueError, IndexError, TypeError):
                raise Conflict("ساعت‌های کاری را به شکل ۰۹:۰۰ بنویسید")
            if b <= a:
                raise Conflict("پایان هر بازه باید بعد از شروع آن باشد")
            wins.append([a.strftime("%H:%M"), b.strftime("%H:%M")])
        out[k] = wins
    return out


async def _own_page(session, user, pid) -> BookingPage:
    p = await session.get(BookingPage, pid)
    if p is None or p.tenant_id != _tid():
        raise nf()
    if p.user_id != user.id and not can(user, "acquisition.manage"):
        raise nf()
    return p


@router.get("/booking-pages")
async def list_pages(user=Depends(current_user), session: AsyncSession = Depends(db)):
    q = select(BookingPage).where(BookingPage.tenant_id == _tid())
    if not can(user, "acquisition.manage"):
        q = q.where(BookingPage.user_id == user.id)
    pages = (await session.execute(q.order_by(BookingPage.created_at))).scalars().all()
    since = _month_start()
    counts = dict((await session.execute(select(Booking.page_id, func.count()).where(Booking.tenant_id == _tid(), Booking.status == "booked",
                                                                                    Booking.created_at >= since).group_by(Booking.page_id))).all())
    upcoming = dict((await session.execute(select(Booking.page_id, func.count()).where(Booking.tenant_id == _tid(), Booking.status == "booked",
                                                                                      Booking.start_at >= utcnow()).group_by(Booking.page_id))).all())
    return [_page_out(p, {"month": counts.get(p.id, 0), "upcoming": upcoming.get(p.id, 0)}) for p in pages]


@router.post("/booking-pages", status_code=201)
async def create_page(body: PageIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    owner = body.user_id if body.user_id and can(user, "acquisition.manage") else user.id
    try:
        slug = svc.check_slug(body.slug)
        if (await session.execute(select(BookingPage.id).where(BookingPage.tenant_id == _tid(), BookingPage.slug == slug))).first():
            raise Conflict("این نشانی قبلاً استفاده شده است")
        p = BookingPage(**{**body.model_dump(exclude={"user_id"}), "slug": slug, "weekly": _check_weekly(body.weekly)}, user_id=owner)
        session.add(p)
        await session.flush()
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return _page_out(p)


@router.put("/booking-pages/{pid}")
async def update_page(pid: uuid.UUID, body: PageIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    p = await _own_page(session, user, pid)
    try:
        slug = svc.check_slug(body.slug)
        if slug != p.slug and (await session.execute(select(BookingPage.id).where(BookingPage.tenant_id == _tid(), BookingPage.slug == slug))).first():
            raise Conflict("این نشانی قبلاً استفاده شده است")
        for k, v in body.model_dump(exclude={"user_id", "slug", "weekly"}).items():
            setattr(p, k, v)
        p.slug, p.weekly = slug, _check_weekly(body.weekly)
        await session.flush()
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return _page_out(p)


@router.delete("/booking-pages/{pid}")
async def delete_page(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    p = await _own_page(session, user, pid)
    await session.delete(p)
    await session.commit()
    return {"ok": True}


@router.get("/bookings")
async def list_bookings(scope: str = "upcoming", user=Depends(current_user), session: AsyncSession = Depends(db)):
    q = select(Booking, BookingPage).join(BookingPage, BookingPage.id == Booking.page_id).where(Booking.tenant_id == _tid())
    if not can(user, "acquisition.manage"):
        q = q.where(BookingPage.user_id == user.id)
    if scope == "upcoming":
        q = q.where(Booking.start_at >= utcnow() - timedelta(hours=1), Booking.status == "booked").order_by(Booking.start_at)
    else:
        q = q.order_by(Booking.created_at.desc())
    rows = (await session.execute(q.limit(100))).all()
    return [{"id": b.id, "page": p.title, "page_id": p.id, "name": b.name, "mobile": b.mobile, "note": b.note, "start_at": b.start_at,
             "duration_min": b.duration_min, "status": b.status, "person_id": b.person_id, "activity_id": b.activity_id,
             "created_at": b.created_at} for b, p in rows]


@router.post("/bookings/{bid}/cancel")
async def cancel(bid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    b = await session.get(Booking, bid)
    if b is None or b.tenant_id != _tid():
        raise nf()
    await _own_page(session, user, b.page_id)
    await svc.cancel_booking(session, b, user)
    await session.commit()
    return {"ok": True}


# public booking page

async def _page_by_slug(session, slug) -> BookingPage:
    p = (await session.execute(select(BookingPage).where(BookingPage.tenant_id == _tid(), BookingPage.slug == slug.lower()))).scalar_one_or_none()
    if p is None or not p.active:
        raise nf("این لینک رزرو وجود ندارد یا غیرفعال است")
    return p


@public.get("/book/{slug}")
async def public_page(slug: str):
    async def fn(session):
        from app.modules.identity.models import Tenant, User
        p = await _page_by_slug(session, slug)
        u = await session.get(User, p.user_id)
        t = await session.get(Tenant, p.tenant_id)
        return {"title": p.title, "intro": p.intro, "host": u.full_name if u else "", "company": t.name if t else "",
                "duration_min": p.duration_min, "location": p.location, "days": await svc.free_slots(session, p)}
    return await public_call(fn, "رزرو آنلاین")


class BookIn(BaseModel):
    start: str
    name: str = Field(min_length=2, max_length=150)
    mobile: str = Field(min_length=10, max_length=20)
    note: str | None = Field(None, max_length=1000)
    website: str | None = None        # honeypot


@public.post("/book/{slug}")
async def public_book(slug: str, body: BookIn, request: Request):
    async def fn(session):
        p = await _page_by_slug(session, slug)
        if body.website:
            return {"ok": True}
        b = await svc.book(session, p, start_iso=body.start, name=body.name, mobile=body.mobile, note=body.note, ip=client_ip(request))
        loc = svc._local(b.start_at)
        return {"ok": True, "jalali": jalali.format_jalali_date(loc.date()), "weekday": svc.WEEKDAYS_FA[loc.weekday()],
                "time": jalali.fa_digits(loc.strftime("%H:%M")), "location": p.location}
    return await public_call(fn, "رزرو آنلاین")


# ---------------------------------------------------------------- lead capture events (لیدا)

class EventIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=3, max_length=60)
    place: str | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None
    tags: list[uuid.UUID] = []
    interests: list[str] = []
    public_enabled: bool = True
    welcome_sms: str | None = None
    club_join: bool = False
    active: bool = True


def _event_out(e: CaptureEvent, stats: dict | None = None) -> dict:
    return {"id": e.id, "name": e.name, "slug": e.slug, "place": e.place, "starts_on": e.starts_on, "ends_on": e.ends_on,
            "pipeline_id": e.pipeline_id, "stage_id": e.stage_id, "owner_id": e.owner_id, "group_id": e.group_id, "tags": e.tags,
            "interests": e.interests, "public_enabled": e.public_enabled, "welcome_sms": e.welcome_sms, "club_join": e.club_join,
            "active": e.active, "public_link": f"{_base()}/l/{e.slug}", **(stats or {"leads": 0, "hot": 0, "today": 0})}


async def _check_event(session, body: EventIn):
    from app.modules.pipelines.models import Pipeline, Stage
    if body.pipeline_id:
        pl = await session.get(Pipeline, body.pipeline_id)
        if pl is None or pl.kind != "case":
            raise Conflict("کاریز مقصد باید یک کاریز کارت باشد")
        if body.stage_id:
            st = await session.get(Stage, body.stage_id)
            if st is None or st.pipeline_id != pl.id:
                raise Conflict("مرحله با کاریز نمی‌خواند")
    if body.starts_on and body.ends_on and body.ends_on < body.starts_on:
        raise Conflict("تاریخ پایان قبل از شروع است")


@router.get("/events")
async def list_events(user=Depends(current_user), session: AsyncSession = Depends(db)):
    evs = (await session.execute(select(CaptureEvent).where(CaptureEvent.tenant_id == _tid()).order_by(CaptureEvent.created_at.desc()))).scalars().all()
    today0 = jalali.local_day_start_utc(jalali.tehran_today())
    stats = {}
    for eid, n, hot, td in (await session.execute(select(
            CaptureLead.event_id, func.count(), func.count().filter(CaptureLead.rating == "hot"),
            func.count().filter(CaptureLead.created_at >= today0)).where(CaptureLead.tenant_id == _tid()).group_by(CaptureLead.event_id))).all():
        stats[eid] = {"leads": n, "hot": hot, "today": td}
    return [_event_out(e, stats.get(e.id)) for e in evs]


@router.post("/events", status_code=201)
async def create_event(body: EventIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        await _check_event(session, body)
        slug = svc.check_slug(body.slug)
        if (await session.execute(select(CaptureEvent.id).where(CaptureEvent.tenant_id == _tid(), CaptureEvent.slug == slug))).first():
            raise Conflict("این نشانی قبلاً استفاده شده است")
        e = CaptureEvent(**{**body.model_dump(), "slug": slug, "interests": [i.strip() for i in body.interests if i.strip()][:20]})
        session.add(e)
        await session.flush()
    except Conflict as ex:
        raise bad(ex)
    await session.commit()
    return _event_out(e)


async def _event(session, eid) -> CaptureEvent:
    e = await session.get(CaptureEvent, eid)
    if e is None or e.tenant_id != _tid():
        raise nf()
    return e


@router.put("/events/{eid}")
async def update_event(eid: uuid.UUID, body: EventIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    e = await _event(session, eid)
    try:
        await _check_event(session, body)
        slug = svc.check_slug(body.slug)
        if slug != e.slug and (await session.execute(select(CaptureEvent.id).where(CaptureEvent.tenant_id == _tid(), CaptureEvent.slug == slug))).first():
            raise Conflict("این نشانی قبلاً استفاده شده است")
        for k, v in body.model_dump().items():
            setattr(e, k, v)
        e.slug, e.interests = slug, [i.strip() for i in body.interests if i.strip()][:20]
        await session.flush()
    except Conflict as ex:
        raise bad(ex)
    await session.commit()
    return _event_out(e)


@router.delete("/events/{eid}")
async def delete_event(eid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    await session.delete(await _event(session, eid))
    await session.commit()
    return {"ok": True}


class CaptureIn(BaseModel):
    first_name: str | None = Field(None, max_length=80)
    last_name: str | None = Field(None, max_length=80)
    name: str | None = Field(None, max_length=150)
    mobile: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=150)
    company: str | None = Field(None, max_length=150)
    city: str | None = Field(None, max_length=60)
    interests: list[str] = []
    rating: str | None = None
    note: str | None = Field(None, max_length=1000)
    client_id: str | None = Field(None, max_length=80)
    website: str | None = None        # honeypot (public)


@router.post("/events/{eid}/capture", status_code=201)
async def staff_capture(eid: uuid.UUID, body: CaptureIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    e = await _event(session, eid)
    try:
        lead = await svc.capture(session, e, body.model_dump(), user=user, client_id=body.client_id)
    except Conflict as ex:
        raise bad(ex)
    await session.commit()
    return {"id": lead.id, "person_id": lead.person_id, "item_id": lead.item_id}


@router.get("/events/{eid}/leads")
async def event_leads(eid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.identity.models import User
    from app.modules.people.models import Person
    await _event(session, eid)
    rows = (await session.execute(select(CaptureLead, Person.display_name, User.full_name)
                                  .outerjoin(Person, Person.id == CaptureLead.person_id).outerjoin(User, User.id == CaptureLead.captured_by)
                                  .where(CaptureLead.event_id == eid).order_by(CaptureLead.created_at.desc()).limit(300))).all()
    return [{"id": l.id, "person_id": l.person_id, "item_id": l.item_id, "name": pn, "by": un or "QR", "rating": l.rating,
             "interests": l.interests, "note": l.note, "created_at": l.created_at} for l, pn, un in rows]


@public.get("/lead/{slug}")
async def public_event(slug: str):
    async def fn(session):
        from app.modules.identity.models import Tenant
        e = (await session.execute(select(CaptureEvent).where(CaptureEvent.tenant_id == _tid(), CaptureEvent.slug == slug.lower()))).scalar_one_or_none()
        if e is None or not e.active or not e.public_enabled:
            raise nf("این صفحه ثبت‌نام فعال نیست")
        t = await session.get(Tenant, e.tenant_id)
        return {"name": e.name, "place": e.place, "interests": e.interests, "company": t.name if t else ""}
    return await public_call(fn, "ثبت‌نام رویداد")


@public.post("/lead/{slug}")
async def public_capture(slug: str, body: CaptureIn, request: Request):
    async def fn(session):
        e = (await session.execute(select(CaptureEvent).where(CaptureEvent.tenant_id == _tid(), CaptureEvent.slug == slug.lower()))).scalar_one_or_none()
        if e is None or not e.active or not e.public_enabled:
            raise nf("این صفحه ثبت‌نام فعال نیست")
        if body.website:
            return {"ok": True}
        ip = client_ip(request)
        data = body.model_dump()
        data["rating"] = "warm"
        await svc.capture(session, e, data, user=None, client_id=body.client_id or (f"ip:{ip}:{data.get('mobile')}" if ip else None))
        return {"ok": True}
    return await public_call(fn, "ثبت‌نام رویداد")


# ---------------------------------------------------------------- occasion reminders

class OccasionIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    jmonth: int = Field(ge=1, le=12)
    jday: int = Field(ge=1, le=31)
    lead_days: int = Field(21, ge=0, le=90)
    entity: str = "company"
    group_ids: list[uuid.UUID] = []
    activity_type_id: uuid.UUID | None = None
    title: str = "پیگیری هدیه {occasion} برای {name}"
    fallback_owner_id: uuid.UUID | None = None
    active: bool = True


async def _occ_out(session, r: OccasionReminder) -> dict:
    return {"id": r.id, "name": r.name, "jmonth": r.jmonth, "jday": r.jday, "lead_days": r.lead_days, "entity": r.entity,
            "group_ids": r.group_ids, "activity_type_id": r.activity_type_id, "title": r.title, "fallback_owner_id": r.fallback_owner_id,
            "active": r.active, **(await svc.preview_occasion(session, r))}


@router.get("/occasions")
async def list_occasions(user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(OccasionReminder).where(OccasionReminder.tenant_id == _tid()))).scalars().all()
    out = [await _occ_out(session, r) for r in rows]
    return sorted(out, key=lambda x: x["days_left"])


def _check_occ(body: OccasionIn):
    if body.entity not in ("company", "person"):
        raise Conflict("نوع مخاطب نامعتبر است")
    if body.jday > (31 if body.jmonth <= 6 else 30):
        raise Conflict("این روز در این ماه وجود ندارد")


@router.post("/occasions", status_code=201)
async def create_occasion(body: OccasionIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        _check_occ(body)
    except Conflict as e:
        raise bad(e)
    r = OccasionReminder(**body.model_dump())
    session.add(r)
    await session.flush()
    out = await _occ_out(session, r)
    await session.commit()
    return out


@router.put("/occasions/{oid}")
async def update_occasion(oid: uuid.UUID, body: OccasionIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    r = await session.get(OccasionReminder, oid)
    if r is None or r.tenant_id != _tid():
        raise nf()
    try:
        _check_occ(body)
    except Conflict as e:
        raise bad(e)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    await session.flush()
    out = await _occ_out(session, r)
    await session.commit()
    return out


@router.delete("/occasions/{oid}")
async def delete_occasion(oid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    r = await session.get(OccasionReminder, oid)
    if r is None or r.tenant_id != _tid():
        raise nf()
    await session.delete(r)
    await session.commit()
    return {"ok": True}


@router.post("/occasions/{oid}/run")
async def run_occasion(oid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    """Makes the activities now (for an occasion that is already inside its window)."""
    r = await session.get(OccasionReminder, oid)
    if r is None or r.tenant_id != _tid():
        raise nf()
    try:
        n = await svc.run_occasions(session, only=r.id)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"created": n}


@router.post("/occasions/defaults")
async def add_default_occasions(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    have = set((await session.execute(select(OccasionReminder.name).where(OccasionReminder.tenant_id == _tid()))).scalars().all())
    n = 0
    for name, m, d, lead in svc.DEFAULT_OCCASIONS:
        if name not in have:
            session.add(OccasionReminder(name=name, jmonth=m, jday=d, lead_days=lead, active=False))
            n += 1
    await session.commit()
    return {"added": n}


# ---------------------------------------------------------------- caller ID

class TelIn(BaseModel):
    enabled: bool = False
    extensions: dict[str, str] = {}
    popup_unmapped: bool = True
    preset: str = "issabel"
    dial_url: str = ""
    dial_method: str = "GET"


@router.get("/telephony")
async def get_tel(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await svc.ensure_token(session)
    await session.commit()
    url = f"{_base()}/api/v1/acquisition-public/call/{s['token']}"
    return {**s, "webhook_url": url, "example_get": f"{url}?caller=09121234567&ext=101",
            "presets": {k: {"label": v["label"], "caller": v["caller"][0], "ext": v["ext"][0]} for k, v in svc.PRESETS.items()}}


@router.put("/telephony")
async def put_tel(body: TelIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    ext = {}
    for k, v in body.extensions.items():
        k = "".join(ch for ch in str(k) if ch.isdigit())
        if k and v:
            ext[k] = str(uuid.UUID(str(v)))
    if body.preset not in svc.PRESETS:
        raise bad(Conflict("سامانه‌ی تلفن نامعتبر است"))
    if body.dial_url and not body.dial_url.startswith(("http://", "https://")):
        raise bad(Conflict("نشانی تماس با یک کلیک باید با http شروع شود"))
    s = await modset.put(session, "telephony", {"enabled": body.enabled, "extensions": ext, "popup_unmapped": body.popup_unmapped,
                                                "preset": body.preset, "dial_url": body.dial_url.strip(), "dial_method": "POST" if body.dial_method == "POST" else "GET"})
    await session.commit()
    return s


@router.post("/telephony/rotate")
async def rotate_tel(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await modset.put(session, "telephony", {"token": secrets.token_urlsafe(18)})
    await session.commit()
    return s


class SimIn(BaseModel):
    caller: str
    extension: str | None = None


@router.post("/telephony/simulate")
async def simulate(body: SimIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """«آزمایش» button: a fake incoming call so the popup can be checked without the phone system."""
    s = await svc.tel_settings(session)
    if not s.get("enabled"):
        raise bad(Conflict("نمایش تماس ورودی خاموش است؛ اول آن را روشن کنید"))
    ev = await svc.incoming_call(session, caller=body.caller, extension=body.extension)
    if ev.user_id is None and not s.get("popup_unmapped", True):
        ev.user_id = user.id
    await session.commit()
    return await svc.describe_call(session, ev)


@router.get("/calls/live")
async def calls_live(user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await svc.live_calls(session, user)


@router.get("/calls")
async def calls(user=Depends(current_user), session: AsyncSession = Depends(db)):
    q = select(CallEvent).where(CallEvent.tenant_id == _tid())
    if not can(user, "acquisition.manage"):
        q = q.where((CallEvent.user_id == user.id) | CallEvent.user_id.is_(None))
    rows = (await session.execute(q.order_by(CallEvent.created_at.desc()).limit(50))).scalars().all()
    return [await svc.describe_call(session, e) for e in rows]


class LogIn(BaseModel):
    result: str | None = Field(None, max_length=2000)
    name: str | None = Field(None, max_length=150)


@router.post("/calls/{cid}/log")
async def log(cid: uuid.UUID, body: LogIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    ev = await session.get(CallEvent, cid)
    if ev is None or ev.tenant_id != _tid():
        raise nf()
    try:
        a = await svc.log_call(session, ev, user, body.result, body.name)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"activity_id": a.id, "person_id": ev.person_id}


async def _call_in(token: str, data: dict):
    async def fn(session):
        s = await svc.tel_settings(session)
        if not s.get("enabled") or not s.get("token") or not secrets.compare_digest(token, s["token"]):
            raise nf()
        p = svc.PRESETS.get(s.get("preset") or "generic", svc.PRESETS["generic"])
        caller, ext = svc.pick(data, p["caller"]), svc.pick(data, p["ext"])
        call_id = svc.pick(data, ["call_id", "callid", "uniqueid", "UniqueID", "id"])
        status = {"answer": "answered", "answered": "answered", "hangup": "missed", "noanswer": "missed", "missed": "missed",
                  "ringing": "ringing", "ring": "ringing"}.get((svc.pick(data, ["status", "event", "state"]) or "").lower())
        if not caller:
            raise Conflict("شماره تماس‌گیرنده لازم است")
        ev = await svc.incoming_call(session, caller=caller, extension=ext, call_id=call_id, status=status)
        return {"ok": True, "known": ev.person_id is not None or ev.company_id is not None}
    return await public_call(fn, "سامانه تلفن")


@public.get("/call/{token}")
async def call_get(token: str, request: Request):
    """For PBXs that can only call a URL (Issabel/Asterisk dialplan with curl). Field names follow the chosen preset."""
    return await _call_in(token, dict(request.query_params))


@public.post("/call/{token}")
async def call_post(token: str, request: Request):
    """JSON or form body (Gap, Telephonchi and other VoIP webhooks)."""
    try:
        data = await request.json()
    except ValueError:
        data = dict(await request.form())
    if not isinstance(data, dict):
        data = {}
    data = {**dict(request.query_params), **{k: v for k, v in data.items() if not isinstance(v, (dict, list))}}
    return await _call_in(token, data)


class DialIn(BaseModel):
    number: str = Field(min_length=5, max_length=30)


@router.post("/calls/dial")
async def dial(body: DialIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    try:
        ev = await svc.dial(session, user, body.number)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"ok": True, "id": ev.id}


@router.get("/calls/can-dial")
async def can_dial(user=Depends(current_user), session: AsyncSession = Depends(db)):
    s = await svc.tel_settings(session)
    ext = next((k for k, v in (s.get("extensions") or {}).items() if str(v) == str(user.id)), None)
    return {"enabled": bool(s.get("enabled") and s.get("dial_url") and ext), "extension": ext}


# ---------------------------------------------------------------- website sales assistant (آیدا)

class AidaIn(BaseModel):
    enabled: bool = False
    name: str = Field("آیدا", min_length=1, max_length=40)
    color: str = Field("#f59e0b", max_length=20)
    greeting: str = Field(min_length=2, max_length=400)
    about: str = Field("", max_length=6000)
    faq: list[dict] = []
    ask_contact_after: int = Field(2, ge=1, le=10)
    contact_prompt: str = Field(min_length=2, max_length=400)
    fallback: str = Field(min_length=2, max_length=400)
    thanks: str = Field(min_length=2, max_length=400)
    pipeline_id: str = ""
    owner_id: str = ""
    notify_user_ids: list[str] = []


@router.get("/aida")
async def aida_get(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import aida
    from app.modules.ai import service as ai
    cfg = await aida.settings(session)
    base = _base()
    return {**cfg, "ai_enabled": bool((await ai.get_config(session)).get("enabled")),
            "embed_code": f'<script src="{base}/api/v1/acquisition-public/chat/widget.js" async></script>', "chat_link": f"{base}/chat"}


@router.put("/aida")
async def aida_put(body: AidaIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import aida
    from app.modules.pipelines.models import Pipeline
    d = body.model_dump()
    d["faq"] = [{"q": str(f.get("q", "")).strip()[:300], "a": str(f.get("a", "")).strip()[:1000]} for f in body.faq if f.get("q") and f.get("a")][:60]
    if d["pipeline_id"]:
        pl = await session.get(Pipeline, uuid.UUID(d["pipeline_id"]))
        if pl is None or pl.kind != "case":
            raise bad(Conflict("کاریز مقصد باید کاریز کارت باشد"))
    out = await modset.put(session, "aida", d)
    await session.commit()
    return out


@router.get("/chats")
async def chats(status: str | None = None, user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.acquisition.models import ChatSession
    q = select(ChatSession).where(ChatSession.tenant_id == _tid(), ChatSession.messages > 0)
    if status in ("open", "lead"):
        q = q.where(ChatSession.status == status)
    rows = (await session.execute(q.order_by(ChatSession.last_at.desc()).limit(100))).scalars().all()
    since = _month_start()
    month = (await session.execute(select(func.count()).select_from(ChatSession).where(ChatSession.tenant_id == _tid(), ChatSession.messages > 0,
                                                                                         ChatSession.created_at >= since))).scalar_one()
    leads = (await session.execute(select(func.count()).select_from(ChatSession).where(ChatSession.tenant_id == _tid(), ChatSession.status == "lead",
                                                                                         ChatSession.created_at >= since))).scalar_one()
    return {"items": [{"id": c.id, "name": c.name, "mobile": c.mobile, "status": c.status, "messages": c.messages, "page_url": c.page_url,
                       "person_id": c.person_id, "item_id": c.item_id, "created_at": c.created_at, "last_at": c.last_at} for c in rows],
            "month": month, "leads": leads}


@router.get("/chats/{cid}")
async def chat_detail(cid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.acquisition.models import ChatMessage, ChatSession
    c = await session.get(ChatSession, cid)
    if c is None or c.tenant_id != _tid():
        raise nf()
    msgs = (await session.execute(select(ChatMessage).where(ChatMessage.session_id == c.id).order_by(ChatMessage.at))).scalars().all()
    return {"id": c.id, "name": c.name, "mobile": c.mobile, "status": c.status, "page_url": c.page_url, "person_id": c.person_id, "item_id": c.item_id,
            "messages": [{"role": m.role, "text": m.text, "at": m.at} for m in msgs]}


@public.get("/chat/config")
async def chat_config():
    async def fn(session):
        from app.modules.acquisition import aida
        from app.modules.identity.models import Tenant
        cfg = await aida.settings(session)
        t = await session.get(Tenant, _tid())
        return {"enabled": bool(cfg.get("enabled")), "name": cfg["name"], "color": cfg["color"], "greeting": cfg["greeting"], "company": t.name if t else ""}
    return await public_call(fn, "گفتگوی سایت")


class ChatStartIn(BaseModel):
    page_url: str | None = Field(None, max_length=500)


@public.post("/chat/start")
async def chat_start(body: ChatStartIn, request: Request):
    async def fn(session):
        from app.modules.acquisition import aida
        s = await aida.start(session, body.page_url, client_ip(request))
        return {"token": s.token, "greeting": (await aida.settings(session))["greeting"]}
    return await public_call(fn, "گفتگوی سایت")


class ChatMsgIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


async def _chat(session, token: str):
    from app.modules.acquisition.models import ChatSession
    s = (await session.execute(select(ChatSession).where(ChatSession.token == token))).scalar_one_or_none()
    if s is None or s.tenant_id != _tid():
        raise nf("گفتگو پیدا نشد")
    return s


@public.post("/chat/{token}/message")
async def chat_message(token: str, body: ChatMsgIn):
    async def fn(session):
        from app.modules.acquisition import aida
        return await aida.message(session, await _chat(session, token), body.text)
    return await public_call(fn, "گفتگوی سایت")


class ChatContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    mobile: str = Field(min_length=10, max_length=20)


@public.post("/chat/{token}/contact")
async def chat_contact(token: str, body: ChatContactIn):
    async def fn(session):
        from app.modules.acquisition import aida
        from app.modules.acquisition.models import ChatMessage
        s = await _chat(session, token)
        svc.valid_mobile(body.mobile)
        await aida.capture_contact(session, s, body.name, body.mobile)
        thanks = (await aida.settings(session))["thanks"]
        session.add(ChatMessage(session_id=s.id, role="bot", text=thanks))
        return {"ok": True, "reply": thanks}
    return await public_call(fn, "گفتگوی سایت")


@public.get("/chat/widget.js")
async def chat_widget():
    """A floating chat button for any website: <script src=".../chat/widget.js" async></script>."""
    from fastapi.responses import Response
    base = _base()
    js = ("(function(){if(window.__farazChat)return;window.__farazChat=1;var B='" + base + "';"
          "fetch(B+'/api/v1/acquisition-public/chat/config').then(function(r){return r.json()}).then(function(c){if(!c.enabled)return;"
          "var b=document.createElement('button');b.setAttribute('aria-label','گفتگو با '+c.name);b.innerHTML='💬';"
          "b.style.cssText='position:fixed;bottom:20px;left:20px;z-index:2147483000;width:58px;height:58px;border-radius:50%;border:0;font-size:26px;cursor:pointer;box-shadow:0 8px 24px rgba(0,0,0,.25);background:'+c.color;"
          "var f=null;b.onclick=function(){if(f){f.style.display=f.style.display==='none'?'block':'none';return;}f=document.createElement('iframe');"
          "f.src=B+'/chat?embed=1&from='+encodeURIComponent(location.href);f.title='گفتگو';"
          "f.style.cssText='position:fixed;bottom:88px;left:20px;z-index:2147483000;width:360px;max-width:calc(100vw - 40px);height:520px;max-height:calc(100vh - 120px);border:0;border-radius:18px;box-shadow:0 12px 40px rgba(0,0,0,.3);background:#fff';"
          "document.body.appendChild(f);};document.body.appendChild(b);});})();")
    return Response(js, media_type="application/javascript", headers={"Cache-Control": "public, max-age=300"})


# ---------------------------------------------------------------- accounting (حسابفا / سپیدار)

class AccIn(BaseModel):
    provider: str = "none"
    auto_push: bool = False
    api_url: str | None = None
    api_key: str | None = None
    login_token: str | None = None


@router.get("/accounting")
async def acc_get(user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import accounting as acc
    from app.modules.acquisition.models import AccountingPush
    pushes = (await session.execute(select(AccountingPush).where(AccountingPush.tenant_id == _tid()).order_by(AccountingPush.at.desc()).limit(30))).scalars().all()
    ok = (await session.execute(select(func.count()).select_from(AccountingPush).where(AccountingPush.tenant_id == _tid(), AccountingPush.ok.is_(True)))).scalar_one()
    failed = (await session.execute(select(func.count()).select_from(AccountingPush).where(AccountingPush.tenant_id == _tid(), AccountingPush.ok.is_(False)))).scalar_one()
    from app.modules.billing.models import Invoice
    numbers = dict((await session.execute(select(Invoice.id, Invoice.number).where(Invoice.id.in_([p.entity_id for p in pushes])))).all()) if pushes else {}
    return {**acc.public(await acc.get_cfg(session)), "sent": ok, "failed": failed,
            "log": [{"id": p.id, "invoice_id": p.entity_id, "number": numbers.get(p.entity_id), "ok": p.ok, "error": p.error, "ref": p.remote_ref, "at": p.at} for p in pushes]}


@router.put("/accounting")
async def acc_put(body: AccIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import accounting as acc
    try:
        out = await acc.save(session, body.model_dump())
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return out


@router.post("/accounting/test")
async def acc_test(user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import accounting as acc
    try:
        out = await acc.test(session)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return out


@router.post("/accounting/push/{invoice_id}")
async def acc_push(invoice_id: uuid.UUID, user=Depends(require("invoices.manage")), session: AsyncSession = Depends(db)):
    from app.modules.acquisition import accounting as acc
    try:
        rec = await acc.push_invoice(session, invoice_id, force=True)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    if not rec.ok:
        raise bad(Conflict(rec.error or "ارسال نشد"))
    return {"ok": True, "ref": rec.remote_ref}


@router.get("/accounting/sepidar.xlsx")
async def acc_sepidar(start: date | None = None, end: date | None = None, user=Depends(require("invoices.manage")), session: AsyncSession = Depends(db)):
    from fastapi.responses import Response
    from app.modules.acquisition import accounting as acc
    data = await acc.sepidar_workbook(session, start, end)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="sepidar-invoices.xlsx"'})


# ---------------------------------------------------------------- marketplace (بازارچه)

@router.get("/marketplace")
async def marketplace(user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Every integration with its live state, like Didar's «بازارچه»: on/off, a one-line status and where to set it up."""
    from app.modules.acquisition import accounting as acc, aida
    from app.modules.forms.models import WebForm
    from app.modules.integrations.models import ApiToken, WebhookSubscription
    from app.modules.sms.models import SmsLine
    from app.modules.sync.models import SyncSource
    tid = _tid()

    async def cnt(model, *where):
        return (await session.execute(select(func.count()).select_from(model).where(model.tenant_id == tid, *where))).scalar_one()
    tel = await svc.tel_settings(session)
    a = await aida.settings(session)
    ac = await acc.get_cfg(session)
    tokens = await cnt(ApiToken)
    hooks = await cnt(WebhookSubscription)
    sources = (await session.execute(select(SyncSource).where(SyncSource.tenant_id == tid))).scalars().all()
    woo = [s for s in sources if s.active and s.key.startswith(("woo", "farazhonar"))]
    live = [s for s in sources if s.active]
    lines = (await session.execute(select(SmsLine).where(SmsLine.tenant_id == tid))).scalars().all()
    forms = await cnt(WebForm, WebForm.active.is_(True))
    pages = await cnt(BookingPage, BookingPage.active.is_(True))
    events = await cnt(CaptureEvent, CaptureEvent.active.is_(True))
    from app.modules.sms.drivers import DRIVER_LABELS as SMS_LABELS
    return [
        {"key": "aida", "group": "هوش مصنوعی", "title": f"فروشنده‌ی هوشمند {a['name']}", "desc": "گفتگوی ۲۴ساعته با بازدیدکننده‌های سایت، پاسخ از پرسش‌های پرتکرار و ثبت سرنخ.",
         "on": bool(a.get("enabled")), "status": "روی سایت فعال است" if a.get("enabled") else "خاموش", "href": "/acquisition?tab=aida"},
        {"key": "lida", "group": "جذب مشتری", "title": "لیدا: سرنخ در نمایشگاه", "desc": "ثبت سریع بازدیدکننده‌ها با موبایل، حتی بی‌اینترنت، و QR برای ثبت‌نام خودشان.",
         "on": events > 0, "status": f"{events} رویداد فعال" if events else "رویدادی تعریف نشده", "href": "/acquisition?tab=events"},
        {"key": "booking", "group": "جذب مشتری", "title": "رزرواسیون جلسه", "desc": "لینک رزرو برای هر همکار؛ مشتری زمان آزاد را خودش انتخاب می‌کند.",
         "on": pages > 0, "status": f"{pages} لینک فعال" if pages else "لینکی ساخته نشده", "href": "/acquisition?tab=booking"},
        {"key": "forms", "group": "جذب مشتری", "title": "فرم‌ساز", "desc": "فرم اختصاصی برای سایت و شبکه‌های اجتماعی که سرنخ می‌سازد.",
         "on": forms > 0, "status": f"{forms} فرم فعال" if forms else "فرمی نیست", "href": "/forms"},
        {"key": "gravity", "group": "وردپرس", "title": "گرویتی فرم", "desc": "فرم‌های گرویتی وردپرس با وبهوک فرم به سرنخ تبدیل می‌شوند.",
         "on": forms > 0, "status": "از دکمه «وبهوک» هر فرم" , "href": "/forms"},
        {"key": "woocommerce", "group": "وردپرس", "title": "ووکامرس", "desc": "سفارش‌ها، مشتریان و موجودی فروشگاه ووکامرس خودکار همگام می‌شوند.",
         "on": bool(woo), "status": f"{len(live)} فروشگاه/بازار وصل" if live else "وصل نیست", "href": "/settings/sync"},
        {"key": "hesabfa", "group": "حسابداری", "title": "حسابفا", "desc": "فاکتورهای صادرشده و مشتریان خودکار به حسابفا ارسال می‌شوند.",
         "on": ac["provider"] == "hesabfa", "status": ("ارسال خودکار روشن" if ac.get("auto_push") else "ارسال دستی") if ac["provider"] == "hesabfa" else "وصل نیست", "href": "/settings/accounting"},
        {"key": "sepidar", "group": "حسابداری", "title": "سپیدار", "desc": "خروجی اکسل فاکتورهای فروش با ستون‌های ورود اطلاعات سپیدار.",
         "on": ac["provider"] == "sepidar", "status": "خروجی آماده" if ac["provider"] == "sepidar" else "انتخاب نشده", "href": "/settings/accounting"},
        {"key": "callerid", "group": "ویپ و تلفن", "title": "پاپ‌آپ کالر آی‌دی", "desc": "با زنگ خوردن تلفن، پرونده‌ی تماس‌گیرنده روی صفحه باز می‌شود.",
         "on": bool(tel.get("enabled")), "status": svc.PRESETS.get(tel.get("preset") or "issabel", {}).get("label", "") if tel.get("enabled") else "خاموش", "href": "/acquisition?tab=calls"},
        {"key": "gap", "group": "ویپ و تلفن", "title": "گپ و تلفنچی", "desc": "اتصال سانترال ابری گپ یا تلفنچی؛ کالر آی‌دی و تماس با یک کلیک.",
         "on": bool(tel.get("enabled")) and tel.get("preset") in ("gap", "telephonchi"), "status": "تماس با یک کلیک روشن" if tel.get("dial_url") else "تنظیم نشده", "href": "/acquisition?tab=calls"},
        {"key": "sms", "group": "پیامک", "title": "سرویس‌دهنده‌های پیامک", "desc": "سیم‌کارت شرکت، کاوه‌نگار، SMS.ir، ملی‌پیامک، IPPanel، قاصدک و مدیر پیامک.",
         "on": any(l.active for l in lines), "status": "، ".join(sorted({SMS_LABELS.get(l.driver, l.driver) for l in lines if l.active})) or "خطی تعریف نشده", "href": "/settings/sms"},
        {"key": "api", "group": "اینتگریشن", "title": "API دیدار-سازگار", "desc": "هر نرم‌افزار دیگری با توکن API اطلاعات می‌فرستد و می‌خواند.",
         "on": tokens > 0, "status": f"{tokens} توکن" if tokens else "توکنی ساخته نشده", "href": "/settings/api"},
        {"key": "webhook", "group": "اینتگریشن", "title": "وبهوک و n8n", "desc": "رویدادهای CRM به n8n یا هر سامانه‌ی دیگری فرستاده می‌شود.",
         "on": hooks > 0, "status": f"{hooks} اشتراک" if hooks else "اشتراکی نیست", "href": "/settings/api"},
        {"key": "porsline", "group": "اینتگریشن", "title": "پرس‌لاین", "desc": "پاسخ فرم‌های پرس‌لاین با وبهوک فرم به سرنخ و شخص تبدیل می‌شود.",
         "on": forms > 0, "status": "از وبهوک فرم‌ها", "href": "/forms"},
        {"key": "sandbox", "group": "توسعه‌دهندگان", "title": "سندباکس", "desc": "توکن آزمایشی برای برنامه‌نویس‌ها، بدون اثر روی داده‌ی واقعی.",
         "on": tokens > 0, "status": "در صفحه‌ی API", "href": "/settings/api"},
        {"key": "tickets", "group": "امکانات ویژه", "title": "تیکتینگ و پرتال مشتری", "desc": "مشتری درخواستش را ثبت و پیگیری می‌کند؛ رایگان و نامحدود.",
         "on": True, "status": "فعال", "href": "/tickets"},
    ]
