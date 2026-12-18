"""SPEC 11.7: every metric on a hand-built fixture with known answers (Jalali period edges, a deal reopened after won), stage conversion from
history, source ROI with costs, RFM quintiles and classes, goal pace and alert, drill-down equals the bar, visibility and amount rules."""
from datetime import date, datetime, time, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.core.events import dispatch_once
from app.main import app
from app.modules.activities.models import Activity, ActivityType
from app.modules.analytics import facts, goals, metrics as M, reports, rfm
from app.modules.analytics.models import FactDeal, Goal, RfmMove
from app.modules.identity.models import Team, TeamMember, User, VisibilityGroup
from app.shared.models import Notification
from app.modules.people import service as ps
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import LostReason, PipelineItem, Source, Stage, StageHistory
from app.modules.sync.models import SyncOrder, SyncSource
from app.shared import jalali
from tests.conftest import PASSWORD

TODAY = date(2026, 12, 5)                         # 1405/09/14 (Azar)
S, E = jalali.month_bounds(TODAY)                 # the Jalali month used as the reporting period
NOW = S + timedelta(days=14)                      # "today" for goals: exactly half way


def at(d: date, h: int = 10, mi: int = 0) -> datetime:
    return datetime.combine(d, time(h, mi), tzinfo=jalali.TEHRAN).astimezone(timezone.utc)


def day(n: int) -> date:
    return S + timedelta(days=n)


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


F = lambda **k: M.Filters(S, E, **k)
_n = [0]


async def build(sm, make_user):
    """Hand-made world; returns ids. Known answers are asserted in the tests below."""
    await make_user("u1@x.com", role="owner")
    await make_user("u2@x.com", role="owner")
    async with sm() as s:
        u1 = (await s.execute(select(User).where(User.email == "u1@x.com"))).scalar_one()
        u2 = (await s.execute(select(User).where(User.email == "u2@x.com"))).scalar_one()
        pl = await pv.save_pipeline(s, kind="deal", name="فروش", stages_in=[pv.StageIn(name="s1", default_probability=10), pv.StageIn(name="s2", default_probability=40),
                                                                           pv.StageIn(name="s3", default_probability=80)])
        st = await pv.stages(s, pl.id)
        cpl = await pv.save_pipeline(s, kind="case", name="پشتیبانی", stages_in=[pv.StageIn(name="جدید", default_probability=0)])
        cst = (await pv.stages(s, cpl.id))[0]
        src1, src2 = Source(name="سایت", cost_per_month=1_000_000), Source(name="معرفی", cost_per_month=0)
        r1 = LostReason(name="قیمت")
        s.add_all([src1, src2, r1])
        await s.flush()

        def deal(n, created, owner, src, amount, **kw):
            it = PipelineItem(kind="deal", number=n, title=f"D{n}", pipeline_id=pl.id, stage_id=st[0].id, status=kw.pop("status", "open"), owner_id=owner.id, source_id=src.id,
                              amount=amount, created_at=created, stage_entered_at=created, currency="IRR", **kw)
            s.add(it)
            return it
        D = {}
        D[1] = deal(1, at(day(1)), u1, src1, 1_000_000, status="won", won_at=at(day(3)), closed_at=at(day(3)))
        D[2] = deal(2, at(day(2)), u1, src1, 2_000_000, status="won", won_at=at(day(6)), closed_at=at(day(6)))
        D[3] = deal(3, at(day(5)), u2, src2, 3_000_000, status="won", won_at=at(day(15)), closed_at=at(day(15)))
        D[4] = deal(4, at(day(4)), u2, src1, 500_000, status="lost", lost_at=at(day(8)), closed_at=at(day(8)), lost_reason_id=r1.id)
        D[5] = deal(5, at(day(10)), u1, src2, 700_000)
        c6 = at(S, 0, 0) - timedelta(minutes=1)                                       # one minute before the period
        D[6] = deal(6, c6, u2, src2, 900_000, status="won", won_at=c6 + timedelta(days=3), closed_at=c6 + timedelta(days=3))
        D[7] = deal(7, at(E, 23, 59), u1, src2, 400_000)                              # last minute of the period
        D[8] = deal(8, at(E + timedelta(days=1), 0, 0), u1, src2, 800_000)           # first minute after
        await s.flush()
        # stage history (initial entry + moves) with known gaps
        def hist(it, frm, to, when):
            s.add(StageHistory(item_id=it.id, from_stage_id=frm.id if frm else None, to_stage_id=to.id, from_pipeline_id=pl.id if frm else None, to_pipeline_id=pl.id, moved_at=when))
        for n, it in D.items():
            hist(it, None, st[0], it.created_at)
        hist(D[1], st[0], st[1], at(day(2))); hist(D[1], st[1], st[2], at(day(4)))
        hist(D[2], st[0], st[1], at(day(4))); hist(D[2], st[1], st[0], at(day(5)))
        hist(D[3], st[0], st[1], at(day(8)))
        # commission: D3 came from a marketplace taking 10%
        sync = SyncSource(key="digikala", name="دیجی‌کالا", commission_percent=10)
        s.add(sync)
        await s.flush()
        s.add(SyncOrder(source_id=sync.id, external_id="1", external_ref="digikala:1", item_id=D[3].id))
        # activities
        t1, t2 = ActivityType(name="تماس"), ActivityType(name="جلسه")
        s.add_all([t1, t2])
        await s.flush()

        def act(t, owner, due, done_at):
            s.add(Activity(type_id=t.id, title="a", due_date=due.date() if hasattr(due, "date") else due, due_at=due, owner_id=owner.id, done=done_at is not None, done_at=done_at))
        act(t1, u1, at(day(2), 12), at(day(2), 11))                     # on time
        act(t1, u1, at(day(3), 12), at(day(4), 12))                     # late
        act(t2, u2, at(day(5), 12), at(day(5), 12))                     # exactly on due = on time
        act(t2, u1, at(day(6), 12), None)                               # not done
        # cases
        def case(n, created, closed):
            s.add(PipelineItem(kind="case", number=n, title=f"C{n}", pipeline_id=cpl.id, stage_id=cst.id, status="closed" if closed else "open", owner_id=u1.id,
                               created_at=created, stage_entered_at=created, closed_at=closed, currency="IRR"))
        case(1, at(day(1)), at(day(3))); case(2, at(day(1)), at(day(6))); case(3, at(day(2)), None)
        await s.flush()
        # D9: a real won → reopened flow through the services; its dates are then moved into the period
        d9, _ = await pv.create_item(s, kind="deal", title="D9", pipeline_id=pl.id, stage_id=st[0].id, owner_id=u2.id, user=None, amount=100_000, source_id=src2.id)
        await pv.mark_won(s, d9, user=None, planned_action="cancel")
        await pv.reopen(s, d9, user=None)
        d9.created_at = at(day(7))
        await s.flush()
        await s.execute(update(StageHistory).where(StageHistory.item_id == d9.id).values(moved_at=at(day(7))))
        ids = dict(u1=u1.id, u2=u2.id, pl=pl.id, st=[x.id for x in st], src1=src1.id, src2=src2.id, r1=r1.id, t1=t1.id, t2=t2.id, cpl=cpl.id, d={k: v.id for k, v in D.items()}, d9=d9.id)
        await facts.rebuild_all(s)
        await s.commit()
    return ids


# ---------------------------------------------------------------- periods and buckets

def test_jalali_period_presets():
    j = jalali.to_jalali(TODAY)
    assert M.resolve_period("this_month", TODAY) == (S, E)
    assert M.resolve_period("last_month", TODAY) == (jalali.from_jalali(j.year, 8, 1), S - timedelta(days=1))
    assert M.resolve_period("this_season", TODAY) == (jalali.from_jalali(j.year, 7, 1), E)                 # Mehr..Azar
    ys, ye = M.resolve_period("this_year", TODAY)
    assert ys == jalali.from_jalali(j.year, 1, 1) and ye == jalali.month_bounds(jalali.from_jalali(j.year, 12, 1))[1]
    assert M.resolve_period("custom", TODAY, date(2026, 1, 1), date(2026, 1, 9)) == (date(2026, 1, 1), date(2026, 1, 9))
    with pytest.raises(ValueError):
        M.resolve_period("custom", TODAY, date(2026, 1, 9), date(2026, 1, 1))


def test_bucket_keys_follow_jalali_calendar():
    assert M.bucket_key(at(S, 0, 0), "month") == M.bucket_key(at(E, 23, 59), "month") == f"{jalali.to_jalali(S).year}-09"
    assert M.bucket_key(at(S, 0, 0) - timedelta(minutes=1), "month").endswith("-08")
    assert M.bucket_key(at(E, 23, 59), "season").endswith("S3") and M.bucket_key(at(S, 0, 0) - timedelta(days=100), "season").endswith("S2")
    assert len(M.buckets(S, E, "month")) == 1 and len(M.buckets(S, E, "day")) == 30
    assert jalali.week_start(date.fromisoformat(M.bucket_key(day(10), "week"))).weekday() == 5              # weeks start on Saturday


def test_source_cost_is_prorated_by_jalali_month():
    assert M.source_cost(3_000_000, S, E) == 3_000_000
    assert M.source_cost(3_000_000, S, S + timedelta(days=14)) == 1_500_000                                  # 15 of 30 days
    next_month = E + timedelta(days=1)
    assert M.source_cost(3_000_000, S, jalali.month_bounds(next_month)[1]) == 3_000_000 + 3_000_000          # two full months


# ---------------------------------------------------------------- 11.2 metrics on the fixture

async def test_incoming_won_lost_and_edges(sm, make_user):
    await build(sm, make_user)
    async with sm() as s:
        i = await M.incoming(s, F())
        assert (i["count"], i["amount"], i["won"]) == (7, 7_700_000, 3)           # D6 (a minute early) and D8 (a minute late) are outside
        w = await M.won(s, F())
        assert (w["count"], w["amount"]) == (4, 6_900_000)                         # D6 counts by won_at; reopened D9 does not count
        lo = await M.lost(s, F())
        assert (lo["count"], lo["amount"]) == (1, 500_000)


async def test_conversion_rate_and_speed(sm, make_user):
    await build(sm, make_user)
    async with sm() as s:
        c = await M.conversion_rate(s, F())
        assert (c["created"], c["won"]) == (7, 3) and c["rate"] == pytest.approx(3 / 7)
        sp = await M.conversion_speed(s, F())
        assert sp["count"] == 4 and sp["median"] == pytest.approx(3.5) and sp["mean"] == pytest.approx(4.75)      # cycles 2, 3, 4, 10


async def test_reopened_deal_is_open_and_in_no_won_metric(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        f = (await s.execute(select(FactDeal).where(FactDeal.item_id == ids["d9"]))).scalar_one()
        assert f.status == "open" and f.won_at is None and f.cycle_days is None
        assert ids["d9"] not in [r.item_id for r in await M.deals_won(s, F())]


async def test_stage_conversion_and_average_days_from_history(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        st = await M.stage_stats(s, F(), pipeline_id=ids["pl"])
        s1, s2, s3 = (st[x] for x in ids["st"][:3])
        assert (s1["entered"], s1["left_forward"]) == (7, 3)
        assert s1["conversion"] == pytest.approx(3 / 7) and s1["avg_days"] == pytest.approx(2.0)                 # moves out of s1: 1, 2, 3 days
        assert (s2["entered"], s2["left_forward"]) == (3, 1) and s2["conversion"] == pytest.approx(1 / 3)
        assert s2["avg_days"] == pytest.approx(1.5)                                                               # D1 stayed 2 days, D2 stayed 1


async def test_loss_reasons(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        r = await M.loss_reasons(s, F())
        assert [(x["reason"], x["count"], x["amount"]) for x in r] == [("قیمت", 1, 500_000)]


async def test_source_performance_roi_with_costs(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        p = {x["source"]: x for x in await M.source_performance(s, F())}
        a = p["سایت"]
        assert (a["incoming"], a["won"], a["revenue"], a["cost"]) == (3, 2, 3_000_000, 1_000_000)
        assert a["conversion"] == pytest.approx(2 / 3) and a["roi"] == pytest.approx(2.0)                         # (3M - 1M) / 1M
        b = p["معرفی"]
        assert (b["incoming"], b["won"], b["revenue"], b["cost"], b["roi"]) == (4, 2, 3_600_000, 0, None)       # D3 is net of the 10% commission
        assert b["conversion"] == pytest.approx(1 / 4)


async def test_channel_net_revenue_applies_commission(sm, make_user):
    await build(sm, make_user)
    async with sm() as s:
        c = {x["channel"]: x for x in await M.channel_net_revenue(s, F())}
        assert (c["digikala"]["gross"], c["digikala"]["net"], c["digikala"]["orders"]) == (3_000_000, 2_700_000, 1)
        assert (c["website"]["gross"], c["website"]["net"]) == (3_900_000, 3_900_000)


async def test_channel_profit_subtracts_cost_of_goods(sm, make_user):
    from app.modules.billing.models import Product
    from app.modules.pipelines.models import DealLine
    await build(sm, make_user)
    async with sm() as s:
        dk = (await s.execute(select(FactDeal).where(FactDeal.channel == "digikala", FactDeal.status == "won"))).scalars().first()
        p = Product(code="P-1", title="هدیه", price=1_500_000, cost_price=600_000)
        s.add(p)
        await s.flush()
        s.add(DealLine(item_id=dk.item_id, product_id=p.id, title_snapshot="هدیه", qty=2, unit_price=1_500_000, line_total=3_000_000))
        await s.commit()
        c = {x["channel"]: x for x in await M.channel_net_revenue(s, F())}
        assert (c["digikala"]["cogs"], c["digikala"]["profit"]) == (1_200_000, 1_500_000)        # 2.7M net - 2 x 600k
        assert (c["website"]["cogs"], c["website"]["profit"]) == (0, 3_900_000)
        r = await reports.run_report(s, "channels", F())
        row = next(x for x in r["table"]["rows"] if x[0] == "دیجی‌کالا")
        assert row[1:] == [1, 3_000_000, 300_000, 2_700_000, 1_200_000, 1_500_000, 50.0]


async def test_activity_done_and_on_time_rate(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        a = await M.activity_done(s, F())
        assert a["done"] == 3 and a["on_time_rate"] == pytest.approx(2 / 3)
        cell = {(c["type_id"], c["user_id"]): c for c in a["cells"]}
        c = cell[(ids["t1"], ids["u1"])]
        assert (c["done"], c["on_time"], c["on_time_rate"]) == (2, 1, 0.5)
        assert cell[(ids["t2"], ids["u2"])]["on_time_rate"] == 1.0


async def test_case_close_speed(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        r = await M.case_close_speed(s, F())
        assert len(r) == 1 and r[0]["count"] == 2 and r[0]["median"] == pytest.approx(3.5) and r[0]["mean"] == pytest.approx(3.5)     # 2 and 5 days


async def test_cases_overview_and_activities_by_time(sm, make_user):
    """Didar «گزارش کلی کارت‌ها» (open now + closed in the period per stage) and «فعالیت‌های انجام شده» on the time axis."""
    ids = await build(sm, make_user)
    async with sm() as s:
        co = await reports.run_report(s, "cases_overview", F())
        assert co["totals"] == {"open": 1, "closed": 2}
        assert [x["values"] for x in co["series"]] == [[1], [2]]
        assert co["_cells"][f"{co['keys'][0]}|closed"] and len(co["_cells"][f"{co['keys'][0]}|closed"]) == 2
        at_ = await reports.run_report(s, "activities", F(), axis="time")
        by_type = {x["key"]: sum(x["values"]) for x in at_["series"]}
        assert by_type == {str(ids["t1"]): 2, str(ids["t2"]): 1} and at_["totals"]["done"] == 3
        au = await reports.run_report(s, "activities", F(), axis="users")
        assert sorted(sum(x["values"]) for x in au["series"]) == [1, 2]


async def test_incremental_refresh_follows_events(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        it = await s.get(PipelineItem, ids["d"][5])
        await pv.mark_won(s, it, user=None, planned_action="cancel")
        await s.commit()
    for _ in range(5):
        await dispatch_once(sm)
    async with sm() as s:
        f = (await s.execute(select(FactDeal).where(FactDeal.item_id == ids["d"][5]))).scalar_one()
        assert f.status == "won" and f.won_at is not None and f.cycle_days is not None


# ---------------------------------------------------------------- RFM

def test_rfm_quintiles_and_classes():
    assert rfm.quintile_scores([1, 10, 30, 100, 300], reverse=True) == [5, 4, 3, 2, 1]
    assert rfm.quintile_scores([5, 4, 3, 2, 1]) == [5, 4, 3, 2, 1]
    assert rfm.quintile_scores([7, 7, 7]) == [1, 1, 1]                                                           # ties share the lowest score
    assert rfm.quintile_scores(list(range(10))) == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    c = rfm.classify
    assert c(5, 5, 5) == "قهرمان" and c(4, 4, 4) == "قهرمان" and c(3, 4, 1) == "وفادار" and c(5, 1, 1) == "تازه‌وارد" and c(4, 1, 3) == "تازه‌وارد"
    assert c(3, 2, 2) == "امیدوارکننده" and c(3, 3, 5) == "امیدوارکننده" and c(3, 1, 1) == "نیازمند توجه"
    assert c(2, 4, 1) == "در خطر ریزش" and c(1, 3, 3) == "در خطر ریزش" and c(2, 2, 5) == "خوابیده" and c(1, 1, 1) == "از دست رفته"
    assert c(2, 1, 1) == "خوابیده"


async def _won(s, person, days_ago, amount, today):
    from app.modules.analytics.models import FactDeal as FD
    when = at(today - timedelta(days=days_ago))
    import uuid
    s.add(FD(item_id=uuid.uuid4(), title="x", status="won", created_at=when - timedelta(days=1), won_at=when, pipeline_id=uuid.uuid4(), stage_id=uuid.uuid4(),
             person_id=person.id, amount=amount, net_amount=amount, channel="website"))


async def test_rfm_nightly_scores_and_movement(sm, make_user):
    async with sm() as s:
        people = []
        for i in range(5):
            p, _, _ = await ps.create_person(s, first_name=f"p{i}", last_name="x", phones=[ps.PhoneIn(f"0912111000{i}", "mobile", True, False)])
            people.append(p)
        spec = [(1, 5, 5_000_000), (10, 4, 4_000_000), (30, 3, 3_000_000), (100, 2, 2_000_000), (300, 1, 1_000_000)]
        for p, (r, f, m) in zip(people, spec):
            await _won(s, p, r, m // f, TODAY)
            for k in range(1, f):
                await _won(s, p, r + 5 * k, m // f, TODAY)
        old, _, _ = await ps.create_person(s, first_name="old", last_name="x", phones=[ps.PhoneIn("09129990000", "mobile", True, False)])
        await _won(s, old, 500, 1_000_000, TODAY)                                                                 # nothing in the last 365 days
        people[2].rfm_segment = "وفادار"                                                                         # last night's segment
        out = await rfm.run(s, TODAY)
        assert out["scored"] == 6
        seg = {f"p{i}": (p.rfm_r, p.rfm_f, p.rfm_m, p.rfm_segment) for i, p in enumerate(people)}
        seg["old"] = (old.rfm_r, old.rfm_f, old.rfm_m, old.rfm_segment)
        assert seg["p0"][:3] == (5, 5, 5) and seg["p0"][3] == "قهرمان"
        assert seg["p1"][3] == "قهرمان" and seg["p2"][3] == "امیدوارکننده"
        assert seg["p4"][3] in ("خوابیده", "از دست رفته") and seg["old"][1] == 1 and seg["old"][3] == "از دست رفته"
        mv = await rfm.movement(s, jalali.tehran_today() - timedelta(days=1), jalali.tehran_today() + timedelta(days=1))
        assert {"from": "وفادار", "to": "امیدوارکننده", "count": 1} in mv["moves"]
        again = await rfm.run(s, TODAY)
        assert again["moved"] == 0                                                                                # nothing changed → no new moves


# ---------------------------------------------------------------- goals

async def test_goal_progress_pace_and_alert(sm, make_user):
    ids = await build(sm, make_user)
    async with sm() as s:
        g = Goal(name="فروش ماه", kind="deals_won", unit="count", start_date=S, target=20, scope="all", period="monthly", recurring=True, created_by=ids["u1"])
        s.add(g)
        s.add(Goal(name="ریالی", kind="deals_won", unit="amount", start_date=S, target=10_000_000, period="monthly"))
        s.add(Goal(name="مرحله", kind="deals_advanced", stage_id=ids["st"][1], start_date=S, target=6, period="monthly"))
        s.add(Goal(name="فعالیت", kind="activities_done", activity_type_ids=[ids["t1"]], start_date=S, target=4, period="monthly"))
        s.add(Goal(name="جدید", kind="deals_added", start_date=S, target=7, period="monthly"))
        await s.flush()
        p = await goals.progress(s, g, NOW)
        assert (p["achieved"], p["target"], p["expected"], p["behind"]) == (4, 20, 10.0, True)                     # half way → expected pace is half the target
        assert p["start"] == S.isoformat() and p["end"] == E.isoformat() and p["ratio"] == pytest.approx(0.2)
        by = {x.name: x for x in (await s.execute(select(Goal))).scalars()}
        assert (await goals.progress(s, by["ریالی"], NOW))["achieved"] == 6_900_000
        assert (await goals.progress(s, by["مرحله"], NOW))["achieved"] == 3                                        # D1, D2, D3 entered s2
        assert (await goals.progress(s, by["فعالیت"], NOW))["achieved"] == 2
        pr = await goals.progress(s, by["جدید"], NOW)
        assert pr["achieved"] == 7 and pr["behind"] is False
        # alert: at 50% of the period with < 40% of the target (only the 20-deal goal and the 6-stage goal? 3/6 = 50% → no)
        sent = await goals.alerts(s, NOW)
        assert sent >= 1
        assert (await s.execute(select(func.count()).select_from(Notification).where(Notification.user_id == ids["u1"], Notification.title.like("%عقب%")))).scalar_one() == 1
        assert await goals.alerts(s, NOW) == 0                                                                    # once per period
        assert await goals.alerts(s, S + timedelta(days=5)) == 0                                                   # too early in the period


def test_goal_recurring_period_rolls_over():
    nxt = jalali.add_jalali_months(S, 1)
    a = goals.period_for("monthly", S, True, nxt + timedelta(days=3))
    assert a[0] == nxt and a[1] == jalali.month_bounds(nxt)[1]
    assert goals.period_for("monthly", S, False, nxt + timedelta(days=3)) == (S, E)                                # one-off stays on its first period
    q = goals.period_for("seasonal", jalali.from_jalali(1405, 7, 1), True, TODAY)
    assert q == (jalali.from_jalali(1405, 7, 1), E)


# ---------------------------------------------------------------- API: reports, drill-down, visibility

async def _login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


Q = f"period=custom&start={S.isoformat()}&end={E.isoformat()}&granularity=month"


async def test_drill_down_returns_exactly_the_counted_deals(sm, make_user, client):
    ids = await build(sm, make_user)
    h = await _login(client, "u1@x.com")
    r = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}", headers=h)).json()
    won_series = next(x for x in r["series"] if x["key"] == "won")
    assert won_series["values"] == [3] and "_cells" not in r
    key = M.bucket_key(at(S), "month")
    d = (await client.get(f"/api/v1/analytics/reports/incoming/drill?{Q}&bucket={key}&series=won", headers=h)).json()
    assert d["count"] == 3 and sorted(x["number"] for x in d["items"]) == [1, 2, 3]
    other = next(x for x in r["series"] if x["key"] == "open")
    d2 = (await client.get(f"/api/v1/analytics/reports/incoming/drill?{Q}&bucket={key}&series=open", headers=h)).json()
    assert d2["count"] == other["values"][0] == 3                                                                   # D5, D7, D9
    # amount toggle sums the same deals
    ra = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}&unit=amount", headers=h)).json()
    assert next(x for x in ra["series"] if x["key"] == "won")["values"] == [6_000_000]
    # product / users axes and the XLSX export work
    ru = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}&axis=users", headers=h)).json()
    assert sum(sum(s["values"]) for s in ru["series"]) == 7
    x = await client.get(f"/api/v1/analytics/reports/sales/export?{Q}", headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"


async def test_all_reports_respond(sm, make_user, client):
    await build(sm, make_user)
    h = await _login(client, "u1@x.com")
    for name in reports.REPORTS:
        r = await client.get(f"/api/v1/analytics/reports/{name}?{Q}", headers=h)
        assert r.status_code == 200, (name, r.text)
        assert {"labels", "series", "table"} <= set(r.json())
    d = await client.get(f"/api/v1/analytics/dashboard?{Q}", headers=h)
    assert d.status_code == 200 and d.json()["data"]["won"]["count"] == 4 and d.json()["data"]["unhappy"] == {"available": True, "items": []}
    f = await client.post("/api/v1/analytics/favorites", headers=h, json={"name": "ماهانه", "report": "incoming", "filters": {"period": "this_month"}})
    assert f.status_code == 201 and len((await client.get("/api/v1/analytics/favorites", headers=h)).json()) == 1


async def test_reports_require_permission_and_respect_visibility_and_amounts(sm, make_user, client):
    ids = await build(sm, make_user)
    async with sm() as s:
        g = VisibilityGroup(name="همه", rules={"deal": "everyone", "case": "everyone", "activity": "everyone"})
        s.add(g)
        await s.commit()
        gid = g.id
    async with sm() as s:
        grp = await s.get(VisibilityGroup, gid)
    await make_user("none@x.com", perms=[])
    await make_user("viewer@x.com", perms=["reports.view"], group=grp)
    await make_user("amounts@x.com", perms=["reports.view", "deals.see_others_amount"], group=grp)
    await make_user("lonely@x.com", perms=["reports.view"])                                                        # default: sees only own records
    assert (await client.get(f"/api/v1/analytics/reports/incoming?{Q}", headers=await _login(client, "none@x.com"))).status_code == 403
    assert (await client.get(f"/api/v1/analytics/dashboard?{Q}", headers=await _login(client, "none@x.com"))).status_code == 403
    v = await _login(client, "viewer@x.com")
    c = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}", headers=v)).json()
    assert c["totals"]["count"] == 7                                                                               # counts of everyone's deals
    a = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}&unit=amount", headers=v)).json()
    assert a["totals"]["amount"] == 0 and a["amount_hidden"] is True                                               # but not their amounts
    dd = (await client.get(f"/api/v1/analytics/reports/incoming/drill?{Q}&bucket={M.bucket_key(at(S), 'month')}&series=won", headers=v)).json()
    assert all(i["amount"] == 0 for i in dd["items"])
    full = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}&unit=amount", headers=await _login(client, "amounts@x.com"))).json()
    assert full["totals"]["amount"] == 7_700_000 and full["amount_hidden"] is False
    lonely = (await client.get(f"/api/v1/analytics/reports/incoming?{Q}", headers=await _login(client, "lonely@x.com"))).json()
    assert lonely["totals"]["count"] == 0                                                                          # visibility applies to the facts


async def test_club_facts_rebuild_is_idempotent(sm, make_user):
    from app.modules.analytics.models import FactClub
    from app.modules.club import service as club
    async with sm() as s:
        await club.get_program(s)
        p, _, _ = await ps.create_person(s, first_name="a", last_name="b", phones=[ps.PhoneIn("09121112222", "mobile", True, False)])
        await club.ensure_member(s, p)                                  # join bonus + new member today
        await facts.rebuild_all(s)
        await facts.rebuild_all(s)
        rows = (await s.execute(select(FactClub))).scalars().all()
        assert len(rows) == 1 and rows[0].points_issued > 0 and rows[0].new_members == 1 and sum(rows[0].members_by_tier.values()) == 1
