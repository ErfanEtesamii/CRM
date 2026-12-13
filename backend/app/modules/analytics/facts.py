"""SPEC 11.1 facts: refreshed incrementally from domain events and fully every night. Reports read these tables only."""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select

from app.core.base import utcnow
from app.core.events import subscribe
from app.modules.analytics.models import FactActivity, FactCase, FactClub, FactDeal, FactStageMove

DAY = 86400.0


def days_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / DAY


async def _rates(session) -> dict:
    from app.modules.billing.models import BillingSettings
    bs = (await session.execute(select(BillingSettings).limit(1))).scalars().first()
    return (bs.rates or {}) if bs else {}


async def _commission_by_item(session) -> dict:
    """item_id -> commission % of the sync source that created it (channel net revenue, SPEC 11.2)."""
    from app.modules.sync.models import SyncOrder, SyncSource
    rows = (await session.execute(select(SyncOrder.item_id, SyncSource.key, SyncSource.commission_percent)
                                  .join(SyncSource, SyncSource.id == SyncOrder.source_id).where(SyncOrder.item_id.is_not(None)))).all()
    return {r[0]: (r[1], float(r[2] or 0)) for r in rows}


async def _team_map(session) -> dict:
    from app.modules.identity.models import TeamMember
    out: dict = {}
    for tid, uid in (await session.execute(select(TeamMember.team_id, TeamMember.user_id))).all():
        out.setdefault(uid, []).append(tid)
    return out


async def _group_map(session, person_ids) -> dict:
    from app.modules.people.models import ContactGroupMember
    if not person_ids:
        return {}
    out: dict = {}
    for gid, mid in (await session.execute(select(ContactGroupMember.group_id, ContactGroupMember.member_id).where(ContactGroupMember.member_id.in_(person_ids)))).all():
        out.setdefault(mid, []).append(gid)
    return out


async def _product_groups(session, item_ids) -> dict:
    from app.modules.billing.models import Product
    from app.modules.pipelines.models import DealLine
    if not item_ids:
        return {}
    out: dict = {}
    for iid, gid in (await session.execute(select(DealLine.item_id, Product.group_id).join(Product, Product.id == DealLine.product_id).where(DealLine.item_id.in_(item_ids)))).all():
        if gid:
            out.setdefault(iid, set()).add(gid)
    return out


def _channel(item, pipeline_name, sync_key):
    from app.modules.club.service import channel_of
    return sync_key or channel_of(item, pipeline_name)


def _health(item) -> str | None:
    from app.modules.activities.service import health_color
    return health_color(item.health_score) if item.status == "open" else None


CHUNK = 3000


async def refresh_items(session, item_ids=None) -> int:
    """Upsert fact_deals / fact_cases and rebuild fact_stage_moves for the given items (all when None)."""
    from app.modules.pipelines.models import Pipeline, PipelineItem, Stage, StageHistory
    if item_ids is None:                          # full rebuild: chunks keep every IN (...) list far below PostgreSQL's 32767-parameter limit
        all_ids = (await session.execute(select(PipelineItem.id).where(PipelineItem.deleted_at.is_(None)))).scalars().all()
        done = 0
        for i in range(0, len(all_ids), CHUNK):
            done += await refresh_items(session, all_ids[i:i + CHUNK])
            await session.flush()
            session.expunge_all()
        return done
    q = select(PipelineItem).where(PipelineItem.deleted_at.is_(None))
    if item_ids is not None:
        item_ids = list(item_ids)
        if not item_ids:
            return 0
        q = q.where(PipelineItem.id.in_(item_ids))
    items = (await session.execute(q)).scalars().all()
    ids = [i.id for i in items]
    rates, comm, teams = await _rates(session), await _commission_by_item(session), await _team_map(session)
    groups = await _group_map(session, [i.person_id for i in items if i.person_id])
    pgroups = await _product_groups(session, ids)
    pnames = {p.id: p.name for p in (await session.execute(select(Pipeline))).scalars()}
    existing_d = {f.item_id: f for f in (await session.execute(select(FactDeal).where(FactDeal.item_id.in_(ids)))).scalars()} if ids else {}
    existing_c = {f.item_id: f for f in (await session.execute(select(FactCase).where(FactCase.item_id.in_(ids)))).scalars()} if ids else {}
    for it in items:
        tm = sorted({t for u in [it.owner_id] if u for t in teams.get(u, [])})
        if it.kind == "deal":
            rate = 1 if (it.currency or "IRR") in ("IRR", "") else float(rates.get(it.currency, 1))
            amount = int(round((it.amount or 0) * rate))
            key, pct = comm.get(it.id, (None, 0.0))
            f = existing_d.get(it.id) or FactDeal(item_id=it.id)
            end = it.won_at if it.status == "won" else None
            f.number, f.title, f.status = it.number, it.title, it.status
            f.created_at, f.won_at, f.lost_at = it.created_at, it.won_at, it.lost_at
            f.pipeline_id, f.stage_id, f.owner_id = it.pipeline_id, it.stage_id, it.owner_id
            f.related_user_ids, f.team_ids, f.person_id, f.source_id = list(it.related_user_ids or []), tm, it.person_id, it.source_id
            f.channel = _channel(it, pnames.get(it.pipeline_id), key)
            f.person_group_ids = groups.get(it.person_id, [])
            f.tag_ids, f.product_group_ids = list(it.tags or []), sorted(pgroups.get(it.id, []))
            f.amount, f.net_amount = amount, int(round(amount * (1 - pct / 100)))
            f.cycle_days = round(days_between(it.created_at, end), 4) if end else None
            f.lost_reason_id = it.lost_reason_id
            f.health, f.refreshed_at = _health(it), utcnow()
            session.add(f)
        else:
            f = existing_c.get(it.id) or FactCase(item_id=it.id)
            f.number, f.title, f.status, f.created_at = it.number, it.title, it.status, it.created_at
            f.closed_at, f.pipeline_id, f.stage_id, f.owner_id = it.closed_at, it.pipeline_id, it.stage_id, it.owner_id
            f.related_user_ids, f.team_ids, f.source_id, f.tag_ids = list(it.related_user_ids or []), tm, it.source_id, list(it.tags or [])
            f.close_days = round(days_between(it.created_at, it.closed_at), 4) if it.closed_at else None
            session.add(f)
    # stage moves: rebuilt per item from stage_history, with the time spent in the stage that was left
    if ids:
        await session.execute(delete(FactStageMove).where(FactStageMove.item_id.in_(ids)))
        hist = (await session.execute(select(StageHistory).where(StageHistory.item_id.in_(ids)).order_by(StageHistory.item_id, StageHistory.moved_at))).scalars().all()
        by_item = {i.id: i for i in items}
        entered: dict = {}
        for h in hist:
            it = by_item[h.item_id]
            days = None
            if h.from_stage_id is not None and h.item_id in entered:
                days = round(days_between(entered[h.item_id], h.moved_at), 4)
            entered[h.item_id] = h.moved_at
            session.add(FactStageMove(item_id=h.item_id, history_id=h.id, pipeline_id=h.to_pipeline_id, from_stage_id=h.from_stage_id, to_stage_id=h.to_stage_id,
                                      moved_at=h.moved_at, days_in_from=days, owner_id=it.owner_id, kind=it.kind))
    await session.flush()
    return len(items)


async def remove_items(session, item_ids):
    await session.execute(delete(FactDeal).where(FactDeal.item_id.in_(item_ids)))
    await session.execute(delete(FactCase).where(FactCase.item_id.in_(item_ids)))
    await session.execute(delete(FactStageMove).where(FactStageMove.item_id.in_(item_ids)))


async def refresh_activities(session, ids=None) -> int:
    from app.modules.activities.models import Activity
    if ids is None:
        all_ids = (await session.execute(select(Activity.id).where(Activity.deleted_at.is_(None)))).scalars().all()
        done = 0
        for i in range(0, len(all_ids), CHUNK):
            done += await refresh_activities(session, all_ids[i:i + CHUNK])
            await session.flush()
            session.expunge_all()
        live = select(Activity.id).where(Activity.deleted_at.is_(None))              # a full rebuild also drops facts of deleted activities
        await session.execute(delete(FactActivity).where(FactActivity.activity_id.not_in(live)))
        return done
    q = select(Activity).where(Activity.deleted_at.is_(None))
    if ids is not None:
        ids = list(ids)
        if not ids:
            return 0
        q = q.where(Activity.id.in_(ids))
    acts = (await session.execute(q)).scalars().all()
    ex = {f.activity_id: f for f in (await session.execute(select(FactActivity).where(FactActivity.activity_id.in_([a.id for a in acts])))).scalars()} if acts else {}
    for a in acts:
        f = ex.get(a.id) or FactActivity(activity_id=a.id)
        f.type_id, f.owner_id, f.due_at, f.done, f.done_at, f.item_id = a.type_id, a.owner_id, a.due_at, bool(a.done), a.done_at, a.item_id
        f.on_time = (a.done_at <= a.due_at) if (a.done and a.done_at) else None
        session.add(f)
    await session.flush()
    return len(acts)


async def _all_fact_activity_ids(session):
    return {f.activity_id: f for f in (await session.execute(select(FactActivity))).scalars()}


async def refresh_club(session, days: int = 400, today: date | None = None) -> int:
    from app.modules.club.models import ClubMember, ClubTier, PointsLedger
    from app.shared import jalali
    today = today or jalali.tehran_today()
    start = today - timedelta(days=days)
    lo, hi = jalali.local_range_utc(start, today)
    led = (await session.execute(select(PointsLedger.created_at, PointsLedger.type, PointsLedger.points).where(PointsLedger.created_at >= lo, PointsLedger.created_at < hi))).all()
    mem = (await session.execute(select(ClubMember.joined_at).where(ClubMember.joined_at >= lo, ClubMember.joined_at < hi))).scalars().all()
    tiers = {t.id: t.name for t in (await session.execute(select(ClubTier))).scalars()}
    by_tier: dict = {}
    for tid, n in (await session.execute(select(ClubMember.tier_id, func.count()).where(ClubMember.status == "active").group_by(ClubMember.tier_id))).all():
        by_tier[tiers.get(tid, "؟")] = n
    tz = jalali.TEHRAN
    agg: dict = {}
    for at, typ, pts in led:
        d = at.astimezone(tz).date()
        a = agg.setdefault(d, {"i": 0, "r": 0, "e": 0, "n": 0})
        if typ in ("earn", "bonus") and pts > 0:
            a["i"] += pts
        elif typ == "redeem":
            a["r"] += -pts
        elif typ == "expire":
            a["e"] += -pts
    for j in mem:
        agg.setdefault(j.astimezone(tz).date(), {"i": 0, "r": 0, "e": 0, "n": 0})["n"] += 1
    ex = {f.day: f for f in (await session.execute(select(FactClub))).scalars()}
    for d, a in agg.items():
        f = ex.get(d) or FactClub(day=d)
        f.points_issued, f.points_redeemed, f.points_expired, f.new_members = a["i"], a["r"], a["e"], a["n"]
        session.add(f)
        ex[d] = f
    snap = ex.get(today) or FactClub(day=today)
    snap.members_by_tier = by_tier
    session.add(snap)
    await session.flush()
    return len(agg)


async def rebuild_all(session) -> dict:
    n = await refresh_items(session)
    a = await refresh_activities(session)
    c = await refresh_club(session)
    # drop deal/case facts whose item was deleted
    from app.modules.pipelines.models import PipelineItem
    live = select(PipelineItem.id).where(PipelineItem.deleted_at.is_(None))
    for M in (FactDeal, FactCase):
        await session.execute(delete(M).where(M.item_id.not_in(live)))
    await session.execute(delete(FactStageMove).where(FactStageMove.item_id.not_in(live)))
    return {"items": n, "activities": a, "club_days": c}


# ---- incremental refresh from the outbox (each handler refreshes only the touched record)

@subscribe("deal.created", "case.created", "deal.updated", "case.updated", "deal.won", "deal.lost", "deal.reopened", "case.reopened", "case.closed",
           "item.stage_changed", "deal.lines_changed", "case.converted", "item.became_stagnant", "item.became_rotten")
async def _on_item(session, evt):
    if evt.entity_id:
        await refresh_items(session, [evt.entity_id])


@subscribe("deal.deleted", "case.deleted")
async def _on_item_deleted(session, evt):
    if evt.entity_id:
        await remove_items(session, [evt.entity_id])


@subscribe("activity.created", "activity.updated", "activity.postponed", "activity.completed", "activity.reopened")
async def _on_activity(session, evt):
    if evt.entity_id:
        await refresh_activities(session, [evt.entity_id])


@subscribe("activity.deleted")
async def _on_activity_deleted(session, evt):
    if evt.entity_id:
        await session.execute(delete(FactActivity).where(FactActivity.activity_id == evt.entity_id))
