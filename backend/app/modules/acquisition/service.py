"""Customer acquisition logic: booking slots, lead capture, B2B occasion reminders, caller ID."""
import re
import secrets
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.events import emit
from app.modules.acquisition.models import (Booking, BookingPage, CallEvent, CaptureEvent, CaptureLead, OccasionFire,
                                            OccasionReminder)
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.shared import jalali
from app.shared.search import normalize_phone

TZ = ZoneInfo("Asia/Tehran")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$")
WEEKDAYS_FA = {5: "شنبه", 6: "یکشنبه", 0: "دوشنبه", 1: "سه‌شنبه", 2: "چهارشنبه", 3: "پنجشنبه", 4: "جمعه"}
RATINGS = {"hot": "داغ", "warm": "گرم", "cold": "سرد"}
TELEPHONY_DEFAULTS = {"enabled": False, "token": "", "extensions": {}, "popup_unmapped": True, "preset": "issabel",
                      "dial_url": "", "dial_method": "GET"}
# how each phone system names the fields of its call notification (Didar «ویپ: گپ، تلفنچی، کالر آی‌دی»)
PRESETS = {
    "issabel": {"label": "ایزابل / استریسک", "caller": ["caller", "callerid", "CallerIDNum", "src"], "ext": ["ext", "exten", "extension", "dst"]},
    "gap": {"label": "گپ (Gap)", "caller": ["caller", "from", "source_number", "src"], "ext": ["ext", "to", "destination", "agent"]},
    "telephonchi": {"label": "تلفنچی", "caller": ["caller", "number", "from", "phone"], "ext": ["ext", "extension", "agent", "to"]},
    "generic": {"label": "سامانه‌ی دیگر", "caller": ["caller", "from", "number", "phone", "src"], "ext": ["ext", "extension", "to", "dst"]},
}


def pick(data: dict, keys: list[str]) -> str | None:
    for k in keys:
        for kk in (k, k.lower()):
            v = data.get(kk)
            if v not in (None, ""):
                return str(v)
    return None
modset.DEFAULTS.setdefault("telephony", TELEPHONY_DEFAULTS)


def tid():
    return current_tenant_id()


def check_slug(slug: str) -> str:
    s = (slug or "").strip().lower()
    if not SLUG_RE.match(s):
        raise Conflict("نشانی فقط حروف انگلیسی کوچک، عدد و خط تیره (۳ تا ۶۰ نویسه)")
    return s


def valid_mobile(raw: str | None) -> str:
    m = normalize_phone(raw)
    if not re.fullmatch(r"09\d{9}", m or ""):
        raise Conflict("شماره موبایل معتبر نیست")
    return m


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def _local(dt: datetime) -> datetime:
    return dt.astimezone(TZ)


# ---------------------------------------------------------------- booking (رزرواسیون)

async def _holidays(session, start: date, end: date) -> set[date]:
    from app.shared.models import Holiday
    rows = await session.execute(select(Holiday.day).where(Holiday.tenant_id == tid(), Holiday.day >= start, Holiday.day <= end))
    return set(rows.scalars().all())


async def _busy(session, user_id, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """The owner's timed activities and every booking on any of their pages, as UTC intervals."""
    from app.modules.activities.models import Activity
    out = []
    acts = await session.execute(select(Activity.due_at, Activity.duration_min).where(
        Activity.tenant_id == tid(), Activity.owner_id == user_id, Activity.deleted_at.is_(None), Activity.due_time.is_not(None),
        Activity.due_at >= start - timedelta(hours=8), Activity.due_at < end))
    for at, dur in acts.all():
        out.append((at, at + timedelta(minutes=max(dur or 0, 15))))
    bks = await session.execute(select(Booking.start_at, Booking.duration_min).join(BookingPage, BookingPage.id == Booking.page_id).where(
        BookingPage.user_id == user_id, Booking.status == "booked", Booking.start_at >= start - timedelta(hours=8), Booking.start_at < end))
    for at, dur in bks.all():
        out.append((at, at + timedelta(minutes=dur)))
    return out


async def free_slots(session, page: BookingPage, now: datetime | None = None) -> list[dict]:
    """[{date, jalali, weekday, slots: [{start (UTC iso), label HH:MM}]}] for the next horizon_days."""
    now = now or utcnow()
    today = _local(now).date()
    last = today + timedelta(days=max(1, min(page.horizon_days or 14, 60)))
    holidays = await _holidays(session, today, last)
    earliest = now + timedelta(hours=max(0, page.min_notice_hours or 0))
    busy = await _busy(session, page.user_id, now, datetime.combine(last + timedelta(days=1), time(), TZ))
    step = timedelta(minutes=max(10, page.duration_min) + max(0, page.buffer_min or 0))
    dur = timedelta(minutes=max(10, page.duration_min))
    days = []
    d = today
    while d <= last:
        windows = (page.weekly or {}).get(str(d.weekday())) or []
        slots = []
        if d not in holidays:
            for w in windows:
                try:
                    cur, stop = datetime.combine(d, _hm(w[0]), TZ), datetime.combine(d, _hm(w[1]), TZ)
                except (ValueError, IndexError):
                    continue
                while cur + dur <= stop:
                    s, e = cur, cur + dur
                    if s >= earliest and not any(s < b1 and e > b0 for b0, b1 in busy):
                        slots.append({"start": s.astimezone(TZ).isoformat(), "label": s.strftime("%H:%M")})
                    cur += step
        if slots:
            days.append({"date": d.isoformat(), "jalali": jalali.format_jalali_date(d), "weekday": WEEKDAYS_FA[d.weekday()], "slots": slots})
        d += timedelta(days=1)
    return days


async def _type_by_hint(session, type_id, *hints: str):
    from app.modules.activities.models import ActivityType
    if type_id:
        t = await session.get(ActivityType, type_id)
        if t is not None and t.active:
            return t
    types = (await session.execute(select(ActivityType).where(ActivityType.tenant_id == tid(), ActivityType.active.is_(True))
                                   .order_by(ActivityType.order))).scalars().all()
    for h in hints:
        for t in types:
            if h in (t.icon or "") or h in (t.name or ""):
                return t
    if not types:
        raise Conflict("هیچ نوع فعالیت فعالی تعریف نشده است")
    return types[0]


async def upsert_person(session, *, name: str | None, mobile: str | None, email: str | None = None, city: str | None = None,
                        owner_id=None, source: str = "acquisition", group_id=None):
    from app.modules.people import service as people_svc
    parts = (name or "").strip().split(maxsplit=1)
    first, last = (parts[0] if parts else None), (parts[1] if len(parts) > 1 else None)
    phones = [people_svc.PhoneIn(mobile, "mobile", True, False)] if mobile else []
    addrs = [people_svc.AddressIn(city=city, is_default=True)] if city else []
    p, created, _ = await people_svc.create_person(session, first_name=first, last_name=last, phones=phones,
                                                   emails=[email] if email else [], addresses=addrs, owner_id=owner_id, source=source)
    if not created and (first or last) and not (p.first_name or p.last_name):
        await people_svc.update_person(session, p, {"first_name": first, "last_name": last})
    if group_id:
        from app.modules.people.models import ContactGroupMember
        ex = await session.get(ContactGroupMember, {"group_id": group_id, "member_id": p.id})
        if ex is None:
            session.add(ContactGroupMember(group_id=group_id, member_id=p.id))
            await session.flush()
    return p, created


async def book(session, page: BookingPage, *, start_iso: str, name: str, mobile: str, note: str | None = None,
               ip: str | None = None, now: datetime | None = None) -> Booking:
    from app.modules.activities import service as act_svc
    from app.modules.identity.models import User
    now = now or utcnow()
    if not page.active:
        raise Conflict("این لینک رزرو غیرفعال است")
    name = (name or "").strip()
    if len(name) < 2:
        raise Conflict("نام را بنویسید")
    mobile = valid_mobile(mobile)
    if ip:
        n = (await session.execute(select(func.count()).select_from(Booking).where(
            Booking.ip == ip, Booking.created_at >= now - timedelta(hours=1)))).scalar_one()
        if n >= 5:
            raise Conflict("تعداد رزروها از این دستگاه زیاد بود؛ کمی بعد دوباره تلاش کنید")
    try:
        start = datetime.fromisoformat(start_iso)
    except ValueError:
        raise Conflict("زمان انتخاب‌شده معتبر نیست")
    if start.tzinfo is None:
        start = start.replace(tzinfo=TZ)
    free = {s["start"] for d in await free_slots(session, page, now) for s in d["slots"]}
    if start.astimezone(TZ).isoformat() not in free:
        raise Conflict("این زمان دیگر آزاد نیست؛ زمان دیگری انتخاب کنید")
    owner = await session.get(User, page.user_id)
    person, _ = await upsert_person(session, name=name, mobile=mobile, owner_id=page.user_id, source="booking")
    t = await _type_by_hint(session, page.activity_type_id, "meeting", "جلسه")
    loc = _local(start)
    desc = "\n".join(x for x in [f"رزرو آنلاین از «{page.title}»", f"موبایل: {mobile}", page.location and f"محل: {page.location}",
                                    note and f"توضیح مشتری: {note.strip()}"] if x)
    a = await act_svc.create_activity(session, type_id=t.id, due_date=loc.date(), due_time=loc.time().replace(second=0, microsecond=0),
                                      duration_min=page.duration_min, owner_id=page.user_id, title=f"جلسه با {person.display_name or name}",
                                      description=desc, person_id=person.id, source="booking",
                                      reminders=[{"offset_min": 30, "channel": "inapp"}])
    b = Booking(page_id=page.id, person_id=person.id, activity_id=a.id, start_at=start, duration_min=page.duration_min, name=name,
                mobile=mobile, note=(note or "").strip()[:1000] or None, ip=ip)
    session.add(b)
    await session.flush()
    if owner is not None:
        await modset.notify_users(session, [owner.id], f"جلسه جدید رزرو شد: {name}",
                                  f"{WEEKDAYS_FA[loc.weekday()]} {jalali.format_jalali_date(loc.date())} ساعت {jalali.fa_digits(loc.strftime('%H:%M'))}",
                                  f"/activities?open={a.id}", category="assigned_to_me", important=True)
    if page.confirmation_sms:
        from app.modules.sms import service as sms
        text = (page.confirmation_sms.replace("{name}", name).replace("{date}", jalali.format_jalali_date(loc.date()))
                .replace("{time}", jalali.fa_digits(loc.strftime("%H:%M"))).replace("{title}", page.title))
        await sms.send_text(session, mobile, text, kind="auto", person_id=person.id)
    emit(session, "booking.created", "booking", b.id, {"page_id": str(page.id), "person_id": str(person.id), "activity_id": str(a.id)})
    return b


async def cancel_booking(session, b: Booking, user=None):
    from app.modules.activities import service as act_svc
    from app.modules.activities.models import Activity
    if b.status == "cancelled":
        return b
    b.status = "cancelled"
    if b.activity_id:
        a = await session.get(Activity, b.activity_id)
        if a is not None and a.deleted_at is None and not a.done:
            await act_svc.delete_activity(session, a, user)
    await session.flush()
    return b


# ---------------------------------------------------------------- lead capture (لیدا)

async def capture(session, ev: CaptureEvent, data: dict, *, user=None, client_id: str | None = None) -> CaptureLead:
    from app.modules.pipelines import service as pipe_svc
    if not ev.active:
        raise Conflict("این رویداد بسته شده است")
    if client_id:
        ex = (await session.execute(select(CaptureLead).where(CaptureLead.event_id == ev.id, CaptureLead.client_id == client_id))).scalar_one_or_none()
        if ex is not None:
            return ex
    name = " ".join(x for x in [(data.get("first_name") or "").strip(), (data.get("last_name") or "").strip()] if x) or (data.get("name") or "").strip()
    mobile = valid_mobile(data["mobile"]) if data.get("mobile") else None
    if not mobile and not name:
        raise Conflict("دست‌کم نام یا موبایل لازم است")
    if user is None and not mobile:
        raise Conflict("شماره موبایل را بنویسید")
    rating = data.get("rating") if data.get("rating") in RATINGS else "warm"
    interests = [i for i in (data.get("interests") or []) if isinstance(i, str)][:10]
    owner_id = ev.owner_id or (user.id if user is not None else None)
    person, created = await upsert_person(session, name=name, mobile=mobile, email=(data.get("email") or "").strip() or None,
                                          city=(data.get("city") or "").strip() or None, owner_id=owner_id, source="capture", group_id=ev.group_id)
    item = None
    if ev.pipeline_id:
        lines = [f"رویداد: {ev.name}", f"کیفیت سرنخ: {RATINGS[rating]}"]
        if data.get("company"):
            lines.append(f"شرکت/سازمان: {data['company'].strip()}")
        if interests:
            lines.append("علاقه‌مندی: " + "، ".join(interests))
        if data.get("note"):
            lines.append(f"یادداشت: {data['note'].strip()}")
        lines.append("ثبت توسط بازدیدکننده (QR)" if user is None else f"ثبت توسط {user.full_name}")
        item, _ = await pipe_svc.create_item(session, kind="case", title=f"{ev.name} — {person.display_name or mobile}",
                                             pipeline_id=ev.pipeline_id, stage_id=ev.stage_id, owner_id=owner_id, user=None,
                                             person_id=person.id, tags=ev.tags or [], description="\n".join(lines))
    lead = CaptureLead(event_id=ev.id, client_id=client_id, person_id=person.id, item_id=item.id if item else None,
                       captured_by=user.id if user is not None else None, rating=rating, interests=interests,
                       note=(data.get("note") or "").strip() or None)
    session.add(lead)
    await session.flush()
    if ev.club_join and mobile:
        from app.modules.club import service as club
        await club.ensure_member(session, person, via="form")
    if ev.welcome_sms and mobile:
        from app.modules.sms import service as sms
        await sms.send_text(session, mobile, ev.welcome_sms.replace("{name}", person.display_name or "").replace("{event}", ev.name),
                            kind="auto", person_id=person.id)
    if user is None and owner_id:
        await modset.notify_users(session, [owner_id], f"سرنخ جدید از «{ev.name}»", person.display_name or mobile,
                                  f"/cases/{item.id}" if item else f"/people/{person.id}")
    emit(session, "lead.captured", "capture_event", ev.id, {"lead_id": str(lead.id), "person_id": str(person.id),
                                                           "item_id": str(item.id) if item else None, "rating": rating})
    return lead


# ---------------------------------------------------------------- B2B occasions

def next_occurrence(r: OccasionReminder, today: date) -> date:
    jy = jalali.to_jalali(today).year
    for y in (jy, jy + 1):
        try:
            d = jalali.from_jalali(y, r.jmonth, min(r.jday, jalali.month_length(y, r.jmonth)))
        except ValueError:
            continue
        if d >= today:
            return d
    return jalali.from_jalali(jy + 1, r.jmonth, 1)


async def _members(session, r: OccasionReminder):
    from app.modules.people.models import Company, ContactGroupMember, Person
    M = Company if r.entity == "company" else Person
    q = select(M).where(M.tenant_id == tid(), M.deleted_at.is_(None))
    if r.group_ids:
        q = q.where(M.id.in_(select(ContactGroupMember.member_id).where(ContactGroupMember.group_id.in_(r.group_ids))))
    else:
        return []
    return (await session.execute(q)).scalars().all()


async def preview_occasion(session, r: OccasionReminder, today: date | None = None) -> dict:
    today = today or jalali.tehran_today()
    d = next_occurrence(r, today)
    members = await _members(session, r)
    jy = jalali.to_jalali(d).year
    fired = (await session.execute(select(func.count()).select_from(OccasionFire).where(
        OccasionFire.reminder_id == r.id, OccasionFire.jyear == jy))).scalar_one()
    return {"date": d.isoformat(), "jalali": jalali.format_jalali_date(d), "starts": (d - timedelta(days=r.lead_days)).isoformat(),
            "days_left": (d - today).days, "members": len(members), "fired": fired}


async def _tenant_owner(session):
    from app.modules.identity.models import Role, User
    return (await session.execute(select(User.id).join(Role, Role.id == User.role_id).where(
        User.tenant_id == tid(), Role.key == "owner", User.is_active.is_(True)).limit(1))).scalar_one_or_none()


async def run_occasions(session, today: date | None = None, only: uuid.UUID | None = None) -> int:
    """Daily: once inside the window [occasion - lead_days, occasion], one activity per member per Jalali year."""
    from app.modules.activities import service as act_svc
    today = today or jalali.tehran_today()
    q = select(OccasionReminder).where(OccasionReminder.tenant_id == tid(), OccasionReminder.active.is_(True))
    if only:
        q = q.where(OccasionReminder.id == only)
    made = 0
    fallback = None
    for r in (await session.execute(q)).scalars().all():
        d = next_occurrence(r, today)
        if today < d - timedelta(days=max(0, r.lead_days)):
            continue
        jy = jalali.to_jalali(d).year
        done = set((await session.execute(select(OccasionFire.entity_id).where(OccasionFire.reminder_id == r.id,
                                                                                OccasionFire.jyear == jy))).scalars().all())
        t = None
        for m in await _members(session, r):
            if m.id in done:
                continue
            fallback = fallback or await _tenant_owner(session)
            owner = m.owner_id or r.fallback_owner_id or fallback
            if owner is None:
                continue
            t = t or await _type_by_hint(session, r.activity_type_id, "call", "تماس")
            name = getattr(m, "display_name", None) or getattr(m, "name", "") or ""
            title = (r.title or "پیگیری {occasion}").replace("{occasion}", r.name).replace("{name}", name)[:300]
            link = {"company_id": m.id} if r.entity == "company" else {"person_id": m.id}
            a = await act_svc.create_activity(session, type_id=t.id, due_date=today, owner_id=owner, title=title, source="occasion",
                                              description=f"{r.name}: {jalali.format_jalali_date(d)} ({jalali.fa_digits((d - today).days)} روز مانده)",
                                              **link)
            session.add(OccasionFire(reminder_id=r.id, jyear=jy, entity_id=m.id, activity_id=a.id))
            made += 1
        await session.flush()
    return made


DEFAULT_OCCASIONS = [("نوروز", 1, 1, 30), ("روز معلم", 2, 12, 14), ("روز کارمند", 6, 4, 14), ("روز مهندس", 12, 5, 14), ("شب یلدا", 9, 30, 21)]


# ---------------------------------------------------------------- caller ID

async def tel_settings(session) -> dict:
    return await modset.get(session, "telephony")


async def ensure_token(session) -> dict:
    s = await tel_settings(session)
    if not s.get("token"):
        s = await modset.put(session, "telephony", {"token": secrets.token_urlsafe(18)})
    return s


async def lookup_caller(session, norm: str) -> tuple:
    from app.modules.people.models import Company, ContactPhone, Person
    if not norm:
        return None, None
    rows = (await session.execute(select(ContactPhone.owner_type, ContactPhone.owner_id).where(
        ContactPhone.tenant_id == tid(), ContactPhone.number_norm == norm))).all()
    person = company = None
    for typ, oid in rows:
        if typ == "person" and person is None:
            p = await session.get(Person, oid)
            person = p if p is not None and p.deleted_at is None else None
        elif typ == "company" and company is None:
            c = await session.get(Company, oid)
            company = c if c is not None and c.deleted_at is None else None
    return person, company


async def incoming_call(session, *, caller: str, extension: str | None = None, call_id: str | None = None,
                        status: str | None = None) -> CallEvent:
    s = await tel_settings(session)
    norm = normalize_phone(caller)
    if call_id:
        ex = (await session.execute(select(CallEvent).where(CallEvent.tenant_id == tid(), CallEvent.call_id == call_id))).scalar_one_or_none()
        if ex is not None:
            if status in ("ringing", "answered", "missed"):
                ex.status = status
            await session.flush()
            return ex
    uid = (s.get("extensions") or {}).get(str(extension)) if extension else None
    person, company = await lookup_caller(session, norm)
    ev = CallEvent(call_id=call_id, caller_raw=(caller or "")[:40], caller_norm=norm[:30], extension=(extension or None),
                   user_id=uuid.UUID(str(uid)) if uid else None, person_id=person.id if person else None,
                   company_id=company.id if company else None,
                   status=status if status in ("ringing", "answered", "missed") else "ringing")
    session.add(ev)
    await session.flush()
    emit(session, "call.incoming", "call", ev.id, {"caller": norm, "person_id": str(ev.person_id) if ev.person_id else None})
    return ev


async def describe_call(session, ev: CallEvent) -> dict:
    from app.modules.activities.models import Activity
    from app.modules.identity.models import User
    from app.modules.people.models import Company, Person
    from app.modules.pipelines.models import PipelineItem
    person = await session.get(Person, ev.person_id) if ev.person_id else None
    company = await session.get(Company, ev.company_id) if ev.company_id else None
    out = {"id": ev.id, "caller": ev.caller_norm or ev.caller_raw, "extension": ev.extension, "status": ev.status, "at": ev.created_at,
           "direction": ev.direction,
           "person": None, "company": {"id": company.id, "name": company.name} if company else None, "deals": [], "last_activity": None,
           "logged": ev.activity_id is not None}
    if person is not None:
        owner = await session.get(User, person.owner_id) if person.owner_id else None
        out["person"] = {"id": person.id, "name": person.display_name, "code": person.auto_code, "vip": bool(person.vip),
                         "owner": owner.full_name if owner else None}
        items = (await session.execute(select(PipelineItem).where(
            PipelineItem.tenant_id == tid(), PipelineItem.person_id == person.id, PipelineItem.deleted_at.is_(None),
            PipelineItem.status == "open").order_by(PipelineItem.created_at.desc()).limit(3))).scalars().all()
        out["deals"] = [{"id": i.id, "kind": i.kind, "title": i.title, "amount": i.amount, "number": i.number} for i in items]
        la = (await session.execute(select(Activity).where(Activity.person_id == person.id, Activity.deleted_at.is_(None),
                                                           Activity.done.is_(True)).order_by(Activity.done_at.desc()).limit(1))).scalar_one_or_none()
        if la is not None:
            out["last_activity"] = {"title": la.title, "at": la.done_at, "result": la.result}
    return out


async def live_calls(session, user, seconds: int = 120) -> list[dict]:
    s = await tel_settings(session)
    if not s.get("enabled"):
        return []
    cond = [CallEvent.user_id == user.id]
    if s.get("popup_unmapped", True):
        cond.append(CallEvent.user_id.is_(None))
    rows = (await session.execute(select(CallEvent).where(
        CallEvent.tenant_id == tid(), CallEvent.created_at >= utcnow() - timedelta(seconds=seconds), or_(*cond),
        CallEvent.status != "missed", CallEvent.direction == "in").order_by(CallEvent.created_at.desc()).limit(3))).scalars().all()
    return [await describe_call(session, e) for e in rows]


async def log_call(session, ev: CallEvent, user, result: str | None = None, create_person_name: str | None = None):
    from app.modules.activities import service as act_svc
    if ev.activity_id:
        raise Conflict("این تماس قبلاً ثبت شده است")
    if ev.person_id is None and create_person_name and re.fullmatch(r"09\d{9}", ev.caller_norm or ""):
        p, _ = await upsert_person(session, name=create_person_name, mobile=ev.caller_norm, owner_id=user.id, source="call")
        ev.person_id = p.id
    t = await _type_by_hint(session, None, "call", "تماس")
    now = _local(utcnow())
    a = await act_svc.create_activity(session, user=user, type_id=t.id, due_date=now.date(), due_time=now.time().replace(second=0, microsecond=0),
                                      title=f"تماس ورودی از {jalali.fa_digits(ev.caller_norm or ev.caller_raw)}", owner_id=user.id,
                                      person_id=ev.person_id, company_id=ev.company_id, done=True, result=(result or "").strip() or None,
                                      outcome="answered")
    ev.activity_id, ev.status = a.id, "answered"
    await session.flush()
    return a


async def dial(session, user, number: str):
    """Click-to-call: ask the PBX to ring the user's extension and then dial the number (Didar «تماس با یک کلیک»)."""
    import httpx
    s = await tel_settings(session)
    url_t = (s.get("dial_url") or "").strip()
    if not s.get("enabled") or not url_t:
        raise Conflict("تماس با یک کلیک تنظیم نشده است")
    ext = next((k for k, v in (s.get("extensions") or {}).items() if str(v) == str(user.id)), None)
    if not ext:
        raise Conflict("برای شما داخلی تعریف نشده است")
    num = normalize_phone(number)
    if not re.fullmatch(r"0\d{9,11}", num or ""):
        raise Conflict("شماره معتبر نیست")
    url = url_t.replace("{ext}", ext).replace("{number}", num)
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await (c.post(url) if s.get("dial_method") == "POST" else c.get(url))
        if r.status_code >= 400:
            raise Conflict(f"سامانه‌ی تلفن خطا داد ({r.status_code})")
    except httpx.HTTPError as e:
        raise Conflict("سامانه‌ی تلفن در دسترس نیست") from e
    person, company = await lookup_caller(session, num)
    ev = CallEvent(caller_raw=number[:40], caller_norm=num, extension=ext, user_id=user.id, direction="out", status="dialed",
                   person_id=person.id if person else None, company_id=company.id if company else None)
    session.add(ev)
    await session.flush()
    return ev
