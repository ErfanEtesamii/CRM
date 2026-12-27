"""SPEC 5.8: overdue boundaries, stagnant / rotten with stage vs global thresholds, health
score combinations, requires_result, Jalali recurrence, periodic follow-up after a contact
activity, reminders fire once; plus postpone, delete warning, won with planned
activities, the activities list tabs, My day and the timeline API."""
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.activities import service as av
from app.modules.activities.models import Activity, ActivityReminder, ActivityType
from app.modules.people import service as ps
from app.modules.people.models import FollowupRule
from app.modules.pipelines import service as pv
from app.seed import ensure_activity_types
from app.shared import jalali
from app.shared.models import Notification
from tests.conftest import PASSWORD

UTC = timezone.utc


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def tehran(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=av.TEHRAN).astimezone(UTC)


async def setup(s, owner):
    types = await ensure_activity_types(s)
    p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[
        pv.StageIn(name="جدید", default_probability=10, stagnant_days=3, rotten_days=None),
        pv.StageIn(name="ارسال", default_probability=50, stagnant_days=None, rotten_days=5),
        pv.StageIn(name="تحویل", default_probability=100, is_final=True)], global_rotten_days=10)
    st = await pv.stages(s, p.id)
    return types, p, st


# ---------------- 5.4 overdue ----------------

def test_overdue_boundaries():
    now = tehran(2026, 12, 11, 14, 0)            # 14:00 Tehran
    d = date(2026, 12, 11)
    a = lambda dd, t=None, done=False: SimpleNamespace(due_date=dd, due_time=t, done=done)  # noqa: E731
    assert av.is_overdue(a(d - timedelta(days=1)), now)                   # yesterday, no time
    assert not av.is_overdue(a(d), now)                                    # today, no time: never on its own day
    assert av.is_overdue(a(d, time(13, 59)), now)
    assert not av.is_overdue(a(d, time(14, 0)), now)                       # exactly now is not past
    assert not av.is_overdue(a(d, time(18, 0)), now)
    assert not av.is_overdue(a(d - timedelta(days=3), done=True), now)     # done is never overdue
    # just after midnight Tehran (still the previous day in UTC)
    late = tehran(2026, 12, 12, 0, 5)
    assert av.is_overdue(a(d), late)


# ---------------- 5.5 stagnant / rotten ----------------

def test_flags_stage_vs_global_thresholds():
    now = utcnow()
    stage = SimpleNamespace(stagnant_days=3, rotten_days=None)
    pipe = SimpleNamespace(global_rotten_days=10)
    it = SimpleNamespace(stage_entered_at=now - timedelta(days=3, hours=23), last_activity_done_at=None,
                         created_at=now - timedelta(days=10, hours=1))
    assert av.flags(it, stage, pipe, now) == (False, False)         # 3 whole days is not > 3; 10 is not > 10
    it.stage_entered_at = now - timedelta(days=4, minutes=1)
    it.created_at = now - timedelta(days=11, minutes=1)
    assert av.flags(it, stage, pipe, now) == (True, True)            # global threshold used
    it.last_activity_done_at = now - timedelta(days=2)
    assert av.flags(it, stage, pipe, now) == (True, False)           # last activity wins over created_at
    stage2 = SimpleNamespace(stagnant_days=None, rotten_days=1)
    assert av.flags(it, stage2, pipe, now) == (False, True)          # stage threshold beats global
    assert av.flags(it, SimpleNamespace(stagnant_days=None, rotten_days=None),
                    SimpleNamespace(global_rotten_days=None), now) == (False, False)


@pytest.mark.parametrize("has_next,overdue,stagnant,rotten,score,color", [
    (True, False, False, False, 100, "green"),
    (False, False, False, False, 70, "green"),
    (True, True, False, False, 75, "green"),
    (True, False, True, False, 80, "green"),
    (False, True, False, False, 45, "amber"),
    (False, False, True, False, 50, "amber"),
    (True, True, True, True, 30, "red"),
    (False, True, True, True, 0, "red"),
    (False, False, True, True, 25, "red"),
])
def test_health_score(has_next, overdue, stagnant, rotten, score, color):
    assert av.health_score(has_next, overdue, stagnant, rotten) == score
    assert av.health_color(score) == color


# ---------------- recurrence ----------------

def test_monthly_jalali_clamps_and_keeps_day():
    r = av.parse_rule("FREQ=MONTHLY;BYMONTHDAY=31")
    d31 = jalali.from_jalali(1405, 6, 31)                       # 31 Shahrivar
    n1 = av.next_date(r, d31, d31)
    assert (jalali.to_jalali(n1).month, jalali.to_jalali(n1).day) == (7, 30)
    n2 = av.next_date(r, n1, d31)
    assert (jalali.to_jalali(n2).month, jalali.to_jalali(n2).day) == (8, 30)   # Aban has 30 days
    esf = jalali.from_jalali(1405, 11, 30)                     # 30 Bahman
    r30 = av.parse_rule("FREQ=MONTHLY;BYMONTHDAY=30")
    n3 = av.next_date(r30, esf, esf)
    j = jalali.to_jalali(n3)
    assert (j.month, j.day) == (12, jalali.month_length(1405, 12))


def test_weekly_daily_and_bad_rules():
    sat = jalali.week_start(date(2026, 12, 11))               # a Saturday
    r = av.parse_rule("FREQ=WEEKLY;BYDAY=SA,TU")
    a = av.next_date(r, sat, sat)
    b = av.next_date(r, a, sat)
    assert (a - sat).days == 3 and (b - sat).days == 7
    r2 = av.parse_rule("FREQ=WEEKLY;INTERVAL=2;BYDAY=SA")
    assert (av.next_date(r2, sat, sat) - sat).days == 14
    assert av.next_date(av.parse_rule("FREQ=DAILY;INTERVAL=3"), sat, sat) == sat + timedelta(days=3)
    assert "هر هفته" in av.describe_rule("FREQ=WEEKLY;BYDAY=SA,TU")
    for bad in ("FREQ=YEARLY", "FREQ=MONTHLY;BYMONTHDAY=40", "FREQ=WEEKLY;BYDAY=XX"):
        with pytest.raises(av.Validation):
            av.parse_rule(bad)


async def test_completing_recurring_clones_next_and_respects_count(sm, make_user):
    u = await make_user("rec@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        today = jalali.tehran_today()
        a = await av.create_activity(s, user=u, type_id=types["جلسه"].id, title="جلسه هفتگی", due_date=today,
                                     due_time=time(9, 0), recurrence_rule="FREQ=DAILY;COUNT=2")
        await av.add_reminder(s, a, 10)
        res = await av.complete(s, a, u, result="ok")
        n = res["next"]
        assert n is not None and n.due_date == today + timedelta(days=1) and n.recurrence_index == 2
        assert n.title == "جلسه هفتگی" and n.due_time == time(9, 0) and n.recurrence_parent_id == a.id
        rem = (await s.execute(select(ActivityReminder).where(ActivityReminder.activity_id == n.id))).scalars().all()
        assert [r.offset_min for r in rem] == [10]
        assert (await av.complete(s, n, u))["next"] is None              # COUNT=2 reached
        await s.commit()


async def test_series_edit_this_vs_following(sm, make_user):
    u = await make_user("series@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        today = jalali.tehran_today()
        a = await av.create_activity(s, user=u, type_id=types["جلسه"].id, title="جلسه", due_date=today,
                                     due_time=time(9, 0), recurrence_rule="FREQ=DAILY")
        n = (await av.complete(s, a, u))["next"]
        await av.update_activity(s, n, {"title": "فقط این بار", "due_time": time(15, 0)}, u, scope="this")
        n2 = (await av.complete(s, n, u))["next"]
        assert n2.title == "جلسه" and n2.due_time == time(9, 0)               # template unchanged
        await av.update_activity(s, n2, {"title": "جلسه جدید", "due_time": time(10, 0)}, u, scope="following")
        n3 = (await av.complete(s, n2, u))["next"]
        assert n3.title == "جلسه جدید" and n3.due_time == time(10, 0)


# ---------------- 5.3 completion ----------------

async def test_requires_result_blocks_completion(sm, make_user):
    u = await make_user("res@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        a = await av.create_activity(s, user=u, type_id=types["تماس جدید"].id, due_date=jalali.tehran_today(),
                                     requires_result=True)
        assert a.title == "تماس جدید" and a.duration_min == 5          # title and duration from the type
        with pytest.raises(av.Validation, match="نتیجه"):
            await av.complete(s, a, u, result="   ")
        assert a.done is False
        await av.complete(s, a, u, result="پاسخ داد", outcome="answered")
        assert a.done and a.done_by == u.id and a.outcome == "answered"
        with pytest.raises(av.Validation):
            await av.complete(s, a, u)


async def test_health_follows_activities_and_needs_next(sm, make_user):
    u = await make_user("health@farazhonar.com")
    async with sm() as s:
        types, p, st = await setup(s, u)
        it, _ = await pv.create_item(s, kind="deal", title="معامله", pipeline_id=p.id, owner_id=u.id)
        assert it.has_next_activity is False and it.health_score == 70
        today = jalali.tehran_today()
        past = await av.create_activity(s, user=u, type_id=types["تماس پیگیری"].id, item_id=it.id,
                                        due_date=today - timedelta(days=1))
        assert it.has_next_activity and it.has_overdue and it.health_score == 75
        assert it.next_activity_at == past.due_at
        res = await av.complete(s, past, u)
        assert it.last_activity_done_at is not None and it.has_overdue is False
        assert [i.id for i in res["needs_next"]] == [it.id]                # prompt: plan the next activity
        nxt = await av.create_activity(s, user=u, type_id=types["جلسه"].id, item_id=it.id,
                                       due_date=today + timedelta(days=2))
        assert it.health_score == 100
        # deleting the only planned activity raises the warning immediately (SPEC 5.7)
        left = await av.delete_activity(s, nxt, u)
        assert [i.id for i in left] == [it.id] and it.has_next_activity is False and it.health_score == 70


async def test_activity_counts_for_several_items(sm, make_user):
    u = await make_user("multi@farazhonar.com")
    async with sm() as s:
        types, p, st = await setup(s, u)
        pc = await pv.save_pipeline(s, kind="case", name="سرنخ تازه", stages_in=[pv.StageIn(name="سرنخ")])
        deal, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id)
        case, _ = await pv.create_item(s, kind="case", title="ک", pipeline_id=pc.id)
        await av.create_activity(s, user=u, type_id=types["جلسه"].id, item_id=deal.id, extra_item_ids=[case.id],
                                 due_date=jalali.tehran_today() + timedelta(days=1))
        assert deal.has_next_activity and case.has_next_activity


async def test_stage_move_and_nightly_recompute(sm, make_user):
    u = await make_user("night@farazhonar.com")
    async with sm() as s:
        types, p, (new, send, done) = await setup(s, u)
        it, _ = await pv.create_item(s, kind="deal", title="قدیمی", pipeline_id=p.id)
        it.stage_entered_at = it.created_at = utcnow() - timedelta(days=12)
        await pv.recompute_all_health(s)
        assert it.is_stagnant and it.is_rotten and it.health_score == 25     # global rotten 10
        await pv.move_stage(s, it, send.id)
        assert it.is_stagnant is False and it.is_rotten is True              # stage rotten 5
        a = await av.create_activity(s, user=u, type_id=types["تماس جدید"].id, item_id=it.id,
                                     due_date=jalali.tehran_today(), done=True)
        assert a.done and it.is_rotten is False and it.health_score == 70


async def test_won_with_planned_activities(sm, make_user):
    u = await make_user("won@farazhonar.com", role="owner")
    async with sm() as s:
        types, p, st = await setup(s, u)
        it, _ = await pv.create_item(s, kind="deal", title="برد", pipeline_id=p.id)
        a = await av.create_activity(s, user=u, type_id=types["جلسه"].id, item_id=it.id,
                                     due_date=jalali.tehran_today() + timedelta(days=1))
        with pytest.raises(pv.NeedsConfirmation) as e:
            await pv.mark_won(s, it, u)
        assert e.value.planned[0]["id"] == str(a.id)
        await pv.mark_won(s, it, u, planned_action="cancel")
        assert a.deleted_at is not None and it.health_score is None


async def test_postpone_counts_and_rearms_reminders(sm, make_user):
    u = await make_user("post@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        d = jalali.tehran_today()
        a = await av.create_activity(s, user=u, type_id=types["تماس جدید"].id, due_date=d, due_time=time(23, 0),
                                     reminders=[{"offset_min": 0}])
        await av.postpone(s, a, "3h", u)
        assert a.due_date == d + timedelta(days=1) and a.due_time == time(2, 0)
        b = await av.create_activity(s, user=u, type_id=types["تماس جدید"].id, due_date=d)
        await av.postpone(s, b, "1h", u)                           # no time: moves to the next day
        assert b.due_date == d + timedelta(days=1) and b.due_time is None
        for _ in range(2):
            await av.postpone(s, b, "1d", u)
        assert b.postponed_count == 3
        with pytest.raises(av.Validation):
            await av.postpone(s, b, "5y", u)


async def test_only_owner_creator_or_manager_edits(sm, make_user):
    owner = await make_user("o1@farazhonar.com")
    other = await make_user("o2@farazhonar.com", perms=[])
    async with sm() as s:
        types, *_ = await setup(s, owner)
        a = await av.create_activity(s, user=owner, type_id=types["جلسه"].id, due_date=jalali.tehran_today())
        with pytest.raises(av.Forbidden):
            await av.complete(s, a, other)


# ---------------- reminders ----------------

async def test_reminder_fires_once(sm, make_user):
    u = await make_user("remind@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        now = utcnow()
        loc = now.astimezone(av.TEHRAN) + timedelta(minutes=20)
        a = await av.create_activity(s, user=u, type_id=types["جلسه"].id, due_date=loc.date(),
                                     due_time=loc.time().replace(second=0, microsecond=0),
                                     reminders=[{"offset_min": 30}, {"offset_min": 5, "channel": "telegram"}])
        await s.commit()
        assert await av.send_reminders(s, now) == 1                 # 30 min before: due; 5 min before: not yet
        assert await av.send_reminders(s, now) == 0                 # never twice
        assert await av.send_reminders(s, now + timedelta(minutes=16)) == 1
        notes = (await s.execute(select(Notification).where(Notification.user_id == u.id,
                                                            Notification.title.like("یادآور%")))).scalars().all()
        assert len(notes) == 2 and any("telegram:pending" in n.delivered for n in notes)
        b = await av.create_activity(s, user=u, type_id=types["جلسه"].id, due_date=loc.date() - timedelta(days=1),
                                     reminders=[{"offset_min": 0}])
        await av.complete(s, b, u)
        assert await av.send_reminders(s, now + timedelta(days=1)) == 0     # done activities never remind


async def test_no_time_reminders_use_nine_oclock(sm, make_user):
    u = await make_user("nine@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        d = date(2027, 1, 5)
        a = await av.create_activity(s, user=u, type_id=types["جلسه"].id, due_date=d, reminders=[{"offset_min": 60}])
        assert a.due_at == tehran(2027, 1, 5, 9, 0)
        assert await av.send_reminders(s, tehran(2027, 1, 5, 7, 59)) == 0
        assert await av.send_reminders(s, tehran(2027, 1, 5, 8, 0)) == 1


# ---------------- periodic follow-up (Module 3) ----------------

async def test_followup_becomes_activity_and_reschedules_after_contact(sm, make_user):
    u = await make_user("fu@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        person, _, _ = await ps.create_person(s, first_name="زهرا", last_name="موسوی",
                                              phones=[ps.PhoneIn("09121112233")], owner_id=u.id)
        rule = await ps.set_followup(s, "person", person.id, "weekly", owner_id=u.id)
        await s.commit()
    await dispatch_once(sm)
    async with sm() as s:
        fa = (await s.execute(select(Activity).where(Activity.followup_rule_id == rule.id))).scalars().all()
        assert len(fa) == 1 and fa[0].source == "followup" and fa[0].person_id == person.id
        assert fa[0].due_date == jalali.tehran_today() + timedelta(days=7)
        assert fa[0].type_id == types["تماس پیگیری"].id
        # a contact activity a few days later moves the next follow-up to a week after it
        later = utcnow() + timedelta(days=3)
        call = await av.create_activity(s, user=u, type_id=types["تماس جدید"].id, person_id=person.id,
                                        due_date=jalali.tehran_today())
        await av.complete(s, call, u, now=later)
        r = await s.get(FollowupRule, rule.id)
        assert jalali.tehran_today(r.next_due_at) == jalali.tehran_today(later) + timedelta(days=7)
        # a non-contact type does not reschedule
        before = r.next_due_at
        cat = await av.create_activity(s, user=u, type_id=types["ارسال کاتالوگ"].id, person_id=person.id,
                                       due_date=jalali.tehran_today())
        await av.complete(s, cat, u)
        assert r.next_due_at == before
        await s.commit()
    await dispatch_once(sm)
    async with sm() as s:
        fa = (await s.execute(select(Activity).where(Activity.followup_rule_id == rule.id,
                                                     Activity.deleted_at.is_(None)))).scalars().all()
        assert len(fa) == 1 and fa[0].due_date == jalali.tehran_today(later) + timedelta(days=7)
        await ps.set_followup(s, "person", person.id, None)
        await s.commit()
    await dispatch_once(sm)
    async with sm() as s:
        left = (await s.execute(select(Activity).where(Activity.followup_rule_id == rule.id,
                                                       Activity.deleted_at.is_(None)))).scalars().all()
        assert left == []


# ---------------- API ----------------

async def test_api_list_tabs_complete_and_my_day(sm, make_user, client):
    u = await make_user("api@farazhonar.com")
    other = await make_user("api2@farazhonar.com")
    async with sm() as s:
        types, p, st = await setup(s, u)
        it, _ = await pv.create_item(s, kind="deal", title="معامله API", pipeline_id=p.id, owner_id=u.id)
        await s.commit()
        tid = str(types["تماس پیگیری"].id)
    h = await login(client, "api@farazhonar.com")
    today = jalali.tehran_today()

    async def mk(days, t=None, **kw):
        r = await client.post("/api/v1/activities", headers=h, json={
            "type_id": tid, "due_date": (today + timedelta(days=days)).isoformat(), "due_time": t, **kw})
        assert r.status_code == 201, r.text
        return r.json()
    old = await mk(-2, "10:00", item_id=str(it.id), title="عقب‌افتاده")
    await mk(0, None, title="امروز بدون ساعت")
    await mk(1, "09:00", title="فردا")
    q = await client.post("/api/v1/activities/query", headers=h, json={"tab": "overdue"})
    assert [r["title"] for r in q.json()["rows"]] == ["عقب‌افتاده"] and q.json()["counts"]["overdue"] == 1
    assert q.json()["rows"][0]["deal"]["title"] == "معامله API" and q.json()["rows"][0]["overdue"]
    q = await client.post("/api/v1/activities/query", headers=h, json={"tab": "past_to_today"})
    assert {r["title"] for r in q.json()["rows"]} == {"عقب‌افتاده", "امروز بدون ساعت"}
    q = await client.post("/api/v1/activities/query", headers=h, json={"tab": "tomorrow", "type_ids": [tid]})
    assert [r["title"] for r in q.json()["rows"]] == ["فردا"]
    # assigning to someone else needs activities.manage (regular users have it in the default role)
    r = await client.post("/api/v1/activities", headers=h, json={"type_id": tid, "due_date": today.isoformat(),
                                                                 "owner_id": str(other.id), "title": "برای دیگری"})
    assert r.status_code in (201, 403)
    if r.status_code == 201:
        q = await client.post("/api/v1/activities/query", headers=h, json={"tab": "all", "scope": "mine_to_others"})
        assert [x["title"] for x in q.json()["rows"]] == ["برای دیگری"]
    day = (await client.get("/api/v1/my-day", headers=h)).json()
    assert [r["title"] for r in day["overdue"]] == ["عقب‌افتاده"]
    assert "امروز بدون ساعت" in [r["title"] for r in day["today"]]
    r = await client.post(f"/api/v1/activities/{old['id']}/complete", headers=h, json={"result": "انجام شد"})
    assert r.status_code == 200 and r.json()["needs_next"][0]["id"] == str(it.id)
    day = (await client.get("/api/v1/my-day", headers=h)).json()
    assert [x["title"] for x in day["no_next"]] == ["معامله API"]
    tl = (await client.get(f"/api/v1/timeline?item_id={it.id}", headers=h)).json()
    assert [x["title"] for x in tl["done"]] == ["عقب‌افتاده"]
    r = await client.post("/api/v1/notes", headers=h, json={"body": "یادداشت #مهم", "item_id": str(it.id),
                                                            "mentions": [str(other.id)]})
    assert r.status_code == 201 and r.json()["hashtags"] == ["مهم"]
    h2 = await login(client, "api2@farazhonar.com")
    day2 = (await client.get("/api/v1/my-day", headers=h2)).json()
    assert len(day2["mentions"]) == 1
    # another user cannot open someone else's activity
    assert (await client.get(f"/api/v1/activities/{old['id']}", headers=h2)).status_code == 404
    r = await client.post("/api/v1/comments", headers=h, json={"parent_type": "activity", "parent_id": old["id"],
                                                               "body": "نظر"})
    assert r.status_code == 201 and r.json()[0]["body"] == "نظر"
    det = (await client.get(f"/api/v1/activities/{old['id']}", headers=h)).json()
    assert det["comments_list"][0]["body"] == "نظر" and det["done"]
    cal = (await client.get(f"/api/v1/activities-calendar?start={today - timedelta(days=3)}&end={today + timedelta(days=3)}",
                            headers=h)).json()
    assert len(cal["rows"]) >= 3


async def test_api_requires_result_and_postpone(sm, make_user, client):
    u = await make_user("api3@farazhonar.com")
    async with sm() as s:
        types, *_ = await setup(s, u)
        await s.commit()
        tid = str(types["تماس جدید"].id)
    h = await login(client, "api3@farazhonar.com")
    a = (await client.post("/api/v1/activities", headers=h, json={
        "type_id": tid, "due_date": jalali.tehran_today().isoformat(), "due_time": "10:00",
        "requires_result": True})).json()
    r = await client.post(f"/api/v1/activities/{a['id']}/complete", headers=h, json={})
    assert r.status_code == 409 and "نتیجه" in r.json()["detail"]["message"]
    for _ in range(3):
        r = await client.post(f"/api/v1/activities/{a['id']}/postpone", headers=h, json={"amount": "1d"})
    assert r.json()["postponed_count"] == 3 and r.json()["chronic_delay"] is True
    r = await client.post(f"/api/v1/activities/{a['id']}/reschedule", headers=h,
                          json={"due_date": jalali.tehran_today().isoformat(), "due_time": "16:30",
                                "duration_min": 45})
    assert r.json()["due_time"] == "16:30" and r.json()["duration_min"] == 45
    r = await client.delete(f"/api/v1/activities/{a['id']}", headers=h)
    assert r.status_code == 200
    assert (await client.get(f"/api/v1/activities/{a['id']}", headers=h)).status_code == 404


async def test_api_saves_result_without_completing_and_returns_card_fields(client, sm, make_user):
    await make_user("card@x.ir", role="owner")
    async with sm() as s:
        await ensure_activity_types(s)
        await s.commit()
    h = await login(client, "card@x.ir")
    types = (await client.get("/api/v1/activity-types", headers=h)).json()["types"]
    a = (await client.post("/api/v1/activities", headers=h, json={"type_id": types[0]["id"], "due_date": str(date.today()), "description": "یادآوری"})).json()
    r = await client.patch(f"/api/v1/activities/{a['id']}", headers=h, json={"data": {"result": "کاتالوگ ارسال شد"}})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["result"] == "کاتالوگ ارسال شد" and got["done"] is False
    assert got["description"] == "یادآوری" and got["created_by_name"] and got["done_by_name"] is None
