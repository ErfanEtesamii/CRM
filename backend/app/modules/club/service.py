"""Module 8 engine (SPEC 8.4-8.12). Money-like values are integers; every balance change runs under a member row lock
and the cached balances are rebuilt from the ledgers."""
import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta, timezone

import jwt
from dateutil.relativedelta import relativedelta
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.events import emit, subscribe
from app.modules.club.models import (ClubCampaign, ClubMember, ClubProgram, ClubTier, ClubOtp, Coupon, CouponRedemption, EarnRule,
                                     PointsLedger, Referral, WalletLedger)
from app.modules.identity.service import Conflict
from app.shared import jalali
from app.shared.search import normalize_phone
from app.shared.sequences import next_code

log = logging.getLogger(__name__)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"            # no 0/O/1/I
WOO_POST = None                                              # tests inject: async (url, auth, json) -> (status, json)
OTP_TTL = timedelta(minutes=5)
OTP_COOLDOWN = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5
PORTAL_TTL = timedelta(days=7)
POSITIVE = ("earn", "bonus", "adjust", "transfer_in")
CHANNEL_BY_PREFIX = {"woo": "website", "digikala": "digikala", "snappshop": "snappshop", "basalam": "basalam", "tapsishop": "tapsishop"}


def add_months(dt: datetime, n: int) -> datetime:
    return dt + relativedelta(months=n)


def _code(n: int) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(n))


# ================================================================ program

DEFAULT_TIERS = [("برنزی", 0, 1.0, {}, "#b45309"),
                 ("نقره‌ای", 200_000_000, 1.25, {"gift_wrap": True}, "#94a3b8"),
                 ("طلایی", 600_000_000, 1.5, {"gift_wrap": True, "discount_percent": 5, "early_access": True}, "#eab308"),
                 ("الماس", 1_500_000_000, 2.0, {"gift_wrap": True, "discount_percent": 10, "free_shipping": True, "manager": True,
                                                "early_access": True}, "#38bdf8")]
DEFAULT_RULES = [("عضویت", "join", 200, None), ("تکمیل پروفایل", "profile_complete", 100, None), ("ماه تولد", "birthday", 300, None),
                 ("اولین خرید ×۲", "first_purchase", None, 2), ("ثبت نظر", "review", 50, None),
                 ("معرف", "referral_referrer", 500, None), ("معرفی‌شده", "referral_referee", 500, None)]


async def get_program(session: AsyncSession) -> ClubProgram:
    p = (await session.execute(select(ClubProgram).limit(1))).scalars().first()
    if p is None:
        p = ClubProgram(settings={"thank_you_percent": 5, "thank_you_days": 10, "referral_monthly_limit": 10, "approval_threshold": 5000,
                                  "b2b_cap_rials": 0})
        session.add(p)
        await session.flush()
        for i, (name, spend, mult, ben, color) in enumerate(DEFAULT_TIERS):
            session.add(ClubTier(program_id=p.id, name=name, order=i, min_spend_rials=spend, multiplier=mult, benefits=ben, color=color))
        for i, (name, trig, pts, mult) in enumerate(DEFAULT_RULES):
            session.add(EarnRule(program_id=p.id, name=name, trigger=trig, points_fixed=pts, multiplier=mult, priority=i))
        await session.flush()
    return p


async def tiers(session, program=None) -> list[ClubTier]:
    program = program or await get_program(session)
    return list((await session.execute(select(ClubTier).where(ClubTier.program_id == program.id).order_by(ClubTier.order))).scalars())


def family(ts: list[ClubTier], segment: str | None) -> list[ClubTier]:
    """The tier ladder of a segment. Organizational members have their own one once it is defined."""
    own = [t for t in ts if segment == "b2b" and t.segment == "b2b"]
    return own or [t for t in ts if t.segment is None]


def _setting(program, key, default=None):
    v = (program.settings or {}).get(key)
    return default if v is None else v


def _fill(text: str, m: ClubMember, person) -> str:
    return text.replace("{{first_name}}", person_name(person)).replace("{{member_no}}", m.member_no)


async def rules_for(session, trigger: str) -> list[EarnRule]:
    return list((await session.execute(select(EarnRule).where(EarnRule.trigger == trigger, EarnRule.active.is_(True)).order_by(EarnRule.priority))).scalars())


async def _primary_mobile(session, person_id) -> str | None:
    from app.modules.sms import service as sms
    return await sms.primary_mobile(session, person_id)


# ================================================================ ledgers and balances

async def lock_member(session, member_id) -> ClubMember:
    return (await session.execute(select(ClubMember).where(ClubMember.id == member_id).with_for_update().execution_options(populate_existing=True))).scalar_one()


async def add_ledger(session, m: ClubMember, *, type: str, points: int, status: str, source_type: str, source_id: str,
                     available_at=None, expires_at=None, remaining: int = 0, rule_id=None, note=None, created_by=None) -> PointsLedger | None:
    """Idempotent through uq_points_idem: returns None when the same (source, type) was already booked."""
    values = dict(tenant_id=current_tenant_id(), member_id=m.id, type=type, points=points, status=status, available_at=available_at,
                  expires_at=expires_at, remaining=remaining, source_type=source_type, source_id=str(source_id), rule_id=rule_id,
                  note=note, created_by=created_by, created_at=utcnow(), expiry_warned=0)
    import uuid
    values["id"] = uuid.uuid4()
    stmt = pg_insert(PointsLedger).values(**values).on_conflict_do_nothing(constraint="uq_points_idem").returning(PointsLedger.id)
    got = (await session.execute(stmt)).scalar_one_or_none()
    if got is None:
        return None
    return await session.get(PointsLedger, got, populate_existing=True)


async def recompute(session, m: ClubMember) -> ClubMember:
    avail = (await session.execute(select(func.coalesce(func.sum(PointsLedger.remaining), 0)).where(
        PointsLedger.member_id == m.id, PointsLedger.status == "available"))).scalar_one()
    pend = (await session.execute(select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
        PointsLedger.member_id == m.id, PointsLedger.status == "pending"))).scalar_one()
    wallet = (await session.execute(select(func.coalesce(func.sum(WalletLedger.amount_rials), 0)).where(WalletLedger.member_id == m.id))).scalar_one()
    m.points_available, m.points_pending, m.wallet_balance = int(avail), int(pend), int(wallet)
    await session.flush()
    return m


async def _repay_debt(session, m: ClubMember, row: PointsLedger):
    """Negative balance (after a refund of spent points) is repaid first by newly available points."""
    debts = (await session.execute(select(PointsLedger).where(PointsLedger.member_id == m.id, PointsLedger.status == "available",
                                                              PointsLedger.remaining < 0).order_by(PointsLedger.created_at))).scalars().all()
    for d in debts:
        if row.remaining <= 0:
            break
        take = min(row.remaining, -d.remaining)
        row.remaining -= take
        d.remaining += take
        if d.remaining == 0:
            d.status = "consumed"
    if row.remaining == 0:
        row.status = "consumed"


async def _make_available(session, m, row: PointsLedger, at: datetime, program):
    row.status, row.available_at = "available", row.available_at or at
    row.expires_at = add_months(row.available_at, program.expiry_months)
    row.remaining = row.points
    await _repay_debt(session, m, row)


def person_name(p) -> str:
    return (p.first_name or p.display_name or "").strip()


async def notify(session, m: ClubMember, text: str, *, marketing: bool = False):
    from app.modules.sms import service as sms
    from app.modules.people.models import Person
    if marketing and not m.marketing_opt_in:
        return None
    mobile = await _primary_mobile(session, m.person_id)
    if not mobile:
        return None
    return await sms.send_text(session, mobile, text, kind="club", marketing=marketing, person_id=m.person_id)


# ================================================================ enrollment (8.4)

def profile_complete(p) -> bool:
    return bool(p.first_name and p.last_name and p.birthday)


async def ensure_member(session, person, via: str = "auto", *, referral_code: str | None = None, segment: str | None = None) -> ClubMember | None:
    m = (await session.execute(select(ClubMember).where(ClubMember.person_id == person.id))).scalar_one_or_none()
    if m is not None:
        return m
    if not await _primary_mobile(session, person.id):
        return None                                           # masked marketplace buyers cannot join automatically
    program = await get_program(session)
    segment = segment or ("in_person" if via == "staff" else "online")
    low = family(await tiers(session, program), segment)[0]
    for _ in range(5):
        code = _code(6)
        if (await session.execute(select(ClubMember.id).where(ClubMember.referral_code == code))).first() is None:
            break
    m = ClubMember(person_id=person.id, member_no=await next_code(session, "club_member"), program_id=program.id, tier_id=low.id,
                   joined_via=via, referral_code=code, segment=segment)
    session.add(m)
    await session.flush()
    person.club_member_id = m.id
    if referral_code:
        await register_referral(session, m, referral_code)
    await award(session, m, "join", "join")
    if profile_complete(person):
        await award(session, m, "profile_complete", "profile_complete")
    await recompute(session, m)
    welcome = _setting(program, "welcome_messages", {}).get(segment)
    await notify(session, m, _fill(welcome, m, person) if welcome else f"به باشگاه مشتریان فرازهنر خوش آمدید! شماره عضویت شما {m.member_no} است.")
    emit(session, "club.joined", "people", person.id, {"member_id": str(m.id), "via": via})
    return m


async def award(session, m: ClubMember, trigger: str, source_id: str, *, points: int | None = None, note: str | None = None, created_by=None) -> int:
    """Immediately-available bonus points for an action rule (idempotent by source). Returns the points booked."""
    program = await session.get(ClubProgram, m.program_id)
    rules = await rules_for(session, trigger)
    rule = next((r for r in rules if _rule_ok(r, {"tier": str(m.tier_id)})), None)
    pts = points if points is not None else (rule.points_fixed if rule and rule.points_fixed else 0)
    if pts <= 0:
        return 0
    if rule and rule.max_per_member:
        done = (await session.execute(select(func.count()).select_from(PointsLedger).where(PointsLedger.member_id == m.id, PointsLedger.rule_id == rule.id))).scalar_one()
        if done >= rule.max_per_member:
            return 0
    now = utcnow()
    row = await add_ledger(session, m, type="bonus", points=pts, status="available", source_type="action", source_id=f"{trigger}:{source_id}",
                           available_at=now, expires_at=add_months(now, program.expiry_months), remaining=pts, rule_id=rule.id if rule else None,
                           note=note or (rule.name if rule else trigger), created_by=created_by)
    if row is None:
        return 0
    await _repay_debt(session, m, row)
    await recompute(session, m)
    m.last_activity_at = now
    return pts


def _rule_ok(rule: EarnRule, ctx: dict) -> bool:
    c = rule.conditions or {}
    if c.get("channels") and ctx.get("channel") not in c["channels"]:
        return False
    if c.get("min_amount") and ctx.get("amount", 0) < c["min_amount"]:
        return False
    if c.get("tiers") and ctx.get("tier") not in [str(x) for x in c["tiers"]]:
        return False
    if c.get("product_group_ids") and not (set(map(str, c["product_group_ids"])) & set(ctx.get("groups", []))):
        return False
    now = ctx.get("now") or utcnow()
    if c.get("from") and now < datetime.fromisoformat(c["from"]).replace(tzinfo=timezone.utc):
        return False
    if c.get("to") and now > datetime.fromisoformat(c["to"]).replace(tzinfo=timezone.utc):
        return False
    return True


# ================================================================ earning (8.5)

def channel_of(item, pipeline_name: str | None) -> str:
    if pipeline_name and "حضوری" in pipeline_name:
        return "in_person"
    if pipeline_name and "سازمانی" in pipeline_name:
        return "b2b"
    ref = (item.external_ref or "")
    if ":" in ref:
        pre = ref.split(":")[0]
        for k, v in CHANNEL_BY_PREFIX.items():
            if pre.startswith(k):
                return v
    return "website"


def segment_of_channel(channel: str) -> str:
    return channel if channel in ("b2b", "in_person") else "online"


async def net_amount(session, item) -> tuple[int, list[str]]:
    """Lines net of discounts (no shipping, no tax); falls back to the deal amount. Also returns the product-group ids."""
    from app.modules.billing.models import Product
    from app.modules.pipelines.models import DealLine
    lines = (await session.execute(select(DealLine).where(DealLine.item_id == item.id))).scalars().all()
    if not lines:
        return int(item.amount or 0), []
    total, groups = 0, set()
    for ln in lines:
        gross = float(ln.qty) * ln.unit_price
        disc = float(ln.discount_value) if ln.discount_type == "amount" else gross * float(ln.discount_value) / 100
        total += max(int(gross - disc), 0)
        if ln.product_id:
            g = (await session.execute(select(Product.group_id).where(Product.id == ln.product_id))).scalar_one_or_none()
            if g:
                groups.add(str(g))
    return total, sorted(groups)


async def paid_total(session, item_id) -> int:
    from app.modules.billing.models import Payment
    return int((await session.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.item_id == item_id, Payment.status == "paid"))).scalar_one())


async def delivery_date(session, item) -> datetime:
    from app.modules.sync.models import Shipment
    d = (await session.execute(select(Shipment.delivered_at).where(Shipment.item_id == item.id))).scalar_one_or_none()
    return d or item.won_at or utcnow()


async def on_deal_won(session, item) -> PointsLedger | None:
    from app.modules.pipelines.models import Pipeline
    if item.kind != "deal" or item.status != "won" or not item.person_id:
        return None
    from app.modules.people.models import Person
    person = await session.get(Person, item.person_id)
    if person is None or getattr(person, "system_key", None):
        return None
    program = await get_program(session)
    if not program.active:
        return None
    pl = await session.get(Pipeline, item.pipeline_id)
    channel = channel_of(item, pl.name if pl else None)
    if channel not in (program.channels_enabled or []):
        return None
    net, groups = await net_amount(session, item)
    paid = await paid_total(session, item.id)
    if net <= 0 or paid < net * 0.99:                     # unpaid deals earn when the payment event arrives
        return None
    m = await ensure_member(session, person, via="auto", segment=segment_of_channel(channel))
    if m is None or m.status != "active":
        return None
    m = await lock_member(session, m.id)
    cap = (program.settings or {}).get("b2b_cap_rials") if channel == "b2b" else None
    base = min(net, cap) if cap else net
    tier = await session.get(ClubTier, m.tier_id)
    pts = base // program.earn_rate
    mult = float(tier.multiplier)
    ctx = {"channel": channel, "amount": base, "tier": str(m.tier_id), "groups": groups, "now": item.won_at}
    extra = 0
    for r in await rules_for(session, "purchase"):
        if _rule_ok(r, ctx):
            if r.multiplier:
                mult = max(mult, float(r.multiplier))
            if r.points_fixed:
                extra += r.points_fixed
    prior = (await session.execute(select(func.count()).select_from(PointsLedger).where(
        PointsLedger.member_id == m.id, PointsLedger.type == "earn", PointsLedger.status != "cancelled"))).scalar_one()
    if prior == 0:
        fp = next(iter(await rules_for(session, "first_purchase")), None)
        mult *= float(fp.multiplier) if fp and fp.multiplier else 2
    elif prior == 1 and m.segment == "online":
        mult *= float(_setting(program, "second_purchase_multiplier", 1))
    total = int(pts * mult) + extra
    if total <= 0:
        return None
    won_key = f"{item.id}:{(item.won_at or utcnow()).isoformat()}"
    avail = (await delivery_date(session, item)) + timedelta(days=0 if channel == "in_person" else program.pending_days)
    row = await add_ledger(session, m, type="earn", points=total, status="pending", available_at=avail, source_type="deal", source_id=won_key,
                           note=f"خرید {item.title}")
    if row is None:
        return None
    m.last_activity_at = utcnow()
    await recompute(session, m)
    await qualify_referral_if_any(session, m, item)
    await update_spend_and_tier(session, m)
    await after_purchase(session, m, item, channel)
    emit(session, "club.points_earned", "people", m.person_id, {"points": total, "deal_id": str(item.id)})
    return row


async def won_in_person(session, person_id) -> int:
    from app.modules.pipelines.models import Pipeline, PipelineItem
    return int((await session.execute(select(func.count()).select_from(PipelineItem).join(Pipeline, Pipeline.id == PipelineItem.pipeline_id).where(
        PipelineItem.person_id == person_id, PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.deleted_at.is_(None),
        Pipeline.name.contains("حضوری")))).scalar_one())


async def after_purchase(session, m: ClubMember, item, channel: str):
    """Per-segment follow-up of a booked purchase (runs once: only when the ledger row is new)."""
    program = await get_program(session)
    if channel == "website" and m.segment == "online" and _setting(program, "online_next_percent", 0):
        days = int(_setting(program, "online_next_days", 7))
        c = await issue_coupon(session, kind="percent", value=int(program.settings["online_next_percent"]), member=m, valid_days=days,
                               created_from="online_thanks", channels=["website"])
        await notify(session, m, f"از خرید شما سپاسگزاریم! کد تخفیف خرید بعدی: {c.code} ({days} روز اعتبار)")
    if channel == "in_person" and _setting(program, "milestones"):
        n = await won_in_person(session, m.person_id)
        hit = next((x for x in program.settings["milestones"] if x["orders"] == n), None)
        if hit:
            await notify(session, m, f"تبریک! با خرید {n}‌ام حضوری، {hit['reward']} هدیه‌ی شماست.")
            emit(session, "club.milestone", "people", m.person_id, {"orders": n, "reward": hit["reward"]})
    if channel == "b2b" and _setting(program, "b2b_follow_up_days") is not None and item.owner_id:
        from app.modules.activities import service as acts
        from app.modules.activities.models import ActivityType
        types = (await session.execute(select(ActivityType))).scalars().all()
        t = next((x for x in types if "تماس" in x.name), types[0] if types else None)
        if t is not None:
            await acts.create_activity(session, type_id=t.id, owner_id=item.owner_id, person_id=m.person_id, item_id=item.id, source="club",
                                       due_date=jalali.tehran_today() + timedelta(days=int(program.settings["b2b_follow_up_days"])),
                                       title="تماس رضایت سازمانی", description=_setting(program, "b2b_call_script"))


async def preview_earn(session, item) -> dict | None:
    """Read-only estimate of the club points an open or won deal will earn, for the deal detail page."""
    from app.modules.pipelines.models import Pipeline
    if item.kind != "deal" or not item.person_id:
        return None
    from app.modules.people.models import Person
    person = await session.get(Person, item.person_id)
    if person is None or getattr(person, "system_key", None):
        return None
    program = await get_program(session)
    if not program.active:
        return None
    pl = await session.get(Pipeline, item.pipeline_id)
    channel = channel_of(item, pl.name if pl else None)
    if channel not in (program.channels_enabled or []):
        return None
    net, groups = await net_amount(session, item)
    if net <= 0:
        return None
    m = (await session.execute(select(ClubMember).where(ClubMember.person_id == person.id))).scalar_one_or_none()
    tier = await session.get(ClubTier, m.tier_id) if m else next(iter(family(await tiers(session, program), segment_of_channel(channel))), None)
    if tier is None:
        return None
    cap = (program.settings or {}).get("b2b_cap_rials") if channel == "b2b" else None
    base = min(net, cap) if cap else net
    mult = float(tier.multiplier)
    ctx = {"channel": channel, "amount": base, "tier": str(tier.id), "groups": groups, "now": utcnow()}
    extra = 0
    for r in await rules_for(session, "purchase"):
        if _rule_ok(r, ctx):
            if r.multiplier:
                mult = max(mult, float(r.multiplier))
            if r.points_fixed:
                extra += r.points_fixed
    prior = (await session.execute(select(func.count()).select_from(PointsLedger).where(
        PointsLedger.member_id == m.id, PointsLedger.type == "earn", PointsLedger.status != "cancelled"))).scalar_one() if m else 0
    first_purchase = prior == 0
    if first_purchase:
        fp = next(iter(await rules_for(session, "first_purchase")), None)
        mult *= float(fp.multiplier) if fp and fp.multiplier else 2
    elif prior == 1 and (m.segment if m else segment_of_channel(channel)) == "online":
        mult *= float(_setting(program, "second_purchase_multiplier", 1))
    pts = base // program.earn_rate
    total = int(pts * mult) + extra
    return {"is_member": m is not None, "tier_name": tier.name, "tier_color": tier.color, "points": max(total, 0),
            "first_purchase_bonus": first_purchase, "channel_eligible": True}


async def on_deal_reversed(session, item):
    """Won deal reopened (or returned): pending points are cancelled; available ones are deducted FIFO-style, any part
    already spent becomes a debt repaid by future earnings."""
    rows = (await session.execute(select(PointsLedger).where(PointsLedger.source_type == "deal", PointsLedger.source_id.like(f"{item.id}:%"),
                                                             PointsLedger.type == "earn", PointsLedger.status.in_(("pending", "available"))))).scalars().all()
    for row in rows:
        m = await lock_member(session, row.member_id)
        if row.status == "pending":
            row.status, row.remaining = "cancelled", 0
            await add_ledger(session, m, type="reverse", points=-row.points, status="cancelled", source_type="deal", source_id=row.source_id, note="برگشت خرید")
        else:
            consumed = row.points - row.remaining
            row.status, row.remaining = "cancelled", 0
            await add_ledger(session, m, type="reverse", points=-row.points, status="available" if consumed > 0 else "cancelled", source_type="deal",
                             source_id=row.source_id, remaining=-consumed, available_at=utcnow(), note="برگشت خرید")
        await recompute(session, m)
        await update_spend_and_tier(session, m)
    await reject_referral_for_deal(session, item)


# ================================================================ release / expiry jobs (8.5, 8.7)

async def release_pending(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    program = await get_program(session)
    rows = (await session.execute(select(PointsLedger).where(PointsLedger.status == "pending", PointsLedger.available_at <= now)
                                  .order_by(PointsLedger.member_id, PointsLedger.available_at))).scalars().all()
    per_member: dict = {}
    for row in rows:
        m = await lock_member(session, row.member_id)
        await _make_available(session, m, row, row.available_at, program)
        per_member[m.id] = per_member.get(m.id, 0) + row.points
    for mid, pts in per_member.items():
        m = await session.get(ClubMember, mid)
        await recompute(session, m)
        await notify(session, m, f"{pts} امتیاز شما قابل استفاده شد. موجودی: {m.points_available} امتیاز")
    await reward_referrals(session, now)
    return len(rows)


async def expire_points(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    rows = (await session.execute(select(PointsLedger).where(PointsLedger.status == "available", PointsLedger.remaining > 0,
                                                             PointsLedger.expires_at <= now, PointsLedger.type.in_(POSITIVE)))).scalars().all()
    for row in rows:
        m = await lock_member(session, row.member_id)
        left = row.remaining
        row.remaining, row.status = 0, "expired"
        await add_ledger(session, m, type="expire", points=-left, status="consumed", source_type="expiry", source_id=str(row.id), note="انقضای امتیاز")
        await recompute(session, m)
        n += 1
    return n


async def expiry_reminders(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    sent = 0
    for days in (7, 30):
        rows = (await session.execute(select(PointsLedger).where(
            PointsLedger.status == "available", PointsLedger.remaining > 0, PointsLedger.expires_at <= now + timedelta(days=days),
            PointsLedger.expires_at > now, or_(PointsLedger.expiry_warned == 0, and_(PointsLedger.expiry_warned > days, True))))).scalars().all()
        per: dict = {}
        for r in rows:
            if r.expiry_warned and r.expiry_warned <= days:
                continue
            per.setdefault(r.member_id, []).append(r)
        for mid, rs in per.items():
            m = await session.get(ClubMember, mid)
            total, when = sum(r.remaining for r in rs), min(r.expires_at for r in rs)
            emit(session, "club.points_expiring", "people", m.person_id, {"points": total, "days": days})
            await notify(session, m, f"{total} امتیاز شما در تاریخ {jalali.format_jalali_date(when.date())} منقضی می‌شود.")
            for r in rs:
                r.expiry_warned = days
            sent += 1
    return sent


# ================================================================ redemption (8.6) and wallet

async def issue_redeem_otp(session, m: ClubMember) -> str:
    mobile = await _primary_mobile(session, m.person_id)
    if not mobile:
        raise Conflict("شماره موبایل مشتری ثبت نیست")
    return await send_otp(session, mobile, "redeem")


def _hash(code: str, mobile: str) -> str:
    return hashlib.sha256(f"{code}:{mobile}:{get_settings().jwt_secret}".encode()).hexdigest()


async def send_otp(session, mobile: str, purpose: str) -> str:
    mobile = normalize_phone(mobile)
    recent = (await session.execute(select(ClubOtp).where(ClubOtp.mobile == mobile, ClubOtp.purpose == purpose).order_by(ClubOtp.created_at.desc()).limit(1))).scalar_one_or_none()
    if recent and utcnow() - recent.created_at < OTP_COOLDOWN:
        raise Conflict("کد تازه‌ای همین چند لحظه پیش ارسال شد؛ کمی صبر کنید")
    code = f"{secrets.randbelow(900000) + 100000}"
    session.add(ClubOtp(mobile=mobile, purpose=purpose, code_hash=_hash(code, mobile), expires_at=utcnow() + OTP_TTL))
    await session.flush()
    from app.modules.sms import service as sms
    await sms.send_text(session, mobile, f"کد تأیید باشگاه فرازهنر: {code}", kind="otp", priority=10)
    return code


async def verify_otp(session, mobile: str, code: str, purpose: str):
    mobile = normalize_phone(mobile)
    otp = (await session.execute(select(ClubOtp).where(ClubOtp.mobile == mobile, ClubOtp.purpose == purpose, ClubOtp.used.is_(False))
                                 .order_by(ClubOtp.created_at.desc()).limit(1))).scalar_one_or_none()
    if otp is None or otp.expires_at < utcnow():
        raise Conflict("کد منقضی شده است؛ کد تازه بگیرید")
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        raise Conflict("تعداد تلاش‌ها زیاد بود؛ کد تازه بگیرید")
    otp.attempts += 1
    if not secrets.compare_digest(otp.code_hash, _hash(str(code).strip(), mobile)):
        await session.flush()
        raise Conflict("کد وارد‌شده درست نیست")
    otp.used = True
    await session.flush()


async def redeem(session, member_id, points: int, kind: str, *, order_total: int | None = None, staff: bool = False, otp: str | None = None,
                 ref: str | None = None, created_by=None):
    """kind: coupon | wallet | discount (in-person, applied to the order now). One transaction, member row locked."""
    m = await lock_member(session, member_id)
    program = await session.get(ClubProgram, m.program_id)
    await recompute(session, m)
    if points < program.min_redeem_points:
        raise Conflict(f"حداقل امتیاز برای استفاده {program.min_redeem_points} است")
    if points > m.points_available:
        raise Conflict("امتیاز قابل استفاده کافی نیست")
    value = points * program.point_value_rials
    if order_total is not None and value > order_total * program.max_redeem_percent / 100:
        raise Conflict(f"حداکثر {program.max_redeem_percent}٪ مبلغ سفارش را می‌توان با امتیاز پرداخت کرد")
    if staff:
        mobile = await _primary_mobile(session, m.person_id)
        if not otp or not mobile:
            raise Conflict("کد تأیید مشتری لازم است")
        await verify_otp(session, mobile, otp, "redeem")
    left = points
    rows = (await session.execute(select(PointsLedger).where(PointsLedger.member_id == m.id, PointsLedger.status == "available", PointsLedger.remaining > 0)
                                  .order_by(PointsLedger.expires_at, PointsLedger.created_at).with_for_update())).scalars().all()
    for row in rows:
        take = min(row.remaining, left)
        row.remaining -= take
        left -= take
        if row.remaining == 0:
            row.status = "consumed"
        if left == 0:
            break
    import uuid
    rid = ref or str(uuid.uuid4())
    await add_ledger(session, m, type="redeem", points=-points, status="consumed", source_type="redeem", source_id=rid, note=f"استفاده: {kind}", created_by=created_by)
    out = None
    if kind == "coupon":
        out = await issue_coupon(session, kind="amount", value=value, member=m, valid_days=30, created_from="redeem")
    elif kind == "wallet":
        out = await wallet_add(session, m, value, "credit_from_points", ref=rid, created_by=created_by)
    else:
        out = {"discount_rials": value}
    m.last_activity_at = utcnow()
    await recompute(session, m)
    return out


async def adjust_points(session, member_id, points: int, reason: str, user=None) -> PointsLedger:
    from app.core.visibility import can
    if not (reason or "").strip():
        raise Conflict("دلیل اصلاح امتیاز الزامی است")
    program = await get_program(session)
    thr = (program.settings or {}).get("approval_threshold") or 0
    if thr and abs(points) > thr and user is not None and not can(user, "club.manage"):
        raise Conflict("اصلاح بیش از سقف مجاز نیاز به تأیید مدیر باشگاه دارد")
    m = await lock_member(session, member_id)
    import uuid
    uid = getattr(user, "id", None)
    if points > 0:
        now = utcnow()
        row = await add_ledger(session, m, type="adjust", points=points, status="available", source_type="staff", source_id=str(uuid.uuid4()), available_at=now,
                               expires_at=add_months(now, program.expiry_months), remaining=points, note=reason, created_by=uid)
        await _repay_debt(session, m, row)
    else:
        await recompute(session, m)
        if -points > m.points_available:
            raise Conflict("امتیاز قابل کسر کافی نیست")
        left = -points
        for row in (await session.execute(select(PointsLedger).where(PointsLedger.member_id == m.id, PointsLedger.status == "available", PointsLedger.remaining > 0)
                                          .order_by(PointsLedger.expires_at, PointsLedger.created_at))).scalars():
            take = min(row.remaining, left)
            row.remaining -= take
            left -= take
            if row.remaining == 0:
                row.status = "consumed"
            if left == 0:
                break
        row = await add_ledger(session, m, type="adjust", points=points, status="consumed", source_type="staff", source_id=str(uuid.uuid4()), note=reason, created_by=uid)
    await recompute(session, m)
    return row


async def wallet_add(session, m, amount: int, type_: str, *, ref=None, created_by=None, expires_at=None) -> WalletLedger:
    row = WalletLedger(member_id=m.id, amount_rials=amount, type=type_, ref=ref, created_by=created_by, expires_at=expires_at)
    session.add(row)
    await session.flush()
    await recompute(session, m)
    return row


async def wallet_spend(session, member_id, amount: int, ref: str | None = None) -> WalletLedger:
    m = await lock_member(session, member_id)
    await recompute(session, m)
    if amount <= 0 or amount > m.wallet_balance:
        raise Conflict("موجودی کیف پول کافی نیست")
    return await wallet_add(session, m, -amount, "spend", ref=ref)


# ================================================================ tiers (8.8)

async def update_spend_and_tier(session, m: ClubMember, today: date | None = None, *, quiet: bool = False):
    """Refreshes 12-month spend and order count, the segment (unless set by hand) and the tier."""
    from app.modules.pipelines.models import Pipeline, PipelineItem
    today = today or jalali.tehran_today()
    since = datetime.combine(today - timedelta(days=365), datetime.min.time(), tzinfo=timezone.utc)
    won = (await session.execute(select(PipelineItem, Pipeline.name).join(Pipeline, Pipeline.id == PipelineItem.pipeline_id).where(
        PipelineItem.person_id == m.person_id, PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.deleted_at.is_(None))
        .order_by(PipelineItem.won_at.desc()))).all()
    recent = [d for d, _ in won if d.won_at and d.won_at >= since]
    m.spend_12m = sum([(await net_amount(session, d))[0] for d in recent])
    m.orders_12m = len(recent)
    if not m.segment_manual and won:
        segs = [segment_of_channel(channel_of(d, name)) for d, name in won]
        m.segment = "b2b" if "b2b" in segs else segs[0]
    every = await tiers(session)
    ts = family(every, m.segment)
    target = max((t for t in ts if t.min_spend_rials <= m.spend_12m and t.min_orders <= m.orders_12m), key=lambda t: t.order, default=ts[0])
    cur = next(t for t in every if t.id == m.tier_id)
    if cur not in ts:                                       # moved between ladders: no lock, no "you dropped" message
        m.tier_id, m.tier_locked_until = target.id, None
    elif target.order > cur.order:
        m.tier_id, m.tier_locked_until = target.id, today + timedelta(days=365)
        if not quiet:
            await notify(session, m, f"تبریک! سطح شما در باشگاه به «{target.name}» ارتقا یافت.")
            emit(session, "club.tier_changed", "people", m.person_id, {"tier": target.name, "direction": "up"})
    elif target.order < cur.order and (m.tier_locked_until is None or today >= m.tier_locked_until):
        lower = next(t for t in reversed(ts) if t.order < cur.order)
        m.tier_id, m.tier_locked_until = lower.id, today + timedelta(days=90)
        if not quiet:
            await notify(session, m, f"سطح شما در باشگاه به «{lower.name}» تغییر کرد.")
            emit(session, "club.tier_changed", "people", m.person_id, {"tier": lower.name, "direction": "down"})
    await session.flush()


async def nightly_tiers(session, today: date | None = None) -> int:
    n = 0
    for m in (await session.execute(select(ClubMember).where(ClubMember.status == "active"))).scalars().all():
        await update_spend_and_tier(session, m, today)
        n += 1
    return n


# ================================================================ coupons (8.9)

async def issue_coupon(session, *, kind: str = "percent", value: int = 0, member: ClubMember | None = None, valid_days: int = 30, min_order: int = 0,
                       max_discount: int | None = None, channels: list | None = None, product_group_ids: list | None = None, created_from: str = "staff",
                       campaign_id=None, usage_limit: int = 1, push_woo: bool = True) -> Coupon:
    if kind not in ("percent", "amount", "free_shipping", "gift_product"):
        raise Conflict("نوع کد تخفیف نامعتبر است")
    if kind == "percent" and not (0 < value <= 100):
        raise Conflict("درصد تخفیف باید بین ۱ تا ۱۰۰ باشد")
    code = None
    for _ in range(8):
        cand = f"FH-{_code(4)}-{_code(4)}"
        if (await session.execute(select(Coupon.id).where(Coupon.code == cand))).first() is None:
            code = cand
            break
    if code is None:
        raise Conflict("ساخت کد یکتا ممکن نشد")
    c = Coupon(code=code, kind=kind, value=value, min_order_rials=min_order, max_discount_rials=max_discount, member_id=member.id if member else None,
               campaign_id=campaign_id, channels=channels, product_group_ids=product_group_ids, starts_at=utcnow(),
               expires_at=utcnow() + timedelta(days=valid_days), usage_limit=usage_limit, created_from=created_from)
    session.add(c)
    await session.flush()
    emit(session, "club.coupon_issued", "coupons", c.id, {"code": c.code, "kind": kind, "member_id": str(member.id) if member else None})
    if push_woo and (channels is None or "website" in channels):
        await push_coupon_to_woo(session, c)
    return c


async def validate_coupon(session, code: str, *, order_total: int, channel: str, member_id=None, product_group_ids: list | None = None,
                          shipping: int = 0, now: datetime | None = None) -> dict:
    """Shared by the CRM, the in-person screen and the website. Never raises: {valid, discount, reason}."""
    now = now or utcnow()
    c = (await session.execute(select(Coupon).where(Coupon.code == (code or "").strip().upper()))).scalar_one_or_none()

    def bad(r):
        return {"valid": False, "discount": 0, "reason": r}
    if c is None or c.status == "cancelled":
        return bad("کد تخفیف پیدا نشد")
    if c.status == "used" or c.used_count >= c.usage_limit:
        return bad("این کد قبلاً استفاده شده است")
    if (c.starts_at and now < c.starts_at) or (c.expires_at and now > c.expires_at) or c.status == "expired":
        return bad("این کد منقضی شده است")
    if c.member_id and str(c.member_id) != str(member_id):
        return bad("این کد متعلق به مشتری دیگری است")
    if c.channels and channel not in c.channels:
        return bad("این کد برای این کانال فروش معتبر نیست")
    if order_total < c.min_order_rials:
        return bad(f"حداقل مبلغ سفارش برای این کد {c.min_order_rials:,} ریال است")
    if c.product_group_ids and not (set(map(str, c.product_group_ids)) & set(map(str, product_group_ids or []))):
        return bad("این کد برای محصولات این سفارش معتبر نیست")
    if c.kind == "percent":
        d = order_total * c.value // 100
    elif c.kind == "amount":
        d = min(c.value, order_total)
    elif c.kind == "free_shipping":
        d = shipping
    else:
        d = 0
    if c.max_discount_rials:
        d = min(d, c.max_discount_rials)
    return {"valid": True, "discount": int(d), "reason": None, "kind": c.kind, "coupon_id": str(c.id)}


async def use_coupon(session, code: str, *, deal_id=None, order_ref=None, channel=None, discount=0, member_id=None) -> CouponRedemption | None:
    c = (await session.execute(select(Coupon).where(Coupon.code == code.strip().upper()).with_for_update())).scalar_one_or_none()
    if c is None:
        return None
    if order_ref and (await session.execute(select(CouponRedemption.id).where(CouponRedemption.coupon_id == c.id, CouponRedemption.order_ref == order_ref))).first():
        return None                                       # idempotent for the same synced order
    c.used_count += 1
    if c.used_count >= c.usage_limit:
        c.status = "used"
    r = CouponRedemption(coupon_id=c.id, member_id=member_id or c.member_id, deal_id=deal_id, order_ref=order_ref, channel=channel, discount_rials=discount)
    session.add(r)
    await session.flush()
    return r


async def push_coupon_to_woo(session, c: Coupon) -> bool:
    from app.modules.sync import service as sync
    from app.modules.sync.models import SyncSource
    from app.modules.people.models import Person
    src = (await session.execute(select(SyncSource).where(SyncSource.key == "woo"))).scalar_one_or_none()
    cfg = sync.get_config(src) if src else {}
    if not cfg.get("base_url") or not cfg.get("consumer_key"):
        return False
    body = {"code": c.code.lower(), "discount_type": {"percent": "percent", "amount": "fixed_cart"}.get(c.kind, "fixed_cart"), "amount": str(c.value // (1 if c.kind == "percent" else 10)),
            "usage_limit": c.usage_limit, "minimum_amount": str(c.min_order_rials // 10) if c.min_order_rials else "",
            "date_expires": c.expires_at.isoformat() if c.expires_at else None, "free_shipping": c.kind == "free_shipping"}
    if c.member_id:
        m = await session.get(ClubMember, c.member_id)
        email = (await session.execute(select(Person.id).where(Person.id == m.person_id))).first()    # emails live in contact rows; restriction added when known
    post = WOO_POST or _default_post
    try:
        status, data = await post(f"{cfg['base_url'].rstrip('/')}/wp-json/wc/v3/coupons", (cfg["consumer_key"], cfg.get("consumer_secret", "")), body)
    except Exception as e:                                    # noqa: BLE001
        log.warning("woo coupon push failed: %s", type(e).__name__)
        return False
    if status in (200, 201) and isinstance(data, dict) and data.get("id"):
        c.woo_coupon_id = str(data["id"])
        return True
    return False


async def _default_post(url, auth, body):
    import httpx
    async with httpx.AsyncClient(timeout=20) as cl:
        r = await cl.post(url, auth=auth, json=body)
    return r.status_code, r.json() if r.content else None


async def retry_woo_pushes(session) -> int:
    n = 0
    for c in (await session.execute(select(Coupon).where(Coupon.woo_coupon_id.is_(None), Coupon.status == "active", Coupon.expires_at > utcnow()))).scalars().all():
        if c.channels is None or "website" in (c.channels or []):
            n += 1 if await push_coupon_to_woo(session, c) else 0
    return n


# ================================================================ referrals (8.10)

async def register_referral(session, referee_member_or_none, code: str, person=None) -> Referral | None:
    """Called when a new person arrives with a referral code (enrollment, in-person screen, checkout)."""
    ref_m = (await session.execute(select(ClubMember).where(ClubMember.referral_code == (code or "").strip().upper()))).scalar_one_or_none()
    person_id = person.id if person is not None else referee_member_or_none.person_id
    if ref_m is None or ref_m.person_id == person_id:
        return None
    ex = (await session.execute(select(Referral).where(Referral.referee_person_id == person_id))).scalar_one_or_none()
    if ex:
        return ex
    r = Referral(referrer_member_id=ref_m.id, referee_person_id=person_id, code_used=ref_m.referral_code, status="pending")
    session.add(r)
    if referee_member_or_none is not None:
        referee_member_or_none.referred_by_member_id = ref_m.id
    await session.flush()
    return r


async def qualify_referral_if_any(session, m: ClubMember, item):
    from app.modules.pipelines.models import PipelineItem
    from app.modules.people.models import ContactPhone
    r = (await session.execute(select(Referral).where(Referral.referee_person_id == m.person_id, Referral.status == "pending"))).scalar_one_or_none()
    if r is None:
        return
    referrer = await session.get(ClubMember, r.referrer_member_id)
    program = await get_program(session)

    async def reject(reason):
        r.status, r.reason = "rejected", reason
    prev = (await session.execute(select(func.count()).select_from(PipelineItem).where(
        PipelineItem.person_id == m.person_id, PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.id != item.id,
        PipelineItem.won_at < (item.won_at or utcnow())))).scalar_one()
    if prev:
        return await reject("معرفی‌شده قبلاً سفارش داشته است")
    a = set((await session.execute(select(ContactPhone.number_norm).where(ContactPhone.owner_id == m.person_id))).scalars())
    b = set((await session.execute(select(ContactPhone.number_norm).where(ContactPhone.owner_id == referrer.person_id))).scalars())
    if a & b:
        return await reject("شماره موبایل معرف و معرفی‌شده یکی است")
    month_start = utcnow() - timedelta(days=30)
    limit = (program.settings or {}).get("referral_monthly_limit") or 10
    cnt = (await session.execute(select(func.count()).select_from(Referral).where(Referral.referrer_member_id == referrer.id,
                                                                                 Referral.status.in_(("qualified", "rewarded")), Referral.created_at >= month_start))).scalar_one()
    if cnt >= limit:
        return await reject("سقف ماهانهٔ معرفی برای این عضو پر شده است")
    r.status, r.qualified_deal_id = "qualified", item.id
    r.reward_at = (await delivery_date(session, item)) + timedelta(days=program.pending_days)
    m.referred_by_member_id = referrer.id


async def reward_referrals(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    for r in (await session.execute(select(Referral).where(Referral.status == "qualified", Referral.reward_at <= now))).scalars().all():
        referrer = await lock_member(session, r.referrer_member_id)
        referee = (await session.execute(select(ClubMember).where(ClubMember.person_id == r.referee_person_id))).scalar_one_or_none()
        a = await award(session, referrer, "referral_referrer", str(r.id), note="پاداش معرفی دوست")
        if referee is not None:
            await award(session, referee, "referral_referee", str(r.id), note="پاداش عضویت با کد معرف")
            await notify(session, referee, "امتیاز معرفی به حساب شما اضافه شد.")
        await notify(session, referrer, "دوست شما اولین خرید خود را انجام داد؛ امتیاز معرفی به حساب شما اضافه شد.")
        r.status = "rewarded"
        n += 1
    return n


async def reject_referral_for_deal(session, item):
    r = (await session.execute(select(Referral).where(Referral.qualified_deal_id == item.id, Referral.status == "qualified"))).scalar_one_or_none()
    if r:
        r.status, r.reason = "rejected", "خرید برگشت خورد"


async def override_referral(session, referral: Referral, approve: bool, reason: str):
    if not (reason or "").strip():
        raise Conflict("دلیل الزامی است")
    if approve:
        referral.status, referral.reason, referral.reward_at = "qualified", f"تأیید دستی: {reason}", utcnow()
    else:
        referral.status, referral.reason = "rejected", f"رد دستی: {reason}"
    await session.flush()
    return referral


# ================================================================ nightly birthday + campaigns (8.9, 8.11)

def _jalali_md(d: date):
    j = jalali.to_jalali(d)
    return j.month, j.day


async def birthday_job(session, today: date | None = None) -> int:
    from app.modules.people.models import Person
    today = today or jalali.tehran_today()
    target = today + timedelta(days=int(_setting(await get_program(session), "birthday_days_before", 7)))
    tm = _jalali_md(target)
    n = 0
    members = (await session.execute(select(ClubMember, Person).join(Person, Person.id == ClubMember.person_id)
                                     .where(ClubMember.status == "active", Person.birthday.is_not(None), Person.deleted_at.is_(None)))).all()
    for m, p in members:
        if _jalali_md(p.birthday) != tm:
            continue
        year = jalali.to_jalali(target).year
        done = (await session.execute(select(Coupon.id).where(Coupon.member_id == m.id, Coupon.created_from == "birthday", Coupon.created_at >= utcnow() - timedelta(days=300)))).first()
        if done:
            continue
        c = await issue_coupon(session, kind="percent", value=10, member=m, valid_days=30, created_from="birthday")
        await award(session, m, "birthday", str(year))
        await notify(session, m, f"{person_name(p)} عزیز، تولدتان مبارک! کد تخفیف ۱۰٪ شما: {c.code} (۳۰ روز اعتبار)", marketing=True)
        n += 1
    return n


def _render(text: str, m: ClubMember, person, tier: ClubTier, coupon: Coupon | None) -> str:
    return (text.replace("{{person.first_name}}", person_name(person)).replace("{{club.points}}", str(m.points_available))
            .replace("{{club.tier}}", tier.name).replace("{{coupon.code}}", coupon.code if coupon else ""))


def recent_buyers(days: int):
    from app.modules.pipelines.models import PipelineItem
    return select(PipelineItem.person_id).where(PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.deleted_at.is_(None),
                                                PipelineItem.person_id.is_not(None), PipelineItem.won_at >= utcnow() - timedelta(days=days))


async def campaign_audience(session, c: ClubCampaign) -> list[tuple[ClubMember, object]]:
    from app.modules.people.models import Person
    from app.shared import filter_engine as fe
    a = c.audience or {}
    stmt = select(ClubMember, Person).join(Person, Person.id == ClubMember.person_id).where(ClubMember.status == "active", Person.deleted_at.is_(None))
    if a.get("tier_ids"):
        stmt = stmt.where(ClubMember.tier_id.in_(a["tier_ids"]))
    if a.get("rfm_segments"):
        stmt = stmt.where(Person.rfm_segment.in_(a["rfm_segments"]))
    if a.get("segments"):
        stmt = stmt.where(ClubMember.segment.in_(a["segments"]))
    if a.get("min_orders"):
        stmt = stmt.where(ClubMember.orders_12m >= int(a["min_orders"]))
    if a.get("min_points"):
        stmt = stmt.where(ClubMember.points_available >= int(a["min_points"]))
    if a.get("inactive_days"):
        stmt = stmt.where(ClubMember.person_id.not_in(recent_buyers(int(a["inactive_days"]))))
    rows = (await session.execute(stmt)).all()
    if a.get("filter"):
        ids = {x for x in (await session.execute(fe.apply_filter(select(Person.id), a["filter"], "person"))).scalars()}
        rows = [r for r in rows if r[1].id in ids]
    if a.get("near_next_tier_percent"):
        ts = await tiers(session)
        keep = []
        for m, p in rows:
            ladder = family(ts, m.segment)
            nxt = next((t for t in ladder if t.order == next(x.order for x in ts if x.id == m.tier_id) + 1), None)
            if nxt and nxt.min_spend_rials and m.spend_12m >= nxt.min_spend_rials * (1 - a["near_next_tier_percent"] / 100):
                keep.append((m, p))
        rows = keep
    return [(m, p) for m, p in rows]


async def run_campaign(session, c: ClubCampaign, now: datetime | None = None) -> dict:
    from app.modules.sms import service as sms
    now = now or utcnow()
    run_key = now.strftime("%Y%m%d%H%M")
    stats = dict(c.stats or {})
    sent = issued = 0
    ts = {t.id: t for t in await tiers(session)}
    for m, p in await campaign_audience(session, c):
        if not m.marketing_opt_in:
            continue
        coupon = None
        rw = c.reward or {}
        if rw.get("points"):
            await award(session, m, "custom_event", f"campaign:{c.id}:{run_key}", points=int(rw["points"]), note=c.name)
        if rw.get("coupon"):
            cp = rw["coupon"]
            coupon = await issue_coupon(session, kind=cp.get("kind", "percent"), value=int(cp.get("percent") or cp.get("value") or 0), member=m,
                                        valid_days=int(cp.get("valid_days", 14)), min_order=int(cp.get("min_order", 0)), campaign_id=c.id, created_from="campaign")
            issued += 1
        if rw.get("wallet_rials"):
            await wallet_add(session, m, int(rw["wallet_rials"]), "gift_card", ref=f"campaign:{c.id}:{run_key}")
        if c.message:
            text = _render(c.message, await recompute(session, m), p, ts[m.tier_id], coupon)
            mobile = await _primary_mobile(session, m.person_id)
            if mobile and await sms.send_text(session, mobile, text, kind="club", marketing=True, person_id=p.id):
                sent += 1
    stats["sent"], stats["coupons_issued"] = stats.get("sent", 0) + sent, stats.get("coupons_issued", 0) + issued
    c.stats, c.last_run_at = stats, now
    if (c.schedule or {}).get("mode", "once") == "once":
        c.status = "done"
    await session.flush()
    return {"sent": sent, "coupons": issued}


async def campaign_stats(session, c: ClubCampaign) -> dict:
    from app.modules.pipelines.models import PipelineItem
    reds = (await session.execute(select(CouponRedemption, Coupon).join(Coupon, Coupon.id == CouponRedemption.coupon_id).where(Coupon.campaign_id == c.id))).all()
    rev = 0
    for r, _ in reds:
        if r.deal_id:
            it = await session.get(PipelineItem, r.deal_id)
            rev += int(it.amount or 0) if it else 0
    return {**(c.stats or {}), "redeemed": len(reds), "revenue": rev}


def _yearly_due(sch: dict, last_run: datetime | None, now: datetime) -> bool:
    """Occasion campaigns (Nowruz, Yalda, teacher's day ...): {"mode": "yearly", "jmonth": m, "jday": d, "hour": h}.
    Due on that Jalali day (Tehran) from the given hour on, once per Jalali year; a missed day is not caught up."""
    from app.shared import jalali
    today = jalali.tehran_today(now)
    jd = jalali.to_jalali(today)
    if (jd.month, jd.day) != (int(sch.get("jmonth", 1)), int(sch.get("jday", 1))):
        return False
    if now.astimezone(jalali.TEHRAN).hour < int(sch.get("hour", 9)):
        return False
    return last_run is None or jalali.to_jalali(jalali.tehran_today(last_run)).year != jd.year


async def run_due_campaigns(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    for c in (await session.execute(select(ClubCampaign).where(ClubCampaign.status == "active"))).scalars().all():
        sch = c.schedule or {}
        due = False
        if sch.get("mode", "once") == "once":
            at = datetime.fromisoformat(sch["at"]) if sch.get("at") else now
            due = c.last_run_at is None and at <= now
        elif sch.get("mode") == "recurring":
            due = c.last_run_at is None or now - c.last_run_at >= timedelta(days=int(sch.get("every_days", 30)))
        elif sch.get("mode") == "yearly":
            due = _yearly_due(sch, c.last_run_at, now)
        if due:
            await run_campaign(session, c, now)
            n += 1
    return n


# ================================================================ in-person purchase (8.3.4)

async def in_person_purchase(session, *, mobile: str, first_name: str | None, last_name: str | None, birthday: date | None, lines: list[dict] | None,
                             amount: int | None, coupon_code: str | None = None, redeem_points: int = 0, otp: str | None = None,
                             referral_code: str | None = None, owner_id=None, user=None) -> dict:
    from app.modules.billing import service as bsv
    from app.modules.people import service as ps
    from app.modules.pipelines import service as pv
    from app.modules.pipelines.models import Pipeline
    mob = normalize_phone(mobile)
    person, _, _ = await ps.create_person(session, first_name=first_name, last_name=last_name, phones=[ps.PhoneIn(mob, "mobile", True, False)], source="in_person")
    if birthday and not person.birthday:
        person.birthday = birthday
    m = await ensure_member(session, person, via="staff", referral_code=referral_code, segment="in_person")
    total = sum(int(float(l.get("qty", 1))) * int(l["unit_price"]) - int(l.get("discount_value") or 0) for l in lines) if lines else int(amount or 0)
    if total <= 0:
        raise Conflict("مبلغ خرید را وارد کنید")
    discount = 0
    used_coupon = None
    if coupon_code:
        v = await validate_coupon(session, coupon_code, order_total=total, channel="in_person", member_id=m.id if m else None)
        if not v["valid"]:
            raise Conflict(v["reason"])
        discount, used_coupon = v["discount"], coupon_code
    pts_value = 0
    if redeem_points:
        if m is None:
            raise Conflict("مشتری عضو باشگاه نیست")
        out = await redeem(session, m.id, redeem_points, "discount", order_total=total - discount, staff=True, otp=otp)
        pts_value = out["discount_rials"]
    payable = total - discount - pts_value
    pl = (await session.execute(select(Pipeline).where(Pipeline.name == "باشگاه حضوری", Pipeline.kind == "deal"))).scalars().first()
    if pl is None:
        pl = await pv.save_pipeline(session, kind="deal", name="باشگاه حضوری", stages_in=[pv.StageIn(name="فروش حضوری", default_probability=100)])
    st = await pv.first_stage(session, pl.id)
    use_lines = lines or [{"title": "خرید حضوری", "qty": 1, "unit_price": total}]
    use_lines = [{"product_id": l.get("product_id"), "title": l.get("title") or "خرید حضوری", "qty": l.get("qty", 1), "unit_price": l["unit_price"],
                  "discount_type": "amount", "discount_value": l.get("discount_value", 0)} for l in use_lines]
    item, _ = await pv.create_item(session, kind="deal", title=f"خرید حضوری — {person.display_name}", pipeline_id=pl.id, stage_id=st.id, owner_id=owner_id or getattr(user, "id", None),
                                   user=user, person_id=person.id, lines=use_lines, amount=payable)
    # coupon / points discounts reduce what was paid, so earning is on the net paid amount
    item.amount = payable
    if discount + pts_value:
        from app.modules.pipelines.models import DealLine
        for ln in (await session.execute(select(DealLine).where(DealLine.item_id == item.id).order_by(DealLine.order))).scalars():
            ln.discount_type, ln.discount_value = "amount", float(ln.discount_value or 0) + (discount + pts_value if ln.order == 0 else 0)
            break
    p = await bsv.create_payment(session, item_id=item.id, amount=payable, method="pos", paid_now=True, note="خرید حضوری", user=None)
    await pv.mark_won(session, item, user=None, planned_action="cancel")
    if used_coupon:
        await use_coupon(session, used_coupon, deal_id=item.id, channel="in_person", discount=discount, member_id=m.id if m else None)
    await on_deal_won(session, item)
    thank = None
    if m is not None:
        s = (await get_program(session)).settings or {}
        thank = await issue_coupon(session, kind="percent", value=int(s.get("thank_you_percent", 5)), member=m, valid_days=int(s.get("thank_you_days", 10)),
                                   created_from="in_person_thanks", channels=["in_person", "website"])
        await notify(session, m, f"از خرید شما سپاسگزاریم! کد تخفیف {s.get('thank_you_percent', 5)}٪ برای خرید بعدی: {thank.code} ({s.get('thank_you_days', 10)} روز اعتبار)")
        await recompute(session, m)
    milestones = _setting(await get_program(session), "milestones", [])
    visits = await won_in_person(session, person.id)
    return {"deal_id": str(item.id), "payable": payable, "discount": discount, "points_discount": pts_value, "member_id": str(m.id) if m else None,
            "thank_you_coupon": thank.code if thank else None,
            "milestone": next((x["reward"] for x in milestones if x["orders"] == visits), None)}


# ================================================================ merge (8.12)

async def merge_hook(session, entity: str, survivor, loser):
    if entity != "person":
        return None
    lm = (await session.execute(select(ClubMember).where(ClubMember.person_id == loser.id))).scalar_one_or_none()
    if lm is None:
        return None
    sm = (await session.execute(select(ClubMember).where(ClubMember.person_id == survivor.id))).scalar_one_or_none()
    if sm is None:
        lm.person_id = survivor.id
        survivor.club_member_id = lm.id
        return {"club": 1}
    sm = await lock_member(session, sm.id)
    lm = await lock_member(session, lm.id)
    ts = {t.id: t for t in await tiers(session)}
    if ts[lm.tier_id].segment == ts[sm.tier_id].segment and ts[lm.tier_id].order > ts[sm.tier_id].order:
        sm.tier_id, sm.tier_locked_until = lm.tier_id, lm.tier_locked_until
    import uuid
    for row in (await session.execute(select(PointsLedger).where(PointsLedger.member_id == lm.id, PointsLedger.status.in_(("pending", "available"))))).scalars().all():
        amt = row.remaining if row.status == "available" else row.points
        if amt == 0:
            continue
        key = str(row.id)
        await add_ledger(session, sm, type="transfer_in", points=amt, status=row.status, source_type="merge", source_id=key, available_at=row.available_at,
                         expires_at=row.expires_at, remaining=amt if row.status == "available" else 0, note="ادغام حساب باشگاه")
        await add_ledger(session, lm, type="transfer_out", points=-amt, status="consumed", source_type="merge", source_id=key, note="ادغام حساب باشگاه")
        row.status, row.remaining = "consumed", 0
    wal = (await session.execute(select(func.coalesce(func.sum(WalletLedger.amount_rials), 0)).where(WalletLedger.member_id == lm.id))).scalar_one()
    if wal:
        session.add(WalletLedger(member_id=sm.id, amount_rials=int(wal), type="adjust", ref=f"merge:{lm.id}"))
        session.add(WalletLedger(member_id=lm.id, amount_rials=-int(wal), type="adjust", ref=f"merge:{sm.id}"))
    await session.execute(update(Coupon).where(Coupon.member_id == lm.id).values(member_id=sm.id))
    await session.execute(update(Referral).where(Referral.referrer_member_id == lm.id).values(referrer_member_id=sm.id))
    sm.spend_12m = max(sm.spend_12m, lm.spend_12m)
    lm.status = "left"
    lm.person_id = loser.id
    await session.flush()
    await recompute(session, lm)
    await recompute(session, sm)
    await update_spend_and_tier(session, sm)
    return {"club": 1}


# ================================================================ verification, liability, dashboard

async def verify_balances(session) -> list[dict]:
    bad = []
    for m in (await session.execute(select(ClubMember))).scalars().all():
        before = (m.points_available, m.points_pending, m.wallet_balance)
        await recompute(session, m)
        if before != (m.points_available, m.points_pending, m.wallet_balance):
            bad.append({"member": m.member_no, "cached": before, "ledger": (m.points_available, m.points_pending, m.wallet_balance)})
    return bad


async def liability(session) -> dict:
    program = await get_program(session)
    pts = int((await session.execute(select(func.coalesce(func.sum(ClubMember.points_available), 0)))).scalar_one())
    wal = int((await session.execute(select(func.coalesce(func.sum(ClubMember.wallet_balance), 0)))).scalar_one())
    return {"points": pts, "points_value_rials": pts * program.point_value_rials, "wallet_rials": wal, "total_rials": pts * program.point_value_rials + wal}


async def dashboard(session, since: datetime | None = None, until: datetime | None = None) -> dict:
    from app.modules.people.models import Person
    from app.modules.pipelines.models import PipelineItem
    now = until or utcnow()
    since = since or now - timedelta(days=30)
    cnt = lambda q: session.execute(q)
    active = (await cnt(select(func.count()).select_from(ClubMember).where(ClubMember.status == "active"))).scalar_one()
    new = (await cnt(select(func.count()).select_from(ClubMember).where(ClubMember.joined_at >= since, ClubMember.joined_at <= now))).scalar_one()
    member_pids = select(ClubMember.person_id)
    won = select(PipelineItem).where(PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.won_at >= since, PipelineItem.won_at <= now)
    tot_rev = int((await cnt(select(func.coalesce(func.sum(PipelineItem.amount), 0)).where(PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.won_at >= since, PipelineItem.won_at <= now))).scalar_one())
    mem_rev = int((await cnt(select(func.coalesce(func.sum(PipelineItem.amount), 0)).where(PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.won_at >= since,
                                                                                         PipelineItem.won_at <= now, PipelineItem.person_id.in_(member_pids)))).scalar_one())

    async def repeat_rate(is_member: bool) -> float:
        sub = (select(PipelineItem.person_id, func.count().label("n")).where(PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.person_id.is_not(None))
               .group_by(PipelineItem.person_id)).subquery()
        cond = sub.c.person_id.in_(member_pids) if is_member else sub.c.person_id.not_in(member_pids)
        total = (await cnt(select(func.count()).select_from(sub).where(cond))).scalar_one()
        rep = (await cnt(select(func.count()).select_from(sub).where(cond, sub.c.n >= 2))).scalar_one()
        return round(rep / total, 4) if total else 0.0
    ledger = lambda *conds: cnt(select(func.coalesce(func.sum(PointsLedger.points), 0)).where(PointsLedger.created_at >= since, PointsLedger.created_at <= now, *conds))
    issued = int((await ledger(PointsLedger.type.in_(("earn", "bonus")))).scalar_one())
    redeemed = -int((await ledger(PointsLedger.type == "redeem")).scalar_one())
    expired = -int((await ledger(PointsLedger.type == "expire")).scalar_one())
    issued_c = (await cnt(select(func.count()).select_from(Coupon).where(Coupon.created_at >= since, Coupon.created_at <= now))).scalar_one()
    used_c = (await cnt(select(func.count()).select_from(CouponRedemption).where(CouponRedemption.at >= since, CouponRedemption.at <= now))).scalar_one()
    by_tier = [{"id": str(t.id), "segment": t.segment, "color": t.color, "tier": t.name, "count": (await cnt(select(func.count()).select_from(ClubMember).where(ClubMember.tier_id == t.id, ClubMember.status == "active"))).scalar_one()}
               for t in await tiers(session)]
    top = (await cnt(select(ClubMember, Person).join(Person, Person.id == ClubMember.person_id).order_by(ClubMember.spend_12m.desc()).limit(10))).all()
    camps = [{"id": str(c.id), "name": c.name, **await campaign_stats(session, c)} for c in (await cnt(select(ClubCampaign).order_by(ClubCampaign.created_at.desc()).limit(10))).scalars()]
    return {"active_members": active, "new_members": new, "member_revenue_share": round(mem_rev / tot_rev, 4) if tot_rev else 0.0, "member_revenue": mem_rev, "total_revenue": tot_rev,
            "repeat_rate_members": await repeat_rate(True), "repeat_rate_non_members": await repeat_rate(False), "points_issued": issued, "points_redeemed": redeemed,
            "points_expired": expired, "liability": await liability(session), "coupon_redemption_rate": round(used_c / issued_c, 4) if issued_c else 0.0,
            "members_by_tier": by_tier, "top_members": [{"member_id": str(m.id), "member_no": m.member_no, "name": p.display_name, "spend_12m": m.spend_12m} for m, p in top], "campaigns": camps}


# ================================================================ portal session

def portal_token(m: ClubMember) -> str:
    s = get_settings()
    return jwt.encode({"typ": "club", "sub": str(m.id), "tid": str(m.tenant_id), "exp": utcnow() + PORTAL_TTL}, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_portal_token(tok: str) -> dict:
    s = get_settings()
    d = jwt.decode(tok, s.jwt_secret, algorithms=[s.jwt_algorithm])
    if d.get("typ") != "club":
        raise jwt.InvalidTokenError("wrong type")
    return d


# ================================================================ event subscribers

@subscribe("deal.won")
async def _on_won(session, evt):
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await on_deal_won(session, item)


@subscribe("payment.paid")
async def _on_paid(session, evt):
    from app.modules.pipelines.models import PipelineItem
    iid = (evt.payload or {}).get("item_id")
    if iid:
        import uuid
        item = await session.get(PipelineItem, uuid.UUID(str(iid)))
        if item is not None and item.status == "won":
            await on_deal_won(session, item)


@subscribe("deal.reopened")
async def _on_reopen(session, evt):
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await on_deal_reversed(session, item)


@subscribe("order.synced")
async def _on_order_synced(session, evt):
    """Website orders carrying a coupon code mark our coupon used (marketplaces cannot accept our coupons)."""
    from app.modules.pipelines.models import PipelineItem
    codes = (evt.payload or {}).get("coupon_codes") or []
    if not codes:
        return
    item = await session.get(PipelineItem, evt.entity_id)
    for code in codes:
        await use_coupon(session, code.upper(), deal_id=item.id, order_ref=item.external_ref, channel="website", member_id=None)
    ref = (evt.payload or {}).get("referral_code")
    if ref and item.person_id:
        from app.modules.people.models import Person
        p = await session.get(Person, item.person_id)
        m = await ensure_member(session, p, via="web", referral_code=ref)
        if m is None:
            await register_referral(session, None, ref, person=p)


@subscribe("club.join_requested")
async def _on_join_requested(session, evt):
    from app.modules.people.models import Person
    p = await session.get(Person, evt.entity_id)
    if p is not None:
        await ensure_member(session, p, via=(evt.payload or {}).get("via", "sms"))


@subscribe("person.updated")
async def _on_person_updated(session, evt):
    from app.modules.people.models import Person
    p = await session.get(Person, evt.entity_id)
    if p is not None and p.club_member_id and profile_complete(p):
        m = await session.get(ClubMember, p.club_member_id)
        if m is not None:
            await award(session, m, "profile_complete", "profile_complete")


@subscribe("club.automation_requested")
async def _on_automation_requested(session, evt):
    from app.modules.people.models import Person
    pl = evt.payload or {}
    pid = pl.get("person_id")
    if not pid:
        return
    import uuid
    p = await session.get(Person, uuid.UUID(str(pid)))
    if p is None:
        return
    act, params = pl.get("action"), pl.get("params") or {}
    m = await ensure_member(session, p, via="auto")
    if m is None or act == "club_enroll":
        return
    if act == "club_add_points" and int(params.get("points") or 0) > 0:
        await award(session, m, "custom_event", f"auto:{evt.id}", points=int(params["points"]), note=params.get("reason") or "اتوماسیون")
    elif act == "club_issue_coupon":
        await issue_coupon(session, kind="percent", value=int(params.get("percent") or 10), member=m, valid_days=int(params.get("valid_days") or 14),
                           min_order=int(params.get("min_order") or 0), created_from="campaign")


def install():
    from app.modules.people import service as ps
    ps.register_merge_hook(merge_hook)


install()
