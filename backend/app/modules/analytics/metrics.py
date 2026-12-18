"""SPEC 11.2 metric definitions, implemented exactly on the facts tables. Pure helpers are separate from the queries so each metric can be unit-tested."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import mean, median
from typing import Any
import uuid

from sqlalchemy import func, and_, select

from app.core.visibility import can, visibility_clause
from app.modules.analytics.models import FactActivity, FactCase, FactDeal, FactStageMove
from app.shared import jalali

SEASONS = ["بهار", "تابستان", "پاییز", "زمستان"]
GRANULARITIES = ("day", "week", "month", "season", "year")


# ------------------------------------------------------------------ filters and periods

def resolve_period(preset: str, today: date | None = None, start: date | None = None, end: date | None = None) -> tuple[date, date]:
    """Jalali presets → inclusive (start, end) Gregorian dates."""
    today = today or jalali.tehran_today()
    j = jalali.to_jalali(today)
    if preset == "custom":
        if not start or not end or end < start:
            raise ValueError("بازه‌ی زمانی نامعتبر است")
        return start, end
    if preset == "this_month":
        return jalali.month_bounds(today)
    if preset == "last_month":
        return jalali.month_bounds(jalali.month_bounds(today)[0] - timedelta(days=1))
    if preset == "this_season":
        first_m = ((j.month - 1) // 3) * 3 + 1
        s = jalali.from_jalali(j.year, first_m, 1)
        return s, jalali.month_bounds(jalali.from_jalali(j.year, first_m + 2, 1))[1]
    if preset == "this_year":
        return jalali.from_jalali(j.year, 1, 1), jalali.month_bounds(jalali.from_jalali(j.year, 12, 1))[1]
    raise ValueError("بازه‌ی زمانی نامعتبر است")


@dataclass
class Filters:
    start: date
    end: date
    granularity: str = "month"
    unit: str = "count"                                   # count | amount
    pipeline_ids: list = field(default_factory=list)
    team_ids: list = field(default_factory=list)
    user_ids: list = field(default_factory=list)
    source_ids: list = field(default_factory=list)
    person_group_ids: list = field(default_factory=list)
    tag_ids: list = field(default_factory=list)
    product_group_ids: list = field(default_factory=list)
    channels: list = field(default_factory=list)

    @property
    def range_utc(self):
        return jalali.local_range_utc(self.start, self.end)

    @classmethod
    def from_params(cls, p: dict, today: date | None = None) -> "Filters":
        def ids(k):
            v = p.get(k) or []
            if isinstance(v, str):
                v = [x for x in v.split(",") if x]
            return [uuid.UUID(str(x)) for x in v]
        s, e = resolve_period(p.get("period") or "this_month", today, _d(p.get("start")), _d(p.get("end")))
        g = p.get("granularity") or "month"
        if g not in GRANULARITIES:
            raise ValueError("گام زمانی نامعتبر است")
        ch = p.get("channels") or []
        if isinstance(ch, str):
            ch = [x for x in ch.split(",") if x]
        return cls(s, e, g, "amount" if p.get("unit") == "amount" else "count", ids("pipeline_ids"), ids("team_ids"), ids("user_ids"), ids("source_ids"),
                   ids("person_group_ids"), ids("tag_ids"), ids("product_group_ids"), list(ch))


def _d(v):
    return v if isinstance(v, date) or v is None else date.fromisoformat(str(v))


def deal_conditions(f: Filters, user=None, M=FactDeal) -> list:
    c = []
    if f.pipeline_ids:
        c.append(M.pipeline_id.in_(f.pipeline_ids))
    if f.team_ids:
        c.append(M.team_ids.overlap(f.team_ids))
    if f.user_ids:
        c.append(M.owner_id.in_(f.user_ids))
    if f.source_ids:
        c.append(M.source_id.in_(f.source_ids))
    if f.tag_ids:
        c.append(M.tag_ids.overlap(f.tag_ids))
    if M is FactDeal:
        if f.person_group_ids:
            c.append(M.person_group_ids.overlap(f.person_group_ids))
        if f.product_group_ids:
            c.append(M.product_group_ids.overlap(f.product_group_ids))
        if f.channels:
            c.append(M.channel.in_(f.channels))
    if user is not None:
        vc = visibility_clause(user, "deal" if M is FactDeal else "case", M)
        if vc is not None:
            c.append(vc)
    return c


# ------------------------------------------------------------------ amounts honour deals.see_others_amount

class Ctx:
    """Carries the viewer so every amount goes through one gate."""
    def __init__(self, user=None):
        self.user = user
        self.hidden = False

    def amt(self, row, field_="amount") -> int:
        v = int(getattr(row, field_) or 0)
        if self.user is None or can(self.user, "deals.see_others_amount") or row.owner_id == self.user.id:
            return v
        self.hidden = True
        return 0


# ------------------------------------------------------------------ buckets (Jalali)

def local_date(dt: datetime) -> date:
    return dt.astimezone(jalali.TEHRAN).date()


def bucket_key(dt: datetime | date, gran: str) -> str:
    d = local_date(dt) if isinstance(dt, datetime) else dt
    j = jalali.to_jalali(d)
    if gran == "day":
        return d.isoformat()
    if gran == "week":
        return jalali.week_start(d).isoformat()
    if gran == "month":
        return f"{j.year}-{j.month:02d}"
    if gran == "season":
        return f"{j.year}-S{(j.month - 1) // 3 + 1}"
    return str(j.year)


def bucket_label(key: str, gran: str) -> str:
    fa = jalali.fa_digits
    if gran == "day":
        return jalali.format_jalali_date(date.fromisoformat(key))
    if gran == "week":
        return "هفته‌ی " + jalali.format_jalali_date(date.fromisoformat(key))
    if gran == "month":
        y, m = key.split("-")
        return f"{jalali.MONTHS[int(m) - 1]} {fa(y)}"
    if gran == "season":
        y, s = key.split("-S")
        return f"{SEASONS[int(s) - 1]} {fa(y)}"
    return fa(key)


def buckets(start: date, end: date, gran: str) -> list[tuple[str, str]]:
    out, seen, d = [], set(), start
    while d <= end:
        k = bucket_key(d, gran)
        if k not in seen:
            seen.add(k)
            out.append((k, bucket_label(k, gran)))
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ fetching

def _memo_key(name, f, user):
    return (name, repr(sorted(vars(f).items(), key=lambda kv: kv[0])), getattr(user, "id", None))


async def deals_created(session, f: Filters, user=None):
    # the dashboard asks for the same row sets several times in one request; the memo lives on the (per-request) session
    memo, key = session.info.setdefault("_metric_memo", {}), _memo_key("created", f, user)
    if key not in memo:
        lo, hi = f.range_utc
        memo[key] = (await session.execute(select(FactDeal).where(FactDeal.created_at >= lo, FactDeal.created_at < hi, *deal_conditions(f, user)))).scalars().all()
    return memo[key]


async def deals_won(session, f: Filters, user=None):
    lo, hi = f.range_utc
    return (await session.execute(select(FactDeal).where(FactDeal.status == "won", FactDeal.won_at >= lo, FactDeal.won_at < hi, *deal_conditions(f, user)))).scalars().all()


async def deals_lost(session, f: Filters, user=None):
    lo, hi = f.range_utc
    return (await session.execute(select(FactDeal).where(FactDeal.status == "lost", FactDeal.lost_at >= lo, FactDeal.lost_at < hi, *deal_conditions(f, user)))).scalars().all()


# ------------------------------------------------------------------ 11.2 metrics

def total(rows, ctx: Ctx, field_="amount") -> dict:
    return {"count": len(rows), "amount": sum(ctx.amt(r, field_) for r in rows)}


async def incoming(session, f, user=None) -> dict:
    ctx = Ctx(user)
    rows = await deals_created(session, f, user)
    return {**total(rows, ctx), "won": sum(1 for r in rows if r.status == "won"), "won_amount": sum(ctx.amt(r) for r in rows if r.status == "won"), "amount_hidden": ctx.hidden}


async def won(session, f, user=None) -> dict:
    ctx = Ctx(user)
    rows = await deals_won(session, f, user)
    return {**total(rows, ctx), "amount_hidden": ctx.hidden}


async def lost(session, f, user=None) -> dict:
    ctx = Ctx(user)
    rows = await deals_lost(session, f, user)
    return {**total(rows, ctx), "amount_hidden": ctx.hidden}


async def conversion_rate(session, f, user=None) -> dict:
    """deals created in the period that are won as of today / deals created in the period."""
    rows = await deals_created(session, f, user)
    n, w = len(rows), sum(1 for r in rows if r.status == "won")
    return {"created": n, "won": w, "rate": (w / n) if n else 0.0}


def speed_stats(values: list[float]) -> dict:
    return {"count": len(values), "median": round(median(values), 4) if values else None, "mean": round(mean(values), 4) if values else None}


async def conversion_speed(session, f, user=None) -> dict:
    """median and mean of (won_at - created_at) in days, for deals won in the period."""
    rows = await deals_won(session, f, user)
    return speed_stats([r.cycle_days for r in rows if r.cycle_days is not None])


async def stage_stats(session, f: Filters, user=None, pipeline_id=None) -> dict:
    """stage_conversion[s] and stage_avg_days[s] from fact_stage_moves, for deals."""
    from app.modules.pipelines.models import Stage
    lo, hi = f.range_utc
    conds = [FactStageMove.kind == "deal"]
    pids = [pipeline_id] if pipeline_id else f.pipeline_ids
    if pids:
        conds.append(FactStageMove.pipeline_id.in_(pids))
    if f.user_ids:
        conds.append(FactStageMove.owner_id.in_(f.user_ids))
    stages = {s.id: s for s in (await session.execute(select(Stage).where(Stage.deleted_at.is_(None)))).scalars()}
    entries = (await session.execute(select(FactStageMove).where(FactStageMove.moved_at >= lo, FactStageMove.moved_at < hi, *conds))).scalars().all()
    if user is not None:
        vis = {r for r in (await session.execute(select(FactDeal.item_id).where(*deal_conditions(Filters(f.start, f.end), user)))).scalars()}
        entries = [e for e in entries if e.item_id in vis]
    entered: dict = defaultdict(set)
    for m in entries:
        entered[m.to_stage_id].add(m.item_id)
    item_ids = {i for s in entered.values() for i in s}
    all_moves = (await session.execute(select(FactStageMove).where(FactStageMove.item_id.in_(item_ids)))).scalars().all() if item_ids else []
    left: dict = defaultdict(set)
    for m in all_moves:
        if m.from_stage_id and m.item_id in entered.get(m.from_stage_id, ()):
            a, b = stages.get(m.from_stage_id), stages.get(m.to_stage_id)
            if a and b and a.pipeline_id == b.pipeline_id and b.order > a.order:
                left[m.from_stage_id].add(m.item_id)
    days: dict = defaultdict(list)
    for m in entries:
        if m.from_stage_id and m.days_in_from is not None:
            days[m.from_stage_id].append(m.days_in_from)
    out = {}
    for sid in set(entered) | set(days):
        s = stages.get(sid)
        if s is None:
            continue
        n_in, n_out = len(entered.get(sid, ())), len(left.get(sid, ()))
        out[sid] = {"stage_id": sid, "stage": s.name, "pipeline_id": s.pipeline_id, "order": s.order, "entered": n_in, "left_forward": n_out,
                    "conversion": (n_out / n_in) if n_in else None, "avg_days": round(mean(days[sid]), 4) if days.get(sid) else None,
                    "entered_items": sorted(entered.get(sid, ())), "left_items": sorted(left.get(sid, ()))}
    return out


async def loss_reasons(session, f, user=None) -> list[dict]:
    from app.modules.pipelines.models import LostReason
    ctx = Ctx(user)
    names = {r.id: r.name for r in (await session.execute(select(LostReason))).scalars()}
    g: dict = defaultdict(list)
    for r in await deals_lost(session, f, user):
        g[r.lost_reason_id].append(r)
    out = [{"reason_id": k, "reason": names.get(k, "بدون دلیل"), "count": len(v), "amount": sum(ctx.amt(x) for x in v), "items": [x.item_id for x in v]} for k, v in g.items()]
    return sorted(out, key=lambda x: -x["count"])


def source_cost(cost_per_month: int, start: date, end: date) -> int:
    """cost(src, period): the monthly cost prorated by the days of each Jalali month the period covers."""
    total_, d = 0.0, start
    while d <= end:
        ms, me = jalali.month_bounds(d)
        a, b = max(ms, start), min(me, end)
        total_ += cost_per_month * ((b - a).days + 1) / ((me - ms).days + 1)
        d = me + timedelta(days=1)
    return int(round(total_))


async def source_performance(session, f, user=None) -> list[dict]:
    from app.modules.pipelines.models import Source
    ctx = Ctx(user)
    srcs = {s.id: s for s in (await session.execute(select(Source))).scalars()}
    created, wn = await deals_created(session, f, user), await deals_won(session, f, user)
    keys = {r.source_id for r in created} | {r.source_id for r in wn}
    out = []
    for k in keys:
        c = [r for r in created if r.source_id == k]
        w = [r for r in wn if r.source_id == k]
        cost = source_cost(int(srcs[k].cost_per_month or 0), f.start, f.end) if k in srcs else 0
        rev = sum(ctx.amt(r, "net_amount") for r in w)
        out.append({"source_id": k, "source": srcs[k].name if k in srcs else "نامشخص", "incoming": len(c), "won": len(w),
                    "conversion": (sum(1 for r in c if r.status == "won") / len(c)) if c else 0.0, "revenue": rev, "cost": cost,
                    "roi": ((rev - cost) / cost) if cost else None, "items": [r.item_id for r in w]})
    return sorted(out, key=lambda x: -x["revenue"])


async def channel_net_revenue(session, f, user=None) -> list[dict]:
    """Per channel: gross won amount, net after marketplace commission (net_amount carries it), cost of goods
    (sum of line qty x product cost price) and profit = net - cost of goods. Rows whose amount the user may not
    see count as zero everywhere, so the profit never leaks a hidden amount."""
    from app.modules.billing.models import Product
    from app.modules.pipelines.models import DealLine
    ctx = Ctx(user)
    rows = await deals_won(session, f, user)
    visible = {r.item_id for r in rows if user is None or can(user, "deals.see_others_amount") or r.owner_id == user.id}
    cogs: dict = defaultdict(int)
    if visible:
        q = (select(DealLine.item_id, func.sum(DealLine.qty * Product.cost_price))
             .join(Product, Product.id == DealLine.product_id).where(DealLine.item_id.in_(visible)).group_by(DealLine.item_id))
        for item_id, c in (await session.execute(q)).all():
            cogs[item_id] = int(c or 0)
    g: dict = defaultdict(list)
    for r in rows:
        g[r.channel].append(r)
    out = []
    for k, v in g.items():
        net = sum(ctx.amt(x, "net_amount") for x in v)
        cost = sum(cogs[x.item_id] for x in v)
        out.append({"channel": k, "orders": len(v), "gross": sum(ctx.amt(x) for x in v), "net": net, "cogs": cost,
                    "profit": net - cost, "items": [x.item_id for x in v]})
    return sorted(out, key=lambda x: -x["net"])


async def activity_done(session, f, user=None) -> dict:
    """done activities by type and user; on_time_rate = done on or before due / done."""
    lo, hi = f.range_utc
    conds = [FactActivity.done.is_(True), FactActivity.done_at >= lo, FactActivity.done_at < hi]
    if f.user_ids:
        conds.append(FactActivity.owner_id.in_(f.user_ids))
    if user is not None and not can(user, "visibility.see_all"):
        vc = visibility_clause(user, "activity", FactActivity)
        if vc is not None:
            conds.append(vc)
    rows = (await session.execute(select(FactActivity).where(*conds))).scalars().all()
    by: dict = defaultdict(list)
    for r in rows:
        by[(r.type_id, r.owner_id)].append(r)
    cells = [{"type_id": t, "user_id": u, "done": len(v), "on_time": sum(1 for x in v if x.on_time), "on_time_rate": sum(1 for x in v if x.on_time) / len(v),
              "items": [x.activity_id for x in v]} for (t, u), v in by.items()]
    n = len(rows)
    return {"cells": cells, "done": n, "on_time_rate": (sum(1 for r in rows if r.on_time) / n) if n else None}


async def case_close_speed(session, f, user=None) -> list[dict]:
    """median (closed_at - created_at) per case pipeline, for cases closed in the period."""
    lo, hi = f.range_utc
    rows = (await session.execute(select(FactCase).where(FactCase.closed_at >= lo, FactCase.closed_at < hi, *deal_conditions(f, user, FactCase)))).scalars().all()
    g: dict = defaultdict(list)
    for r in rows:
        if r.close_days is not None:
            g[r.pipeline_id].append(r)
    return [{"pipeline_id": k, **speed_stats([x.close_days for x in v]), "items": [x.item_id for x in v]} for k, v in g.items()]
