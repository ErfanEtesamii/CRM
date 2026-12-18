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
    total = forms_n + bookings_n + leads_n + warranty_n + club_n
    return {"month": jalali.month_name(jalali.tehran_today()), "total": total,
            "channels": {"forms": {"count": forms_n, "active": active_forms}, "bookings": {"count": bookings_n, "pages": pages_n},
                         "capture": {"count": leads_n, "hot": hot_n, "events": events_n}, "warranty": {"count": warranty_n},
                         "club": {"count": club_n}, "calls": {"count": calls_n, "new": new_callers, "enabled": bool(tel.get("enabled"))}},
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


@router.get("/telephony")
async def get_tel(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await svc.ensure_token(session)
    await session.commit()
    url = f"{_base()}/api/v1/acquisition-public/call/{s['token']}"
    return {**s, "webhook_url": url, "example_get": f"{url}?caller=09121234567&ext=101"}


@router.put("/telephony")
async def put_tel(body: TelIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    ext = {}
    for k, v in body.extensions.items():
        k = "".join(ch for ch in str(k) if ch.isdigit())
        if k and v:
            ext[k] = str(uuid.UUID(str(v)))
    s = await modset.put(session, "telephony", {"enabled": body.enabled, "extensions": ext, "popup_unmapped": body.popup_unmapped})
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


async def _call_in(token: str, caller: str | None, ext: str | None, call_id: str | None, status: str | None):
    async def fn(session):
        s = await svc.tel_settings(session)
        if not s.get("enabled") or not s.get("token") or not secrets.compare_digest(token, s["token"]):
            raise nf()
        if not caller:
            raise Conflict("شماره تماس‌گیرنده لازم است")
        ev = await svc.incoming_call(session, caller=caller, extension=ext, call_id=call_id, status=status)
        return {"ok": True, "known": ev.person_id is not None or ev.company_id is not None}
    return await public_call(fn, "سامانه تلفن")


@public.get("/call/{token}")
async def call_get(token: str, caller: str | None = None, ext: str | None = None, call_id: str | None = None, status: str | None = None):
    """For PBXs that can only call a URL (Issabel/Asterisk dialplan with curl)."""
    return await _call_in(token, caller, ext, call_id, status)


class CallIn(BaseModel):
    caller: str
    extension: str | None = None
    call_id: str | None = None
    status: str | None = None


@public.post("/call/{token}")
async def call_post(token: str, body: CallIn):
    return await _call_in(token, body.caller, body.extension, body.call_id, body.status)
