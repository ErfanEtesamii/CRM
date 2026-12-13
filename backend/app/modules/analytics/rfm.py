"""SPEC 11.6 RFM segmentation (nightly)."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.core.base import utcnow
from app.modules.analytics.models import FactDeal, RfmMove
from app.shared import jalali

SEGMENTS = ["قهرمان", "وفادار", "تازه‌وارد", "امیدوارکننده", "نیازمند توجه", "در خطر ریزش", "خوابیده", "از دست رفته"]


def quintile_scores(values: list[float], reverse: bool = False) -> list[int]:
    """Score 1..5 by quintile position among the active base: score = 1 + floor(5 * (values strictly below) / n).
    Ties share the lowest rank of their group. `reverse` flips it (recency: fewer days = 5)."""
    n = len(values)
    if n == 0:
        return []
    out = []
    for v in values:
        below = sum(1 for x in values if x < v)
        s = 1 + (5 * below) // n
        out.append(6 - s if reverse else s)
    return out


def classify(r: int, f: int, m: int) -> str:
    if r >= 4 and f >= 4 and m >= 4:
        return "قهرمان"
    if f >= 4 and r >= 3:
        return "وفادار"
    if r >= 4 and f == 1:
        return "تازه‌وارد"
    if r >= 3 and f in (2, 3):
        return "امیدوارکننده"
    if r == 3 and f <= 3:
        return "نیازمند توجه"
    if r == 1 and f == 1:                      # more specific than «خوابیده»; evaluated first so it is reachable
        return "از دست رفته"
    if r <= 2 and f >= 3:
        return "در خطر ریزش"
    if r <= 2 and f <= 2:
        return "خوابیده"
    return "امیدوارکننده"


async def compute(session, today: date | None = None) -> dict:
    """Returns {person_id: (R, F, M, r, f, m, segment)} without writing."""
    today = today or jalali.tehran_today()
    now_lo, now_hi = jalali.local_range_utc(today - timedelta(days=364), today)
    rows = (await session.execute(select(FactDeal.person_id, FactDeal.won_at, FactDeal.net_amount).where(FactDeal.status == "won", FactDeal.person_id.is_not(None)))).all()
    last: dict = {}
    freq: dict = defaultdict(int)
    mon: dict = defaultdict(int)
    for pid, won_at, net in rows:
        if pid not in last or won_at > last[pid]:
            last[pid] = won_at
        if now_lo <= won_at < now_hi:
            freq[pid] += 1
            mon[pid] += int(net or 0)
    pids = sorted(last, key=str)
    R = [(today - last[p].astimezone(jalali.TEHRAN).date()).days for p in pids]
    F = [freq.get(p, 0) for p in pids]
    M = [mon.get(p, 0) for p in pids]
    rs, fs, ms = quintile_scores(R, reverse=True), quintile_scores(F), quintile_scores(M)
    return {p: (R[i], F[i], M[i], rs[i], fs[i], ms[i], classify(rs[i], fs[i], ms[i])) for i, p in enumerate(pids)}


async def run(session, today: date | None = None) -> dict:
    from app.modules.people.models import Person
    res = await compute(session, today)
    now = utcnow()
    people = {p.id: p for p in (await session.execute(select(Person).where(Person.id.in_(list(res))))).scalars()} if res else {}
    moved = 0
    for pid, (_, _, _, r, f, m, seg) in res.items():
        p = people.get(pid)
        if p is None:
            continue
        if p.rfm_segment != seg:
            session.add(RfmMove(person_id=pid, from_segment=p.rfm_segment, to_segment=seg, at=now))
            moved += 1
        p.rfm_r, p.rfm_f, p.rfm_m, p.rfm_segment, p.rfm_updated_at = r, f, m, seg, now
    await session.flush()
    return {"scored": len(res), "moved": moved}


async def movement(session, start: date, end: date) -> dict:
    """How many people moved from each segment to each other segment in the period (e.g. «وفادار» → «در خطر ریزش»)."""
    lo, hi = jalali.local_range_utc(start, end)
    rows = (await session.execute(select(RfmMove.from_segment, RfmMove.to_segment, func.count()).where(RfmMove.at >= lo, RfmMove.at < hi, RfmMove.from_segment.is_not(None))
                                  .group_by(RfmMove.from_segment, RfmMove.to_segment))).all()
    return {"moves": [{"from": a, "to": b, "count": n} for a, b, n in rows]}


async def distribution(session) -> list[dict]:
    from app.modules.people.models import Person
    rows = dict((await session.execute(select(Person.rfm_segment, func.count()).where(Person.rfm_segment.is_not(None)).group_by(Person.rfm_segment))).all())
    return [{"segment": s, "count": rows.get(s, 0)} for s in SEGMENTS]
