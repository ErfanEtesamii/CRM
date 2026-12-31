"""Club API (staff) and the public member portal (OTP login, own data only)."""
import csv
import io
import uuid
from datetime import date, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.core.deps import db, require
from app.modules.club import backfill
from app.modules.club import service as svc
from app.modules.club.models import (CHANNELS, SEGMENTS, ClubCampaign, ClubMember, ClubProgram, ClubTier, Coupon, CouponRedemption, EarnRule, PointsLedger,
                                     Referral, WalletLedger, LEDGER_TYPES)
from app.modules.identity.service import Conflict
from app.shared import jalali

router = APIRouter(prefix="/club", tags=["club"])
public = APIRouter(prefix="/club-portal", tags=["club-portal"])
MANAGE = require("club.manage")
USE = require("deals.manage")          # staff who sell / serve customers


def nf(m="یافت نشد"):
    return HTTPException(404, detail={"code": "not_found", "message": m})


def bad(e: Exception):
    return HTTPException(409, detail={"code": "conflict", "message": str(e)})


async def _member(session, mid) -> ClubMember:
    m = await session.get(ClubMember, mid)
    if m is None:
        raise nf("عضو پیدا نشد")
    return m


async def card(session, m: ClubMember) -> dict:
    from app.modules.people.models import Person
    p = await session.get(Person, m.person_id)
    every = await svc.tiers(session)
    cur = next(t for t in every if t.id == m.tier_id)
    ts = svc.family(every, m.segment)
    nxt = next((t for t in ts if t.order == cur.order + 1), None)
    soon = int((await session.execute(select(func.coalesce(func.sum(PointsLedger.remaining), 0)).where(
        PointsLedger.member_id == m.id, PointsLedger.status == "available", PointsLedger.expires_at <= utcnow() + timedelta(days=30)))).scalar_one())
    coupons = (await session.execute(select(Coupon).where(Coupon.member_id == m.id, Coupon.status == "active", Coupon.expires_at > utcnow()))).scalars().all()
    return {"id": str(m.id), "person_id": str(m.person_id), "name": p.display_name if p else None, "member_no": m.member_no, "status": m.status,
            "tier": {"id": str(cur.id), "name": cur.name, "color": cur.color, "benefits": cur.benefits, "multiplier": float(cur.multiplier)},
            "next_tier": {"name": nxt.name, "remaining_rials": max(nxt.min_spend_rials - m.spend_12m, 0)} if nxt else None,
            "spend_12m": m.spend_12m, "orders_12m": m.orders_12m, "segment": m.segment, "segment_label": SEGMENTS.get(m.segment),
            "offers": ((await svc.get_program(session)).settings or {}).get("offers", {}).get(m.segment, []), "points_available": m.points_available, "points_pending": m.points_pending, "points_expiring_30d": soon,
            "wallet_balance": m.wallet_balance, "referral_code": m.referral_code, "joined_via": m.joined_via, "joined_at": m.joined_at,
            "marketing_opt_in": m.marketing_opt_in, "tier_locked_until": m.tier_locked_until,
            "coupons": [{"code": c.code, "kind": c.kind, "value": c.value, "expires_at": c.expires_at, "min_order": c.min_order_rials} for c in coupons]}


async def ledger_view(session, m, limit=100) -> list[dict]:
    rows = (await session.execute(select(PointsLedger).where(PointsLedger.member_id == m.id).order_by(PointsLedger.created_at.desc()).limit(limit))).scalars().all()
    return [{"at": r.created_at, "type": r.type, "label": LEDGER_TYPES.get(r.type, r.type), "points": r.points, "status": r.status, "note": r.note,
             "available_at": r.available_at, "expires_at": r.expires_at} for r in rows]


# ================================================================ staff API

@router.get("/person/{pid}")
async def person_card(pid: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    m = (await session.execute(select(ClubMember).where(ClubMember.person_id == pid))).scalar_one_or_none()
    if m is None:
        return None
    return {**await card(session, m), "ledger": await ledger_view(session, m)}


@router.get("/preview-earn")
async def preview_earn(item_id: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, item_id)
    if item is None:
        raise nf("معامله پیدا نشد")
    return await svc.preview_earn(session, item) or {"is_member": False, "points": 0, "channel_eligible": False}


@router.post("/person/{pid}/enroll", status_code=201)
async def enroll(pid: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    from app.modules.people.models import Person
    p = await session.get(Person, pid)
    if p is None:
        raise nf("شخص پیدا نشد")
    m = await svc.ensure_member(session, p, via="staff")
    if m is None:
        raise bad(Conflict("برای عضویت، شماره موبایل لازم است"))
    await session.commit()
    return await card(session, m)


@router.get("/members")
async def members(q: str | None = None, tier_id: uuid.UUID | None = None, date_from: date | None = None, date_to: date | None = None,
                  min_amount: int | None = None, max_amount: int | None = None, segment: str | None = None, min_orders: int | None = None,
                  max_orders: int | None = None, inactive_days: int | None = Query(None, ge=1, le=3650), birth_month: int | None = Query(None, ge=1, le=12),
                  joined_days: int | None = Query(None, ge=1, le=400), page: int = 1, user=Depends(USE), session: AsyncSession = Depends(db)):
    """Member list. A purchase-date range keeps members with a won deal inside it (Tehran days, both ends included), and the
    amount filter then applies to the purchases of that range; without a range it applies to the 12-month spend."""
    from app.modules.people.models import Person
    from app.modules.pipelines.models import PipelineItem
    won = [PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.deleted_at.is_(None)]
    if date_from:
        won.append(PipelineItem.won_at >= jalali.local_day_start_utc(date_from))
    if date_to:
        won.append(PipelineItem.won_at < jalali.local_day_start_utc(date_to + timedelta(days=1)))
    buys = (select(PipelineItem.person_id.label("person_id"), func.max(PipelineItem.won_at).label("last_at"),
                   func.sum(PipelineItem.amount).label("total"), func.count().label("n")).where(*won).group_by(PipelineItem.person_id).subquery())
    ranged = bool(date_from or date_to)
    spend = buys.c.total if ranged else ClubMember.spend_12m
    conds = [Person.deleted_at.is_(None)]
    if q:
        conds.append(or_(Person.display_name.ilike(f"%{q}%"), ClubMember.member_no.ilike(f"%{q}%")))
    if ranged:
        conds.append(buys.c.person_id.is_not(None))
    if min_amount is not None:
        conds.append(spend >= min_amount)
    if max_amount is not None:
        conds.append(spend <= max_amount)
    orders = buys.c.n if ranged else ClubMember.orders_12m
    if min_orders is not None:
        conds.append(orders >= min_orders)
    if max_orders is not None:
        conds.append(orders <= max_orders)
    if inactive_days:
        conds.append(Person.id.not_in(svc.recent_buyers(inactive_days)))
    if joined_days:
        conds.append(ClubMember.joined_at >= utcnow() - timedelta(days=joined_days))
    if birth_month:                                        # Jalali month: not expressible in SQL
        born = (await session.execute(select(Person.id, Person.birthday).join(ClubMember, ClubMember.person_id == Person.id).where(Person.birthday.is_not(None)))).all()
        conds.append(Person.id.in_([i for i, b in born if jalali.to_jalali(b).month == birth_month]))

    def query(*cols):
        return (select(*cols).select_from(ClubMember).join(Person, Person.id == ClubMember.person_id)
                .outerjoin(buys, buys.c.person_id == Person.id).where(*conds))

    # segment counts ignore the segment and tier filters
    seg_counts = dict((await session.execute(query(ClubMember.segment, func.count()).group_by(ClubMember.segment))).all())
    if segment:
        conds.append(ClubMember.segment == segment)
    # per-tier counts ignore the tier filter itself, so every tier button shows what it would list
    counts = dict((await session.execute(query(ClubMember.tier_id, func.count()).group_by(ClubMember.tier_id))).all())
    ts = await svc.tiers(session)
    stmt = query(ClubMember, Person, spend.label("spend"), buys.c.last_at)
    if tier_id:
        stmt = stmt.where(ClubMember.tier_id == tier_id)
    total = counts.get(tier_id, 0) if tier_id else sum(counts.values())
    rows = (await session.execute(stmt.order_by(spend.desc(), ClubMember.member_no).limit(50).offset((max(page, 1) - 1) * 50))).all()
    names = {t.id: t.name for t in ts}
    out = [{"id": str(m.id), "person_id": str(p.id), "name": p.display_name, "member_no": m.member_no, "tier": names[m.tier_id], "tier_id": str(m.tier_id),
            "points_available": m.points_available, "points_pending": m.points_pending, "wallet_balance": m.wallet_balance,
            "spend_12m": m.spend_12m, "spend": int(sp or 0), "segment": m.segment, "segment_label": SEGMENTS.get(m.segment), "orders_12m": m.orders_12m, "last_purchase_at": last, "joined_via": m.joined_via} for m, p, sp, last in rows]
    return {"total": total, "page_size": 50, "segments": [{"key": k, "label": v, "count": seg_counts.get(k, 0)} for k, v in SEGMENTS.items()],
            "tiers": [{"id": str(t.id), "name": t.name, "segment": t.segment, "color": t.color, "count": counts.get(t.id, 0)} for t in ts], "items": out}


@router.get("/members/{mid}")
async def member_detail(mid: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    m = await _member(session, mid)
    return {**await card(session, m), "ledger": await ledger_view(session, m)}


class AdjustIn(BaseModel):
    points: int = Field(ne=0)
    reason: str = Field(min_length=1, max_length=300)


@router.post("/members/{mid}/adjust")
async def adjust(mid: uuid.UUID, body: AdjustIn, user=Depends(require("club.adjust_points")), session: AsyncSession = Depends(db)):
    await _member(session, mid)
    try:
        await svc.adjust_points(session, mid, body.points, body.reason, user=user)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return await card(session, await _member(session, mid))


class SegmentIn(BaseModel):
    segment: str | None = Field(default=None, pattern="^(b2b|online|in_person)$")     # None = back to automatic


@router.put("/members/{mid}/segment")
async def set_segment(mid: uuid.UUID, body: SegmentIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    m = await _member(session, mid)
    m.segment_manual = body.segment is not None
    if body.segment:
        m.segment = body.segment
    await svc.update_spend_and_tier(session, m, quiet=True)
    await session.commit()
    return await card(session, m)


@router.post("/members/{mid}/otp")
async def redeem_otp(mid: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        await svc.issue_redeem_otp(session, await _member(session, mid))
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"sent": True}


class RedeemIn(BaseModel):
    points: int = Field(gt=0)
    kind: str = Field(pattern="^(coupon|wallet)$")
    otp: str | None = None


@router.post("/members/{mid}/redeem")
async def redeem(mid: uuid.UUID, body: RedeemIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    await _member(session, mid)
    try:
        out = await svc.redeem(session, mid, body.points, body.kind, staff=True, otp=body.otp, created_by=user.id)
    except Conflict as e:
        await session.rollback()
        raise bad(e)
    await session.commit()
    return {"card": await card(session, await _member(session, mid)), "coupon": getattr(out, "code", None)}


class CouponIn(BaseModel):
    kind: str = "percent"
    value: int = Field(gt=0)
    valid_days: int = Field(default=30, ge=1, le=730)
    min_order: int = 0
    max_discount: int | None = None
    channels: list[str] | None = None
    member_id: uuid.UUID | None = None


@router.post("/coupons", status_code=201)
async def create_coupon(body: CouponIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    m = await _member(session, body.member_id) if body.member_id else None
    try:
        c = await svc.issue_coupon(session, kind=body.kind, value=body.value, member=m, valid_days=body.valid_days, min_order=body.min_order,
                                   max_discount=body.max_discount, channels=body.channels, created_from="staff")
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"id": str(c.id), "code": c.code, "woo": bool(c.woo_coupon_id)}


@router.get("/coupons")
async def list_coupons(member_id: uuid.UUID | None = None, user=Depends(USE), session: AsyncSession = Depends(db)):
    q = select(Coupon).order_by(Coupon.created_at.desc()).limit(100)
    if member_id:
        q = q.where(Coupon.member_id == member_id)
    return [{"id": str(c.id), "code": c.code, "kind": c.kind, "value": c.value, "status": c.status, "used_count": c.used_count, "expires_at": c.expires_at,
             "created_from": c.created_from} for c in (await session.execute(q)).scalars()]


class ValidateIn(BaseModel):
    code: str
    order_total: int = Field(ge=0)
    channel: str = "website"
    member_id: uuid.UUID | None = None
    product_group_ids: list[uuid.UUID] | None = None
    shipping: int = 0


@router.post("/coupons/validate")
async def validate(body: ValidateIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    return await svc.validate_coupon(session, body.code, order_total=body.order_total, channel=body.channel, member_id=body.member_id,
                                     product_group_ids=[str(x) for x in body.product_group_ids or []], shipping=body.shipping)


class LineIn(BaseModel):
    product_id: uuid.UUID | None = None
    title: str | None = None
    qty: float = 1
    unit_price: int = Field(ge=0)
    discount_value: int = 0


class InPersonIn(BaseModel):
    mobile: str
    first_name: str | None = None
    last_name: str | None = None
    birthday: date | None = None
    lines: list[LineIn] | None = None
    amount: int | None = None
    coupon_code: str | None = None
    redeem_points: int = 0
    otp: str | None = None
    referral_code: str | None = None


@router.post("/in-person", status_code=201)
async def in_person(body: InPersonIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        out = await svc.in_person_purchase(session, mobile=body.mobile, first_name=body.first_name, last_name=body.last_name, birthday=body.birthday,
                                           lines=[l.model_dump(mode="json") for l in body.lines] if body.lines else None, amount=body.amount,
                                           coupon_code=body.coupon_code, redeem_points=body.redeem_points, otp=body.otp, referral_code=body.referral_code, user=user)
    except Conflict as e:
        await session.rollback()
        raise bad(e)
    await session.commit()
    return out


@router.post("/in-person/otp")
async def in_person_otp(mobile: str, user=Depends(USE), session: AsyncSession = Depends(db)):
    from app.modules.people.models import ContactPhone
    from app.shared.search import normalize_phone
    n = normalize_phone(mobile)
    ph = (await session.execute(select(ContactPhone).where(ContactPhone.number_norm == n).limit(1))).scalar_one_or_none()
    m = (await session.execute(select(ClubMember).where(ClubMember.person_id == ph.owner_id))).scalar_one_or_none() if ph else None
    if m is None:
        raise nf("عضو باشگاه با این شماره پیدا نشد")
    try:
        await svc.issue_redeem_otp(session, m)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"sent": True, "member_id": str(m.id), "points_available": m.points_available}


@router.get("/dashboard")
async def dashboard(days: int = 30, user=Depends(USE), session: AsyncSession = Depends(db)):
    return await svc.dashboard(session, since=utcnow() - timedelta(days=max(1, min(days, 400))))


@router.get("/liability")
async def liability(format: str = "json", user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    data = await svc.liability(session)
    if format != "csv":
        return data
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["member_no", "points_available", "wallet_rials", "liability_rials"])
    program = await svc.get_program(session)
    for m in (await session.execute(select(ClubMember).where(ClubMember.status == "active"))).scalars():
        w.writerow([m.member_no, m.points_available, m.wallet_balance, m.points_available * program.point_value_rials + m.wallet_balance])
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=club-liability.csv"})


# ---------------- settings

@router.get("/program")
async def get_program(user=Depends(USE), session: AsyncSession = Depends(db)):
    p = await svc.get_program(session)
    ts = await svc.tiers(session, p)
    rules = (await session.execute(select(EarnRule).where(EarnRule.program_id == p.id).order_by(EarnRule.priority))).scalars().all()
    await session.commit()
    return {"id": str(p.id), "name": p.name, "active": p.active, "earn_rate": p.earn_rate, "pending_days": p.pending_days, "expiry_months": p.expiry_months,
            "point_value_rials": p.point_value_rials, "min_redeem_points": p.min_redeem_points, "max_redeem_percent": p.max_redeem_percent,
            "channels_enabled": p.channels_enabled, "channels": CHANNELS, "settings": p.settings,
            "tiers": [{"id": str(t.id), "name": t.name, "order": t.order, "min_spend_rials": t.min_spend_rials, "multiplier": float(t.multiplier), "benefits": t.benefits, "color": t.color, "segment": t.segment, "min_orders": t.min_orders} for t in ts],
            "rules": [{"id": str(r.id), "name": r.name, "trigger": r.trigger, "conditions": r.conditions, "points_fixed": r.points_fixed,
                       "multiplier": float(r.multiplier) if r.multiplier else None, "max_per_member": r.max_per_member, "active": r.active, "priority": r.priority} for r in rules]}


class ProgramIn(BaseModel):
    name: str | None = None
    active: bool | None = None
    earn_rate: int | None = Field(default=None, ge=1)
    pending_days: int | None = Field(default=None, ge=0, le=90)
    expiry_months: int | None = Field(default=None, ge=1, le=60)
    point_value_rials: int | None = Field(default=None, ge=1)
    min_redeem_points: int | None = Field(default=None, ge=1)
    max_redeem_percent: int | None = Field(default=None, ge=1, le=100)
    channels_enabled: list[str] | None = None
    settings: dict | None = None


@router.put("/program")
async def put_program(body: ProgramIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    p = await svc.get_program(session)
    data = body.model_dump(exclude_unset=True)
    if "channels_enabled" in data and set(data["channels_enabled"]) - set(CHANNELS):
        raise HTTPException(422, detail={"code": "invalid", "message": "کانال نامعتبر است"})
    if "settings" in data:
        data["settings"] = {**(p.settings or {}), **data["settings"]}
    for k, v in data.items():
        setattr(p, k, v)
    await session.commit()
    return {"ok": True}


class TierIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    min_spend_rials: int = Field(ge=0)
    multiplier: float = Field(ge=1, le=10)
    benefits: dict | None = None
    color: str | None = None
    segment: str | None = Field(default=None, pattern="^b2b$")
    min_orders: int = Field(default=0, ge=0)


@router.post("/tiers", status_code=201)
async def add_tier(body: TierIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    p = await svc.get_program(session)
    n = len([t for t in await svc.tiers(session, p) if t.segment == body.segment])
    t = ClubTier(program_id=p.id, order=n, **body.model_dump())
    session.add(t)
    await session.commit()
    return {"id": str(t.id)}


@router.put("/tiers/{tid}")
async def put_tier(tid: uuid.UUID, body: TierIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    t = await session.get(ClubTier, tid)
    if t is None:
        raise nf()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    await session.commit()
    return {"ok": True}


class RuleIn(BaseModel):
    name: str
    trigger: str
    conditions: dict | None = None
    points_fixed: int | None = Field(default=None, ge=0)
    multiplier: float | None = Field(default=None, ge=0)
    max_per_member: int | None = None
    active: bool = True
    priority: int = 0


@router.post("/rules", status_code=201)
async def add_rule(body: RuleIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    from app.modules.club.models import RULE_TRIGGERS
    if body.trigger not in RULE_TRIGGERS:
        raise HTTPException(422, detail={"code": "invalid", "message": "نوع قانون نامعتبر است"})
    r = EarnRule(program_id=(await svc.get_program(session)).id, **body.model_dump())
    session.add(r)
    await session.commit()
    return {"id": str(r.id)}


@router.put("/rules/{rid}")
async def put_rule(rid: uuid.UUID, body: RuleIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    r = await session.get(EarnRule, rid)
    if r is None:
        raise nf()
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    await session.commit()
    return {"ok": True}


@router.delete("/rules/{rid}", status_code=204)
async def del_rule(rid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    r = await session.get(EarnRule, rid)
    if r is None:
        raise nf()
    await session.delete(r)
    await session.commit()


@router.post("/plan/apply")
async def apply_plan(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    """Loads the club plan document into the programme (once; later edits are never overwritten)."""
    from app.modules.club import playbook
    out = await playbook.apply(session)
    await session.commit()
    return out


# ---------------- campaigns and referrals

class CampaignIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    audience: dict | None = None
    reward: dict | None = None
    message: str | None = None
    channel: str = "sms"
    schedule: dict | None = None
    status: str = Field(default="draft", pattern="^(draft|active|paused)$")


@router.get("/campaigns")
async def campaigns(user=Depends(USE), session: AsyncSession = Depends(db)):
    return [{"id": str(c.id), "name": c.name, "status": c.status, "audience": c.audience, "reward": c.reward, "message": c.message, "schedule": c.schedule,
             "stats": await svc.campaign_stats(session, c), "last_run_at": c.last_run_at} for c in (await session.execute(select(ClubCampaign).order_by(ClubCampaign.created_at.desc()))).scalars()]


@router.post("/campaigns", status_code=201)
async def add_campaign(body: CampaignIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    c = ClubCampaign(**body.model_dump())
    session.add(c)
    await session.commit()
    return {"id": str(c.id)}


@router.put("/campaigns/{cid}")
async def put_campaign(cid: uuid.UUID, body: CampaignIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    c = await session.get(ClubCampaign, cid)
    if c is None:
        raise nf()
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    await session.commit()
    return {"ok": True}


@router.post("/campaigns/{cid}/run")
async def run_campaign(cid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    c = await session.get(ClubCampaign, cid)
    if c is None:
        raise nf()
    out = await svc.run_campaign(session, c)
    await session.commit()
    return out


@router.get("/referrals")
async def referrals(user=Depends(USE), session: AsyncSession = Depends(db)):
    return [{"id": str(r.id), "status": r.status, "reason": r.reason, "code": r.code_used, "created_at": r.created_at}
            for r in (await session.execute(select(Referral).order_by(Referral.created_at.desc()).limit(100))).scalars()]


class OverrideIn(BaseModel):
    approve: bool
    reason: str = Field(min_length=1)


@router.post("/referrals/{rid}/override")
async def override_referral(rid: uuid.UUID, body: OverrideIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    r = await session.get(Referral, rid)
    if r is None:
        raise nf()
    await svc.override_referral(session, r, body.approve, body.reason)
    await session.commit()
    return {"status": r.status}


# ================================================================ portal (public)

class OtpReq(BaseModel):
    mobile: str


class OtpVerify(BaseModel):
    mobile: str
    code: str


async def _portal(request: Request, fn):
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="system", name="پورتال باشگاه"))
    async with sessionmaker()() as session:
        out = await fn(session)
        await session.commit()
        return out


async def portal_member(request: Request, session) -> ClubMember:
    h = request.headers.get("authorization", "")
    try:
        d = svc.decode_portal_token(h.removeprefix("Bearer ").strip())
    except jwt.PyJWTError:
        raise HTTPException(401, detail={"code": "no_token", "message": "ابتدا وارد شوید"})
    m = await session.get(ClubMember, uuid.UUID(d["sub"]))
    if m is None or m.status != "active":
        raise HTTPException(401, detail={"code": "no_token", "message": "ابتدا وارد شوید"})
    return m


@public.post("/otp")
async def portal_otp(body: OtpReq, request: Request):
    async def fn(session):
        from app.modules.people.models import ContactPhone
        from app.shared.search import normalize_phone
        n = normalize_phone(body.mobile)
        ph = (await session.execute(select(ContactPhone).where(ContactPhone.number_norm == n, ContactPhone.owner_type == "person"))).scalars().first()
        m = (await session.execute(select(ClubMember).where(ClubMember.person_id == ph.owner_id, ClubMember.status == "active"))).scalar_one_or_none() if ph else None
        if m is not None:                                  # same answer either way: never reveal who is a member
            try:
                await svc.send_otp(session, n, "login")
            except Conflict as e:
                raise bad(e)
        return {"sent": True}
    return await _portal(request, fn)


@public.post("/login")
async def portal_login(body: OtpVerify, request: Request):
    async def fn(session):
        from app.modules.people.models import ContactPhone
        from app.shared.search import normalize_phone
        n = normalize_phone(body.mobile)
        try:
            await svc.verify_otp(session, n, body.code, "login")
        except Conflict as e:
            await session.commit()
            raise bad(e)
        ph = (await session.execute(select(ContactPhone).where(ContactPhone.number_norm == n, ContactPhone.owner_type == "person"))).scalars().first()
        m = (await session.execute(select(ClubMember).where(ClubMember.person_id == ph.owner_id, ClubMember.status == "active"))).scalar_one_or_none() if ph else None
        if m is None:
            raise bad(Conflict("عضو باشگاه با این شماره پیدا نشد"))
        return {"token": svc.portal_token(m)}
    return await _portal(request, fn)


@public.get("/me")
async def portal_me(request: Request):
    async def fn(session):
        m = await portal_member(request, session)
        base = await card(session, m)
        program = await svc.get_program(session)
        ts = await svc.tiers(session, program)
        from app.modules.people.models import Person
        p = await session.get(Person, m.person_id)
        return {**{k: v for k, v in base.items() if k not in ("person_id", "id")}, "first_name": p.first_name, "last_name": p.last_name, "birthday": p.birthday,
                "referral_link": f"https://farazhonar.com/?ref={m.referral_code}", "ledger": await ledger_view(session, m, 50),
                "tiers": [{"name": t.name, "min_spend_rials": t.min_spend_rials, "benefits": t.benefits} for t in svc.family(ts, m.segment)],
                "rules": {"earn_rate": program.earn_rate, "point_value_rials": program.point_value_rials, "min_redeem_points": program.min_redeem_points,
                          "max_redeem_percent": program.max_redeem_percent, "pending_days": program.pending_days, "expiry_months": program.expiry_months,
                          "terms": (program.settings or {}).get("terms")}}
    return await _portal(request, fn)


@public.get("/purchases")
async def portal_purchases(request: Request):
    async def fn(session):
        from app.modules.pipelines.models import Pipeline, PipelineItem
        m = await portal_member(request, session)
        rows = (await session.execute(select(PipelineItem).where(PipelineItem.person_id == m.person_id, PipelineItem.kind == "deal", PipelineItem.status == "won",
                                                                 PipelineItem.deleted_at.is_(None)).order_by(PipelineItem.won_at.desc()).limit(50))).scalars().all()
        out = []
        for it in rows:
            pl = await session.get(Pipeline, it.pipeline_id)
            out.append({"title": it.title, "amount": it.amount, "at": it.won_at, "channel": CHANNELS[svc.channel_of(it, pl.name if pl else None)]})
        return out
    return await _portal(request, fn)


class ProfileIn(BaseModel):
    first_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, max_length=80)
    birthday: date | None = None
    marketing_opt_in: bool | None = None


@public.put("/profile")
async def portal_profile(body: ProfileIn, request: Request):
    async def fn(session):
        from app.modules.people.models import Person
        m = await portal_member(request, session)
        p = await session.get(Person, m.person_id)
        d = body.model_dump(exclude_unset=True)
        if "marketing_opt_in" in d:
            m.marketing_opt_in = bool(d.pop("marketing_opt_in"))
        for k, v in d.items():
            setattr(p, k, v)
        if svc.profile_complete(p):
            await svc.award(session, m, "profile_complete", "profile_complete")
        return {"ok": True}
    return await _portal(request, fn)


# ---------------- member profile: contact info, purchases with their points, activities (club-profile)

@router.get("/members/{mid}/full")
async def member_full(mid: uuid.UUID, user=Depends(USE), session: AsyncSession = Depends(db)):
    from app.modules.activities.models import Activity
    from app.modules.people.router import get_person
    from app.modules.pipelines.models import DealLine, Pipeline, PipelineItem, Source
    m = await _member(session, mid)
    person = await get_person(m.person_id, user=user, session=session)      # same visibility rules as the person page
    source = await session.get(Source, uuid.UUID(person["source_id"])) if person.get("source_id") else None

    deals = (await session.execute(select(PipelineItem, Pipeline.name).join(Pipeline, Pipeline.id == PipelineItem.pipeline_id).where(
        PipelineItem.person_id == m.person_id, PipelineItem.kind == "deal", PipelineItem.deleted_at.is_(None))
        .order_by(func.coalesce(PipelineItem.won_at, PipelineItem.created_at).desc()))).all()
    lines: dict = {}
    for ln in (await session.execute(select(DealLine).where(DealLine.item_id.in_([d.id for d, _ in deals])).order_by(DealLine.order))).scalars():
        lines.setdefault(str(ln.item_id), []).append({"title": ln.title_snapshot, "qty": float(ln.qty), "unit_price": ln.unit_price})
    earned: dict = {}                                                       # only points really booked in the ledger
    for sid, pts in (await session.execute(select(PointsLedger.source_id, PointsLedger.points).where(
            PointsLedger.member_id == m.id, PointsLedger.source_type == "deal", PointsLedger.type == "earn",
            PointsLedger.status != "reversed"))).all():
        key = str(sid).split(":")[0]
        earned[key] = earned.get(key, 0) + pts
    acts = (await session.execute(select(Activity).where(Activity.person_id == m.person_id).order_by(Activity.due_at.desc()).limit(30))).scalars().all()

    return {
        "person": person, "source": source.name if source else None,
        "deals": [{"id": str(d.id), "number": d.number, "title": d.title, "status": d.status, "amount": d.amount,
                   "at": d.won_at or d.created_at, "channel": CHANNELS[svc.channel_of(d, pname)], "points": earned.get(str(d.id)),
                   "description": d.description, "lines": lines.get(str(d.id), [])} for d, pname in deals],
        "activities": [{"at": a.due_at, "title": a.title, "done": a.done, "result": a.result, "description": a.description} for a in acts],
    }


# ---------------- points for purchases made before the club (manager only)

@router.get("/backfill")
async def backfill_status(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return await backfill.status(session)


@router.post("/backfill/preview")
async def backfill_preview(body: backfill.BackfillIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return await backfill.preview(session, body)


@router.post("/backfill/apply")
async def backfill_apply(body: backfill.BackfillIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    out = await backfill.apply(session, body, user.id)
    await session.commit()
    return out


@router.post("/backfill/undo")
async def backfill_undo(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    out = await backfill.undo(session)
    await session.commit()
    return out
