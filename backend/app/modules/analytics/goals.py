"""SPEC 11.5 goals: progress against the live metric with an expected-pace line, and the 50%-of-period alert."""
from datetime import date, timedelta

from sqlalchemy import func, select

from app.modules.analytics.metrics import Filters
from app.modules.analytics.models import FactActivity, FactDeal, FactStageMove, Goal
from app.shared import jalali

KINDS = {"deals_added": "معاملات افزوده شده", "deals_advanced": "معاملات جلو رفته", "deals_won": "معاملات موفق", "activities_done": "فعالیت‌های انجام‌شده"}
MONTHS_OF = {"monthly": 1, "seasonal": 3, "yearly": 12}


def period_for(goal_period: str, start_date: date, recurring: bool, today: date) -> tuple[date, date]:
    """The goal period containing `today` (recurring) or the first period from start_date (one-off). Periods are Jalali months aligned to start_date."""
    n = MONTHS_OF[goal_period]
    first = jalali.month_bounds(start_date)[0] if goal_period == "monthly" else start_date
    cur_start = first
    if recurring and today >= first:
        while True:
            nxt = jalali.add_jalali_months(jalali.month_bounds(cur_start)[0], n)
            if nxt > today:
                break
            cur_start = nxt
    end = jalali.add_jalali_months(jalali.month_bounds(cur_start)[0], n) - timedelta(days=1)
    return cur_start, end


async def achieved(session, g: Goal, start: date, end: date, user_id=None) -> int:
    f = Filters(start, end, unit=g.unit)
    lo, hi = f.range_utc
    owners = None
    if user_id:
        owners = [user_id]
    elif g.scope == "user" and g.scope_id:
        owners = [g.scope_id]
    team = g.scope_id if g.scope == "team" else None
    if g.kind == "activities_done":
        q = select(func.count()).select_from(FactActivity).where(FactActivity.done.is_(True), FactActivity.done_at >= lo, FactActivity.done_at < hi)
        if g.activity_type_ids:
            q = q.where(FactActivity.type_id.in_(g.activity_type_ids))
        if owners:
            q = q.where(FactActivity.owner_id.in_(owners))
        if team:
            from app.modules.identity.models import TeamMember
            q = q.where(FactActivity.owner_id.in_(select(TeamMember.user_id).where(TeamMember.team_id == team)))
        return int((await session.execute(q)).scalar_one())
    conds = []
    if g.pipeline_id:
        conds.append(FactDeal.pipeline_id == g.pipeline_id)
    if owners:
        conds.append(FactDeal.owner_id.in_(owners))
    if team:
        conds.append(FactDeal.team_ids.contains([team]))
    if g.kind == "deals_advanced":
        q = select(func.count(func.distinct(FactStageMove.item_id))).where(FactStageMove.to_stage_id == g.stage_id, FactStageMove.moved_at >= lo, FactStageMove.moved_at < hi,
                                                                          FactStageMove.kind == "deal")
        if owners:
            q = q.where(FactStageMove.owner_id.in_(owners))
        if g.pipeline_id:
            q = q.where(FactStageMove.pipeline_id == g.pipeline_id)
        if team:
            q = q.where(FactStageMove.item_id.in_(select(FactDeal.item_id).where(FactDeal.team_ids.contains([team]))))
        return int((await session.execute(q)).scalar_one())
    col = FactDeal.created_at if g.kind == "deals_added" else FactDeal.won_at
    if g.kind == "deals_won":
        conds.append(FactDeal.status == "won")
    agg = func.coalesce(func.sum(FactDeal.amount), 0) if g.unit == "amount" else func.count()
    return int((await session.execute(select(agg).where(col >= lo, col < hi, *conds))).scalar_one())


async def progress(session, g: Goal, today: date | None = None) -> dict:
    today = today or jalali.tehran_today()
    start, end = period_for(g.period, g.start_date, g.recurring, today)
    target = int(g.target or 0)
    if g.user_targets and g.scope != "user":
        target = sum(int(v) for v in g.user_targets.values())
    done = await achieved(session, g, start, end)
    span = (end - start).days + 1
    elapsed = min(max((today - start).days + 1, 0), span)
    share = elapsed / span
    expected = target * share
    per_user = []
    for uid, t in (g.user_targets or {}).items():
        import uuid
        a = await achieved(session, g, start, end, uuid.UUID(uid))
        per_user.append({"user_id": uid, "target": int(t), "achieved": a, "ratio": (a / int(t)) if int(t) else None})
    return {"id": str(g.id), "name": g.name, "kind": g.kind, "unit": g.unit, "period": g.period, "start": start.isoformat(), "end": end.isoformat(), "target": target,
            "achieved": done, "ratio": (done / target) if target else None, "expected": round(expected, 2), "elapsed_share": round(share, 4),
            "behind": bool(target) and done < expected, "finished": today > end, "per_user": per_user,
            "config": {"pipeline_id": str(g.pipeline_id) if g.pipeline_id else None, "stage_id": str(g.stage_id) if g.stage_id else None,
                       "activity_type_ids": [str(x) for x in g.activity_type_ids or []], "scope": g.scope, "scope_id": str(g.scope_id) if g.scope_id else None,
                       "recurring": g.recurring, "start_date": g.start_date.isoformat(), "active": g.active, "target": int(g.target)}}


async def alerts(session, today: date | None = None) -> int:
    """At 50% of the period, a goal under 40% of its target notifies its owner and manager (once per period)."""
    from app.modules.identity.models import Team, TeamMember, User
    from app.shared.notifications import notify
    today = today or jalali.tehran_today()
    sent = 0
    for g in (await session.execute(select(Goal).where(Goal.active.is_(True)))).scalars().all():
        p = await progress(session, g, today)
        if p["finished"] or p["elapsed_share"] < 0.5 or not p["target"] or p["ratio"] >= 0.4 or g.alerted_period == p["start"]:
            continue
        ids = set()
        if g.scope == "user" and g.scope_id:
            ids.add(g.scope_id)
            t = (await session.execute(select(Team.manager_user_id).join(TeamMember, TeamMember.team_id == Team.id).where(TeamMember.user_id == g.scope_id))).scalars().all()
            ids.update(x for x in t if x)
        elif g.scope == "team" and g.scope_id:
            m = (await session.execute(select(Team.manager_user_id).where(Team.id == g.scope_id))).scalar_one_or_none()
            if m:
                ids.add(m)
        if g.created_by:
            ids.add(g.created_by)
        for u in (await session.execute(select(User).where(User.id.in_(ids)))).scalars().all() if ids else []:
            await notify(session, u, "system", f"هدف «{g.name}» عقب است",
                         f"نیمی از دوره گذشته و فقط {int(p['ratio'] * 100)}٪ از هدف محقق شده است.", link="/goals")
            sent += 1
        g.alerted_period = p["start"]
    await session.flush()
    return sent
