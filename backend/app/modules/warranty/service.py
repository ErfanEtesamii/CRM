"""Module 12.4 — warranty serials: batches, single activation, expiry, case, club welcome bonus."""
import logging
import re
import secrets
import uuid
from datetime import date, datetime

from sqlalchemy import select

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.events import emit
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.pipelines import service as pipe_svc
from app.modules.pipelines.models import Pipeline
from app.modules.warranty.models import WarrantyBatch, WarrantySerial
from app.shared import jalali
from app.shared.search import normalize_phone

log = logging.getLogger(__name__)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # no 0/O/1/I/L: the serial is read from a label
MAX_BATCH = 5000
CHANNELS = ["فروشگاه اینترنتی فرازهنر", "دیجی‌کالا", "باسلام", "اسنپ‌شاپ", "تپسی‌شاپ", "فروش حضوری", "سایر"]


def new_serial() -> str:
    s = "".join(secrets.choice(ALPHABET) for _ in range(10))
    return f"{s[:5]}-{s[5:]}"


def norm_serial(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]", "", (s or "").upper())
    return f"{s[:5]}-{s[5:]}" if len(s) == 10 else s


async def create_batch(session, *, name: str, count: int, product_id=None, months: int | None = None, user=None) -> WarrantyBatch:
    if not 1 <= count <= MAX_BATCH:
        raise Conflict(f"تعداد سریال‌ها باید بین ۱ و {MAX_BATCH} باشد")
    cfg = await modset.get(session, "warranty")
    months = months or int(cfg["default_months"])
    if not 1 <= months <= 120:
        raise Conflict("مدت گارانتی نامعتبر است")
    b = WarrantyBatch(name=name.strip() or "دسته جدید", product_id=product_id, count=count, warranty_months=months, created_by=user.id if user else None)
    session.add(b)
    await session.flush()
    made: set[str] = set()
    while len(made) < count:
        made.add(new_serial())
    existing = set((await session.execute(select(WarrantySerial.serial).where(WarrantySerial.serial.in_(made)))).scalars())
    while existing:                                         # astronomically rare; keeps the loop honest
        made -= existing
        while len(made) < count:
            made.add(new_serial())
        existing = set((await session.execute(select(WarrantySerial.serial).where(WarrantySerial.serial.in_(made)))).scalars())
    for s in sorted(made):
        session.add(WarrantySerial(serial=s, batch_id=b.id, product_id=product_id, warranty_months=months))
    await session.flush()
    return b


def mask_name(name: str | None) -> str:
    if not name:
        return "یک مشتری"
    parts = name.split()
    return " ".join(p[0] + "…" for p in parts[:2]) if parts else "یک مشتری"


def mask_mobile(m: str | None) -> str:
    return f"{m[:4]}***{m[-2:]}" if m and len(m) >= 8 else ""


async def lookup(session, serial: str) -> dict:
    s = (await session.execute(select(WarrantySerial).where(WarrantySerial.serial == norm_serial(serial)))).scalar_one_or_none()
    if s is None or s.status == "void":
        raise Conflict("این سریال معتبر نیست؛ شماره روی برچسب را دوباره بررسی کنید")
    from app.modules.billing.models import Product
    prod = await session.get(Product, s.product_id) if s.product_id else None
    base = {"serial": s.serial, "product": prod.title if prod else None, "months": s.warranty_months, "channels": CHANNELS}
    if s.status == "new":
        return {**base, "state": "new"}
    from app.modules.people.models import Person
    from app.modules.sms import service as sms
    p = await session.get(Person, s.activated_by_person_id) if s.activated_by_person_id else None
    mobile = await sms.primary_mobile(session, p.id) if p else None
    return {**base, "state": "activated", "activated_on": jalali.format_jalali_date(s.activated_at.date()) if s.activated_at else None,
            "by": mask_name(p.display_name if p else None), "mobile": mask_mobile(mobile), "expires": jalali.format_jalali_date(s.expires_at) if s.expires_at else None}


async def support_pipeline(session) -> Pipeline:
    name = (await modset.get(session, "warranty"))["pipeline_name"]
    pl = (await session.execute(select(Pipeline).where(Pipeline.kind == "case", Pipeline.name == name))).scalars().first()
    if pl is None:
        pl = await pipe_svc.save_pipeline(session, kind="case", name=name, stages_in=[pipe_svc.StageIn(name="فعال‌شده"), pipe_svc.StageIn(name="درخواست خدمات")])
    return pl


async def activate(session, serial: str, *, mobile: str, first_name: str, last_name: str | None = None, city: str | None = None,
                   channel: str | None = None, purchase_date: date | None = None) -> dict:
    """The caller has already verified the OTP for `mobile`. The row is locked so two scans race safely."""
    from app.modules.people import service as people_svc
    s = (await session.execute(select(WarrantySerial).where(WarrantySerial.serial == norm_serial(serial)).with_for_update())).scalar_one_or_none()
    if s is None or s.status == "void":
        raise Conflict("این سریال معتبر نیست")
    if s.status == "activated":
        raise Conflict("این سریال قبلاً فعال شده است؛ اگر فکر می‌کنید اشتباه است با پشتیبانی تماس بگیرید")
    mobile = normalize_phone(mobile)
    if not re.fullmatch(r"09\d{9}", mobile or ""):
        raise Conflict("شماره موبایل درست نیست")
    if not (first_name or "").strip():
        raise Conflict("نام را وارد کنید")
    today = jalali.tehran_today()
    pd = purchase_date or today
    if pd > today:
        raise Conflict("تاریخ خرید نمی‌تواند در آینده باشد")
    addrs = [people_svc.AddressIn(city=city, is_default=True)] if city else []
    p, _, _ = await people_svc.create_person(session, first_name=first_name.strip(), last_name=(last_name or "").strip() or None,
                                             phones=[people_svc.PhoneIn(mobile, "mobile", True, False)], addresses=addrs, source="api")
    expires = jalali.add_jalali_months(pd, s.warranty_months)
    now = utcnow()
    s.status, s.activated_by_person_id, s.activated_at, s.purchase_date, s.purchase_channel, s.city, s.expires_at = "activated", p.id, now, pd, channel, city, expires
    pl = await support_pipeline(session)
    item, _ = await pipe_svc.create_item(session, kind="case", title=f"گارانتی {s.serial} — {p.display_name}", pipeline_id=pl.id, user=None, person_id=p.id,
                                         description=f"سریال: {s.serial}\nکانال خرید: {channel or '—'}\nتاریخ خرید: {jalali.format_jalali_date(pd)}\nانقضا: {jalali.format_jalali_date(expires)}")
    s.item_id = item.id
    bonus = 0
    from app.modules.club import service as club
    m = await club.ensure_member(session, p, via="warranty")
    cfg = await modset.get(session, "warranty")
    if m is not None and int(cfg["welcome_points"]) > 0:
        bonus = await club.award(session, m, "warranty", s.serial, points=int(cfg["welcome_points"]), note="هدیه‌ی فعال‌سازی گارانتی")
    from app.modules.sms import service as sms
    await sms.send_text(session, mobile, cfg["confirm_sms"].replace("{expires}", jalali.format_jalali_date(expires)), kind="auto", person_id=p.id, item_id=item.id)
    emit(session, "warranty.activated", "warranty_serials", s.id, {"person_id": str(p.id), "serial": s.serial, "item_id": str(item.id)})
    await session.flush()
    return {"expires": jalali.format_jalali_date(expires), "bonus_points": bonus, "member_no": m.member_no if m else None}
