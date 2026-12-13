"""Module 12.4 API: staff batches + public activation page (mobile + OTP)."""
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import db, require
from app.modules.club import service as club
from app.modules.common import bad, nf, public_call
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.warranty import service as svc
from app.modules.warranty.models import WarrantyBatch, WarrantySerial

router = APIRouter(prefix="/warranty", tags=["warranty"])
public = APIRouter(prefix="/warranty-public", tags=["warranty-public"])
MANAGE = require("warranty.manage")


class BatchIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    count: int = Field(ge=1, le=svc.MAX_BATCH)
    product_id: uuid.UUID | None = None
    months: int | None = Field(default=None, ge=1, le=120)


@router.get("/batches")
async def batches(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(WarrantyBatch).order_by(WarrantyBatch.created_at.desc()))).scalars().all()
    act = dict((await session.execute(select(WarrantySerial.batch_id, func.count()).where(WarrantySerial.status == "activated").group_by(WarrantySerial.batch_id))).all())
    return [{"id": b.id, "name": b.name, "count": b.count, "months": b.warranty_months, "product_id": b.product_id, "activated": act.get(b.id, 0), "created_at": b.created_at} for b in rows]


@router.post("/batches", status_code=201)
async def create_batch(body: BatchIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        b = await svc.create_batch(session, name=body.name, count=body.count, product_id=body.product_id, months=body.months, user=user)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"id": b.id, "count": b.count}


@router.get("/batches/{bid}/serials")
async def serials(bid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    if await session.get(WarrantyBatch, bid) is None:
        raise nf("دسته پیدا نشد")
    base = get_settings().public_base_url.rstrip("/")
    rows = (await session.execute(select(WarrantySerial).where(WarrantySerial.batch_id == bid).order_by(WarrantySerial.serial))).scalars().all()
    return [{"serial": r.serial, "status": r.status, "url": f"{base}/w/{r.serial}"} for r in rows]


@router.post("/serials/{serial}/void")
async def void(serial: str, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = (await session.execute(select(WarrantySerial).where(WarrantySerial.serial == svc.norm_serial(serial)))).scalar_one_or_none()
    if s is None:
        raise nf("سریال پیدا نشد")
    if s.status == "activated":
        raise bad(Conflict("سریال فعال‌شده باطل نمی‌شود"))
    s.status = "void"
    await session.commit()
    return {"ok": True}


class SettingsIn(BaseModel):
    welcome_points: int | None = Field(default=None, ge=0, le=100000)
    default_months: int | None = Field(default=None, ge=1, le=120)
    confirm_sms: str | None = None


@router.get("/settings")
async def get_settings_(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return await modset.get(session, "warranty")


@router.put("/settings")
async def put_settings(body: SettingsIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    out = await modset.put(session, "warranty", {k: v for k, v in body.model_dump().items() if v is not None})
    await session.commit()
    return out


# ------------------------------------------------------------------ public

class OtpReq(BaseModel):
    mobile: str


class ActivateIn(BaseModel):
    mobile: str
    code: str
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    channel: str | None = Field(default=None, max_length=40)
    purchase_date: str | None = None


@public.get("/{serial}")
async def info(serial: str):
    async def fn(session):
        return await svc.lookup(session, serial)
    return await public_call(fn, "گارانتی")


@public.post("/{serial}/otp")
async def otp(serial: str, body: OtpReq):
    async def fn(session):
        d = await svc.lookup(session, serial)
        if d["state"] != "new":
            raise Conflict("این سریال قبلاً فعال شده است")
        from app.shared.search import normalize_phone
        await club.send_otp(session, normalize_phone(body.mobile), "warranty")
        return {"sent": True}
    return await public_call(fn, "گارانتی")


@public.post("/{serial}/activate")
async def activate(serial: str, body: ActivateIn):
    async def fn(session):
        from datetime import date
        from app.shared.search import normalize_phone
        n = normalize_phone(body.mobile)
        try:
            pd = date.fromisoformat(body.purchase_date) if body.purchase_date else None
        except ValueError:
            raise Conflict("تاریخ خرید نامعتبر است")
        await club.verify_otp(session, n, body.code, "warranty")
        return await svc.activate(session, serial, mobile=n, first_name=body.first_name, last_name=body.last_name, city=body.city, channel=body.channel, purchase_date=pd)
    return await public_call(fn, "گارانتی")
