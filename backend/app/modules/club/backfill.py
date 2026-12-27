"""Points for purchases made before the club existed: preview, book and take back, with every rule chosen by the manager.

Rows are ordinary "earn" ledger rows keyed like on_deal_won, so a deal is never rewarded twice and a reopened
deal is reversed as usual. Nothing here sends a message or emits an event."""
from collections import defaultdict
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.modules.club import service as svc
from app.modules.club.models import ClubMember, PointsLedger
from app.shared import jalali

NOTE = "خرید قبلی: "


class BackfillIn(BaseModel):
    rials_per_point: int = Field(ge=1)
    from_date: date
    to_date: date
    expiry_months: int = Field(ge=1, le=60)
    expiry_from: str = Field(default="purchase", pattern="^(purchase|today)$")
    min_purchase_rials: int = Field(default=0, ge=0)
    max_points_per_member: int | None = Field(default=None, ge=1)
    tier_ids: list[str] = []                 # empty = every tier
    tier_multiplier: bool = False
    expiry_reminders: bool = False


async def _plan(session: AsyncSession, body: BackfillIn) -> tuple[list[tuple], dict]:
    from app.modules.people.models import Person
    from app.modules.pipelines.models import DealLine, PipelineItem
    now = utcnow()
    start = jalali.local_day_start_utc(body.from_date)
    end = jalali.local_range_utc(body.from_date, body.to_date)[1]
    members = {m.person_id: (m, name) for m, name in (await session.execute(select(ClubMember, Person.display_name).join(
        Person, Person.id == ClubMember.person_id).where(ClubMember.status == "active", Person.deleted_at.is_(None),
                                                         Person.system_key.is_(None)))).all()
               if not body.tier_ids or str(m.tier_id) in body.tier_ids}
    tiers = {t.id: float(t.multiplier) for t in await svc.tiers(session)}
    deal_filter = (PipelineItem.kind == "deal", PipelineItem.status == "won", PipelineItem.deleted_at.is_(None),
                   PipelineItem.person_id.is_not(None), PipelineItem.won_at >= start, PipelineItem.won_at < end)
    deals = (await session.execute(select(PipelineItem.id, PipelineItem.person_id, PipelineItem.amount, PipelineItem.won_at,
                                          PipelineItem.title).where(*deal_filter).order_by(PipelineItem.won_at.desc()))).all()
    net = defaultdict(int)                    # lines net of discounts, as the club itself calculates
    with_lines = set()
    for item_id, qty, price, kind, value in (await session.execute(select(
            DealLine.item_id, DealLine.qty, DealLine.unit_price, DealLine.discount_type, DealLine.discount_value)
            .join(PipelineItem, PipelineItem.id == DealLine.item_id).where(*deal_filter))).all():
        gross = float(qty) * price
        net[item_id] += max(int(gross - (float(value) if kind == "amount" else gross * float(value) / 100)), 0)
        with_lines.add(item_id)
    done = {s.split(":")[0] for s in (await session.execute(select(PointsLedger.source_id).where(
        PointsLedger.source_type == "deal", PointsLedger.type == "earn"))).scalars()}

    rows, per_member = [], defaultdict(int)
    if body.max_points_per_member:            # the cap also counts what this panel booked on earlier runs
        for r in (await session.execute(_mine())).scalars():
            per_member[r.member_id] += r.points
    skipped = {"already_rewarded": 0, "below_minimum": 0, "expired": 0, "capped": 0}
    for d in deals:                           # newest first, so a cap keeps the points that live longest
        if d.person_id not in members:
            continue
        m, name = members[d.person_id]
        if str(d.id) in done:
            skipped["already_rewarded"] += 1
            continue
        amount = net[d.id] if d.id in with_lines else int(d.amount or 0)
        if amount < body.min_purchase_rials:
            skipped["below_minimum"] += 1
            continue
        points = amount // body.rials_per_point
        if body.tier_multiplier:
            points = int(points * tiers.get(m.tier_id, 1))
        expires = svc.add_months(d.won_at if body.expiry_from == "purchase" else now, body.expiry_months)
        if points <= 0:
            skipped["below_minimum"] += 1
            continue
        if expires <= now:
            skipped["expired"] += 1
            continue
        if body.max_points_per_member:
            points = min(points, body.max_points_per_member - per_member[m.id])
            if points <= 0:
                skipped["capped"] += 1
                continue
        per_member[m.id] += points
        rows.append((m, name, d, points, expires))
    return rows, skipped


async def preview(session: AsyncSession, body: BackfillIn) -> dict:
    rows, skipped = await _plan(session, body)
    program = await svc.get_program(session)
    totals, names = defaultdict(int), {}
    for m, name, _, points, _ in rows:
        totals[m.id] += points
        names[m.id] = name
    total = sum(totals.values())
    top = sorted(totals.items(), key=lambda x: -x[1])[:10]
    return {"members": len(totals), "purchases": len(rows), "points": total, "value_rials": total * program.point_value_rials,
            "skipped": skipped, "top": [{"id": str(i), "name": names[i], "points": p} for i, p in top]}


async def apply(session: AsyncSession, body: BackfillIn, user_id) -> dict:
    rows, _ = await _plan(session, body)
    touched, booked, total = {}, 0, 0
    for m, _, d, points, expires in rows:
        row = await svc.add_ledger(session, m, type="earn", points=points, status="available", source_type="deal",
                                   source_id=f"{d.id}:{d.won_at.isoformat()}", available_at=d.won_at, expires_at=expires,
                                   remaining=points, note=f"{NOTE}{d.title}"[:500], created_by=user_id)
        if row is None:
            continue
        if not body.expiry_reminders:
            row.expiry_warned = 1             # counts as already reminded, so no expiry SMS goes out
        touched[m.id] = m
        booked, total = booked + 1, total + points
    for m in touched.values():
        await svc.recompute(session, m)
    return {"members": len(touched), "purchases": booked, "points": total}


def _mine():
    return select(PointsLedger).where(PointsLedger.source_type == "deal", PointsLedger.type == "earn", PointsLedger.note.like(f"{NOTE}%"))


async def status(session: AsyncSession) -> dict:
    rows = (await session.execute(_mine())).scalars().all()
    free = [r for r in rows if r.status == "available" and r.remaining == r.points]
    return {"rows": len(rows), "removable_rows": len(free), "removable_points": sum(r.points for r in free),
            "members": len({r.member_id for r in free})}


async def undo(session: AsyncSession) -> dict:
    """Removes only rows nobody has touched: spent, expired or reversed points stay in the history."""
    rows = (await session.execute(_mine().where(PointsLedger.status == "available", PointsLedger.remaining == PointsLedger.points))).scalars().all()
    ids = {r.member_id for r in rows}
    total = sum(r.points for r in rows)
    for r in rows:
        await session.delete(r)
    await session.flush()
    for mid in ids:
        await svc.recompute(session, await session.get(ClubMember, mid))
    return {"purchases": len(rows), "points": total, "members": len(ids)}
