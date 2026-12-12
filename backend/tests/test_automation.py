"""SPEC 9.8: trigger matching, loop guard, idempotency, wait/resume, rule edits vs waiting runs, time triggers with
watermark catch-up, stale marketing SMS, dry run, cadences (Jalali offsets, exit cancel, deferred step, sms->done),
assignment (fairness, weights, least-open, attendance, cap, fallback, preview)."""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.activities.models import Activity
from app.modules.automation import assignment, cadence, engine
from app.modules.automation.models import (AssignmentRule, AutomationRule, AutomationRun, CadenceRun, CadenceTemplate)
from app.modules.identity.models import Team, TeamMember
from app.modules.people import service as ps
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem, Stage
from app.modules.sms import drivers, service as ss
from app.modules.sms.models import SmsLine, SmsMessage, SmsTemplate
from app.seed import ensure_activity_types
from app.shared import jalali
from tests.conftest import PASSWORD

UTC = timezone.utc


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def fake_sms():
    drivers.OVERRIDES.clear()
    old = ss.HTTP
    yield
    ss.HTTP = old
    drivers.OVERRIDES.clear()


async def drain(sm, rounds=12):
    for _ in range(rounds):
        if await dispatch_once(sm) == 0:
            return


async def setup(s, owner):
    types = await ensure_activity_types(s)
    p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[
        pv.StageIn(name="جدید", default_probability=10), pv.StageIn(name="ارسال", default_probability=50),
        pv.StageIn(name="تحویل", default_probability=100, is_final=True)])
    st = {x.name: x for x in await pv.stages(s, p.id)}
    return types, p, st


async def person(s, mobile="09121110000", first="علی"):
    p, _, _ = await ps.create_person(s, first_name=first, last_name="رضایی",
                                     phones=[ps.PhoneIn(mobile, "mobile", True, False)])
    return p


async def deal(s, p, st, owner, person_id=None, title="سفارش ۱"):
    it, _ = await pv.create_item(s, kind="deal", title=title, pipeline_id=p.id, stage_id=st.id, owner_id=owner.id,
                                 user=None, person_id=person_id)
    return it


def rule(name, trigger, actions, conditions=None, **kw):
    return AutomationRule(name=name, trigger=trigger, actions=actions, conditions=conditions, **kw)


# ======================================================== engine

async def test_stage_change_rule_with_conditions(sm, make_user):
    owner = await make_user("a1@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        r = rule("پیگیری", {"type": "stage_changed", "to_stage_id": str(st["ارسال"].id)},
                 [{"type": "create_activity", "type_id": str(types["تماس رضایت"].id), "title": "پیگیری {{deal.title}}",
                   "offset": {"value": 1, "unit": "days"}, "owner": {"rule": "item_owner"}}],
                 conditions={"field": "deal.amount", "cmp": "gte", "value": 100})
        s.add(r)
        a = await deal(s, p, st["جدید"], owner)
        b = await deal(s, p, st["جدید"], owner, title="کوچک")
        a.amount, b.amount = 500, 10
        await s.commit()
        await drain(sm)
        await pv.move_stage(s, a, st["ارسال"].id, user=None)
        await pv.move_stage(s, b, st["ارسال"].id, user=None)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        runs = (await s.execute(select(AutomationRun))).scalars().all()
        assert len(runs) == 1 and runs[0].status == "done"
        acts = (await s.execute(select(Activity).where(Activity.source == "automation"))).scalars().all()
        assert len(acts) == 1 and acts[0].title == "پیگیری سفارش ۱"


async def test_event_redelivery_is_idempotent(sm, make_user):
    owner = await make_user("a2@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        s.add(rule("n", {"type": "item_created", "entity": "deal"},
                   [{"type": "create_activity", "type_id": str(types["تماس جدید"].id)}]))
        await deal(s, p, st["جدید"], owner)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        from app.shared.models import OutboxEvent
        await s.execute(update(OutboxEvent).values(processed_at=None))
        await s.commit()
    await drain(sm)
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(AutomationRun))).scalar_one() == 1
        assert (await s.execute(select(func.count()).select_from(Activity).where(Activity.source == "automation"))).scalar_one() == 1


async def test_loop_guard_stops_ping_pong(sm, make_user):
    owner = await make_user("a3@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        s.add_all([
            rule("hi->low", {"type": "field_changed", "entity": "deal", "field": "priority", "to": "high"},
                 [{"type": "update_field", "field": "priority", "value": "low"}]),
            rule("low->hi", {"type": "field_changed", "entity": "deal", "field": "priority", "to": "low"},
                 [{"type": "update_field", "field": "priority", "value": "high"}])])
        it = await deal(s, p, st["جدید"], owner)
        await s.commit()
        await drain(sm)
        await pv.update_item(s, it, {"priority": "high"}, user=None)
        await s.commit()
    await drain(sm, 30)
    async with sm() as s:
        runs = (await s.execute(select(AutomationRun))).scalars().all()
        assert any(r.status == "skipped" and r.log[0].get("skipped") == "loop_guard" for r in runs)
        assert len(runs) <= 8


async def test_wait_resume_snapshot_and_disable(sm, make_user):
    owner = await make_user("a4@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        act = [{"type": "wait", "amount": 2, "unit": "hours"},
               {"type": "create_activity", "type_id": str(types["تماس جدید"].id), "title": "نسخه قدیم"}]
        r = rule("w", {"type": "item_created", "entity": "deal"}, act)
        s.add(r)
        await deal(s, p, st["جدید"], owner)
        await s.commit()
        rid = r.id
    await drain(sm)
    async with sm() as s:
        run = (await s.execute(select(AutomationRun))).scalar_one()
        assert run.status == "waiting" and run.current_step == 1
        r = await s.get(AutomationRule, rid)
        r.actions = [{"type": "create_activity", "type_id": str(types["تماس جدید"].id), "title": "نسخه جدید"}]
        r.version += 1
        await s.commit()
        assert await engine.resume_due(s, utcnow() + timedelta(hours=1)) == 0
        assert await engine.resume_due(s, utcnow() + timedelta(hours=3)) == 1
        await s.commit()
    async with sm() as s:
        a = (await s.execute(select(Activity).where(Activity.source == "automation"))).scalar_one()
        assert a.title == "نسخه قدیم"                                 # the run kept its own snapshot
    # disabling cancels waiting runs
    async with sm() as s:
        owner2 = (await s.execute(select(PipelineItem))).scalars().first()
        r2 = rule("w2", {"type": "item_created", "entity": "deal"}, act)
        s.add(r2)
        await s.flush()
        await engine.start_run(s, r2, dedupe_key="manual", entity_key="deal", entity_id=owner2.id, payload={}, depth=0,
                               fire_at=utcnow())
        await engine.cancel_waiting(s, r2.id, "rule_disabled")
        await s.commit()
        run = (await s.execute(select(AutomationRun).where(AutomationRun.rule_id == r2.id))).scalar_one()
        assert run.status == "cancelled"


async def test_wait_until_condition_with_timeout(sm, make_user):
    owner = await make_user("a5@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        until = {"field": "deal.title", "cmp": "contains", "value": "تایید"}
        s.add(rule("u", {"type": "item_created", "entity": "deal"},
                   [{"type": "wait", "until": until, "timeout": {"value": 1, "unit": "days"}, "on_timeout": "stop"},
                    {"type": "create_activity", "type_id": str(types["تماس جدید"].id)}]))
        it = await deal(s, p, st["جدید"], owner)
        await s.commit()
        iid = it.id
    await drain(sm)
    async with sm() as s:
        assert await engine.resume_due(s, utcnow() + timedelta(minutes=2)) == 1       # not met: stays waiting
        it = await s.get(PipelineItem, iid)
        it.title = "تایید شده"
        await s.flush()
        assert await engine.resume_due(s, utcnow() + timedelta(minutes=4)) == 1
        await s.commit()
        run = (await s.execute(select(AutomationRun))).scalar_one()
        assert run.status == "done"
        assert (await s.execute(select(func.count()).select_from(Activity).where(Activity.source == "automation"))).scalar_one() == 1


async def test_time_trigger_watermark_no_duplicates_and_catch_up(sm, make_user):
    owner = await make_user("a6@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        it = await deal(s, p, st["جدید"], owner)
        close = jalali.tehran_today() + timedelta(days=5)
        it.expected_close_date = close
        r = rule("close", {"type": "time_based", "source": "deal.expected_close_date", "value": 3, "unit": "days",
                           "direction": "before", "at": "09:00"},
                 [{"type": "create_activity", "type_id": str(types["تماس پیگیری"].id), "title": "نزدیک بستن"}])
        s.add(r)
        await s.flush()
        fire = datetime.combine(close - timedelta(days=3), datetime.min.time().replace(hour=9), tzinfo=jalali.TEHRAN).astimezone(UTC)
        await engine.ensure_watermark(s, r.id, fire - timedelta(hours=10))
        await s.commit()
    async with sm() as s:
        assert await engine.run_time_triggers(s, fire - timedelta(hours=1)) == 0
        assert await engine.run_time_triggers(s, fire + timedelta(minutes=1)) == 1
        assert await engine.run_time_triggers(s, fire + timedelta(minutes=5)) == 0     # watermark: never twice
        await s.commit()
    # downtime: the worker was off for two days, the catch-up still fires exactly once
    async with sm() as s:
        r2 = rule("close2", {"type": "time_based", "source": "deal.expected_close_date", "value": 3, "unit": "days",
                             "direction": "before", "at": "09:00"},
                  [{"type": "create_activity", "type_id": str(types["تماس پیگیری"].id), "title": "دوم"}])
        s.add(r2)
        await s.flush()
        await engine.ensure_watermark(s, r2.id, fire - timedelta(hours=10))
        await s.commit()
        assert await engine.run_time_triggers(s, fire + timedelta(days=2)) == 1
        assert await engine.run_time_triggers(s, fire + timedelta(days=2, hours=1)) == 0
        await s.commit()


async def test_birthday_trigger_is_annual(sm, make_user):
    owner = await make_user("a7@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        pe = await person(s)
        today = jalali.tehran_today()
        pe.birthday = today.replace(year=today.year - 30)
        r = rule("bd", {"type": "time_based", "source": "person.birthday", "value": 0, "unit": "days",
                        "direction": "before", "at": "00:30"},
                 [{"type": "notify", "to": "user", "user_id": str(owner.id), "text": "تولد {{person.first_name}}"}])
        s.add(r)
        await s.flush()
        start = datetime.combine(today, datetime.min.time(), tzinfo=jalali.TEHRAN).astimezone(UTC)
        await engine.ensure_watermark(s, r.id, start)
        await s.commit()
        assert await engine.run_time_triggers(s, start + timedelta(hours=2)) == 1
        await s.commit()


async def test_stale_marketing_sms_is_skipped(sm, make_user):
    owner = await make_user("a8@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        pe = await person(s)
        it = await deal(s, p, st["جدید"], owner, person_id=pe.id)
        line = SmsLine(name="خط", number="0912", driver="android_gateway", is_default=True,
                       driver_config={"local_url": "http://x"})
        s.add(line)
        await s.flush()
        r = rule("sms", {"type": "item_created", "entity": "deal"},
                 [{"type": "send_sms", "body": "سلام {{person.first_name}}", "marketing": True}])
        s.add(r)
        await s.flush()
        late = utcnow()
        run = await engine.start_run(s, r, dedupe_key="a", entity_key="deal", entity_id=it.id, payload={}, depth=0,
                                     fire_at=late - timedelta(hours=30), now=late)
        assert run.log[0]["output"]["skipped"] == "stale"
        fresh = await engine.start_run(s, r, dedupe_key="b", entity_key="deal", entity_id=it.id, payload={}, depth=0,
                                       fire_at=late - timedelta(hours=2), now=late)
        assert "message_id" in fresh.log[0]["output"]
        await s.commit()


async def test_dry_run_has_no_side_effects(sm, make_user):
    owner = await make_user("a9@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        it = await deal(s, p, st["جدید"], owner)
        await s.commit()
        out = await engine.dry_run(s, {"name": "t", "trigger": {"type": "item_created", "entity": "deal"},
                                       "conditions": None,
                                       "actions": [{"type": "create_activity", "type_id": str(types["تماس جدید"].id),
                                                    "offset": {"value": 2, "unit": "hours"}},
                                                   {"type": "move_stage", "stage_id": str(st["ارسال"].id)}]},
                                   "deal", it.id, None)
        assert out["conditions_match"] and len(out["steps"]) == 2 and "due" in out["steps"][0]["detail"]
        assert (await s.execute(select(func.count()).select_from(Activity))).scalar_one() == 0
        assert (await s.get(PipelineItem, it.id)).stage_id == st["جدید"].id


async def test_retry_then_fail_notifies_owner(sm, make_user, monkeypatch):
    owner = await make_user("a10@x.com")
    from app.modules.sms import service as sms_svc
    monkeypatch.setattr(sms_svc, "safe_url", lambda u: True)

    async def boom(*a, **k):
        return 503, {}
    monkeypatch.setattr(sms_svc, "HTTP", boom)
    async with sm() as s:
        types, p, st = await setup(s, owner)
        it = await deal(s, p, st["جدید"], owner)
        r = rule("hook", {"type": "item_created", "entity": "deal"},
                 [{"type": "call_webhook", "url": "https://example.com/h", "body": {"t": "{{deal.title}}"}}],
                 created_by=owner.id)
        s.add(r)
        await s.flush()
        run = await engine.start_run(s, r, dedupe_key="x", entity_key="deal", entity_id=it.id, payload={}, depth=0,
                                     fire_at=utcnow())
        assert run.status == "waiting" and run.attempts == 1
        now = utcnow()
        for i in range(5):
            now += timedelta(hours=2)
            await engine.resume_due(s, now)
        await s.refresh(run)
        assert run.status == "failed"
        from app.shared.models import Notification
        assert (await s.execute(select(func.count()).select_from(Notification))).scalar_one() >= 1
        await s.commit()


# ======================================================== cadence

async def mk_cadence(s, types, st_name_stage, steps, **kw):
    t = CadenceTemplate(name="کادنس", steps=steps, **kw)
    s.add(t)
    await s.flush()
    st_name_stage.cadence_template_id = t.id
    return t


async def test_cadence_creates_chain_and_cancels_on_exit(sm, make_user):
    owner = await make_user("c1@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        await mk_cadence(s, types, st["جدید"], [
            {"activity_type_id": str(types["تماس جدید"].id), "offset": {"value": 0, "unit": "minutes"}},
            {"activity_type_id": str(types["ارسال محصول"].id), "offset": {"value": 2, "unit": "days"}},
            {"activity_type_id": str(types["تماس رضایت"].id), "offset": {"value": 3, "unit": "business_days"},
             "time_of_day": "10:30", "requires_result": True}])
        pe = await person(s)
        it = await deal(s, p, st["جدید"], owner, person_id=pe.id)
        await s.commit()
        iid = it.id
    await drain(sm)
    async with sm() as s:
        acts = (await s.execute(select(Activity).where(Activity.item_id == iid).order_by(Activity.due_at))).scalars().all()
        assert len(acts) == 3 and all(a.source == "cadence" and a.owner_id == owner.id for a in acts)
        assert acts[2].requires_result and acts[2].due_time.strftime("%H:%M") == "10:30"
        assert acts[2].due_date.weekday() != 4                       # never lands on Friday
        it = await s.get(PipelineItem, iid)
        await pv.move_stage(s, it, st["ارسال"].id, user=None)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        left = (await s.execute(select(func.count()).select_from(Activity).where(
            Activity.item_id == iid, Activity.deleted_at.is_(None)))).scalar_one()
        assert left == 0
        assert (await s.execute(select(CadenceRun.status))).scalars().all() == ["cancelled"]


async def test_cadence_is_idempotent_on_redelivery(sm, make_user):
    owner = await make_user("c2@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        await mk_cadence(s, types, st["جدید"], [{"activity_type_id": str(types["تماس جدید"].id)}])
        await deal(s, p, st["جدید"], owner)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        from app.shared.models import OutboxEvent
        await s.execute(update(OutboxEvent).values(processed_at=None))
        await s.commit()
    await drain(sm)
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(Activity).where(Activity.source == "cadence"))).scalar_one() == 1


async def test_cadence_deferred_step_waits_for_condition_and_sms_completes_activity(sm, make_user):
    owner = await make_user("c3@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        line = SmsLine(name="خط", number="0912", driver="android_gateway", is_default=True,
                       driver_config={"local_url": "http://x"})
        s.add(line)
        stt = await ss.get_settings(s)
        stt.quiet_start = stt.quiet_end = "00:00"
        await s.flush()
        fake = drivers.FakeDriver()
        drivers.OVERRIDES[line.id] = fake
        tpl = SmsTemplate(title="پ۲", kind="stage_message", body="کد: {{deal.title}}")
        s.add(tpl)
        await s.flush()
        await mk_cadence(s, types, st["ارسال"], [
            {"activity_type_id": str(types["پیامک ۲"].id), "sms_template_id": str(tpl.id), "sms_mode": "auto",
             "condition": {"field": "deal.title", "cmp": "contains", "value": "رهگیری"}, "defer_until_condition": True}])
        pe = await person(s)
        it = await deal(s, p, st["جدید"], owner, person_id=pe.id)
        await s.commit()
        iid = it.id
        await pv.move_stage(s, it, st["ارسال"].id, user=None)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(Activity).where(Activity.source == "cadence"))).scalar_one() == 0
        it = await s.get(PipelineItem, iid)
        await pv.update_item(s, it, {"title": "سفارش رهگیری ۱۲۳"}, user=None)
        await s.commit()
    await drain(sm)                                                  # deal.updated releases the deferred step
    async with sm() as s:
        a = (await s.execute(select(Activity).where(Activity.source == "cadence"))).scalar_one()
        assert not a.done
        msg = (await s.execute(select(SmsMessage))).scalar_one()
        assert msg.status == "queued" and "رهگیری" in msg.body
        await ss.run_all_lines(s)                                    # sends the queued message
        await s.commit()
    await drain(sm)
    async with sm() as s:
        a = (await s.execute(select(Activity).where(Activity.source == "cadence"))).scalar_one()
        assert a.done


async def test_cadence_manual_batch_goes_to_review_batch(sm, make_user):
    owner = await make_user("c4@x.com")
    async with sm() as s:
        types, p, st = await setup(s, owner)
        s.add(SmsLine(name="خط", number="0912", driver="android_gateway", is_default=True,
                      driver_config={"local_url": "http://x"}))
        tpl = SmsTemplate(title="پ۱", kind="stage_message", body="سلام {{person.first_name}}")
        s.add(tpl)
        await s.flush()
        await mk_cadence(s, types, st["جدید"], [{"activity_type_id": str(types["پیامک ۱"].id),
                                                 "sms_template_id": str(tpl.id), "sms_mode": "manual_batch"}])
        pe = await person(s)
        await deal(s, p, st["جدید"], owner, person_id=pe.id)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        m = (await s.execute(select(SmsMessage))).scalar_one()
        assert m.status == "pending_review" and m.batch_id is not None


# ======================================================== assignment

async def team_of(s, users, weights=None):
    t = Team(name="فروش")
    s.add(t)
    await s.flush()
    for i, u in enumerate(users):
        s.add(TeamMember(team_id=t.id, user_id=u.id, weight=(weights or [1] * len(users))[i]))
    await s.flush()
    return t


async def mk_rule(s, team, **kw):
    kw.setdefault("name", "r")
    r = AssignmentRule(target_type="team", target_id=team.id, **kw)
    s.add(r)
    await s.flush()
    return r


async def count_owners(sm, p, st, n, creator):
    out = {}
    async with sm() as s:
        for i in range(n):
            await deal(s, p, st, creator, title=f"d{i}")
        await s.commit()
    await drain(sm, 40)
    async with sm() as s:
        for o, c in (await s.execute(select(PipelineItem.owner_id, func.count()).group_by(PipelineItem.owner_id))).all():
            out[o] = c
    return out


async def test_round_robin_is_fair(sm, make_user):
    us = [await make_user(f"rr{i}@x.com") for i in range(4)]
    async with sm() as s:
        types, p, st = await setup(s, us[0])
        await mk_rule(s, await team_of(s, us))
        await s.commit()
    out = await count_owners(sm, p, st["جدید"], 100, us[0])
    assert sorted(out.values()) == [25, 25, 25, 25]


async def test_weighted_distribution(sm, make_user):
    us = [await make_user(f"w{i}@x.com") for i in range(2)]
    async with sm() as s:
        types, p, st = await setup(s, us[0])
        await mk_rule(s, await team_of(s, us, [3, 1]), method="weighted")
        await s.commit()
    out = await count_owners(sm, p, st["جدید"], 40, us[0])
    assert sorted(out.values()) == [10, 30]


async def test_least_open_attendance_cap_fallback_and_preview(sm, make_user):
    us = [await make_user(f"l{i}@x.com") for i in range(3)]
    async with sm() as s:
        types, p, st = await setup(s, us[0])
        team = await team_of(s, us)
        # u0 already has 2 open deals, u1 has 1
        for u, n in ((us[0], 2), (us[1], 1)):
            for i in range(n):
                await deal(s, p, st["جدید"], u, title=f"pre{u.id}{i}")
        r = await mk_rule(s, team, method="least_open", applies_on="created")
        await s.commit()
        await drain(sm)
        async def ptr_state():
            return (await s.execute(select(assignment.AssignmentPointer.state, assignment.AssignmentPointer.last_user_id))).all()
        before = await ptr_state()
        prev = await assignment.preview(s, r, 3)
        assert prev[0]["user_id"] == str(us[2].id)
        assert await ptr_state() == before                                              # preview never moves the pointer
        # attendance: u2 is absent -> u1 (fewest of the rest)
        class Absent(assignment.AttendanceProvider):
            async def is_present(self, session, user_id, at):
                return user_id != us[2].id
        assignment.set_attendance_provider(Absent())
        try:
            r.respect_attendance = True
            await s.flush()
            it = await deal(s, p, st["جدید"], us[0], title="نو")
            await assignment.assign(s, it, {"created"})
            assert it.owner_id == us[1].id
            # cap: everybody present is at the cap -> fallback
            r.max_open_per_user, r.fallback_user_id = 1, us[0].id
            await s.flush()
            it2 = await deal(s, p, st["جدید"], us[1], title="نو۲")
            await assignment.assign(s, it2, {"created"})
            assert it2.owner_id == us[0].id
        finally:
            assignment.set_attendance_provider(None)


async def test_conditions_order_and_owner_change_moves_cadence_activities(sm, make_user):
    us = [await make_user(f"o{i}@x.com") for i in range(2)]
    async with sm() as s:
        types, p, st = await setup(s, us[0])
        await mk_cadence(s, types, st["جدید"], [{"activity_type_id": str(types["تماس جدید"].id)}])
        team = await team_of(s, [us[1]])
        await mk_rule(s, team, name="vip", order=0, conditions={"field": "deal.title", "cmp": "contains", "value": "ویژه"})
        await s.commit()
        a = await deal(s, p, st["جدید"], us[0], title="سفارش ویژه")
        b = await deal(s, p, st["جدید"], us[0], title="عادی")
        await s.commit()
        aid, bid = a.id, b.id
    await drain(sm, 30)
    async with sm() as s:
        assert (await s.get(PipelineItem, aid)).owner_id == us[1].id
        assert (await s.get(PipelineItem, bid)).owner_id == us[0].id          # no rule matched: owner kept
        act = (await s.execute(select(Activity).where(Activity.item_id == aid))).scalar_one()
        assert act.owner_id == us[1].id                                       # planned activity followed the owner


# ======================================================== API

async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_rule_api_validation_and_runs(client, sm, make_user):
    await make_user("adm@x.com", role="owner")
    h = await login(client, "adm@x.com")
    bad = await client.post("/api/v1/automation/rules", headers=h, json={"name": "x", "trigger": {"type": "nope"}, "actions": []})
    assert bad.status_code == 422
    async with sm() as s:
        types = await ensure_activity_types(s)
        await s.commit()
        tid = str(types["تماس جدید"].id)
    ok = await client.post("/api/v1/automation/rules", headers=h, json={
        "name": "ساخت", "trigger": {"type": "item_created", "entity": "deal"},
        "actions": [{"type": "create_activity", "type_id": tid}]})
    assert ok.status_code == 201 and "فعالیت" in ok.json()["summary"]
    meta = (await client.get("/api/v1/automation/meta", headers=h)).json()
    assert any(a["type"] == "send_sms" for a in meta["actions"]) and meta["time_sources"]
    assert (await client.get("/api/v1/automation/runs", headers=h)).json()["total"] == 0
    await make_user("plain@x.com", perms=[])
    h2 = await login(client, "plain@x.com")
    assert (await client.get("/api/v1/automation/rules", headers=h2)).status_code == 403
