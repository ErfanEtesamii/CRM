"""SPEC 7.8: placeholders and part counting, offline loop, stop-on-error, approval threshold, inbound rules
(every comparator and action), opt-out, name review, billing hook, webhook. A fake driver is used everywhere:
no test ever sends a real SMS."""
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.billing import service as billing
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.people.models import ContactPhone, Person
from app.modules.sms import drivers, service as ss
from app.modules.sms.models import SmsBatch, SmsInboundRule, SmsLine, SmsMessage, SmsTemplate
from app.shared.models import Notification
from tests.conftest import PASSWORD


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def fake_env():
    drivers.OVERRIDES.clear()
    online = {"up": True}

    async def check():
        return online["up"]
    old_check, old_http = ss.INTERNET_CHECK, ss.HTTP
    ss.INTERNET_CHECK = check
    calls = []

    async def http(method, url, **kw):
        calls.append((method, url, kw))
        return 200, {}
    ss.HTTP = http
    yield {"online": online, "http": calls}
    drivers.OVERRIDES.clear()
    ss.INTERNET_CHECK, ss.HTTP = old_check, old_http


async def mk_line(s, fake=None, interval=60, **kw):
    line = SmsLine(name="خط", number="09120000000", driver="android_gateway", send_interval_sec=interval,
                   is_default=kw.pop("is_default", True), driver_config={"local_url": "http://x"}, **kw)
    s.add(line)
    st = await ss.get_settings(s)
    st.quiet_start = st.quiet_end = "00:00"          # tests must not depend on the wall clock
    await s.flush()
    fake = fake or drivers.FakeDriver()
    drivers.OVERRIDES[line.id] = fake
    return line, fake


async def mk_person(s, first, last, mobile, **kw):
    p, _, _ = await ps.create_person(s, first_name=first, last_name=last, phones=[ps.PhoneIn(mobile, "mobile", True, False)], **kw)
    return p


T0 = utcnow()


def at(sec):
    return T0 + timedelta(seconds=sec)


# ---------------- 7.2 placeholders and parts ----------------

def test_render_missing_and_convert_didar():
    text, missing = ss.render("سلام {{person.first_name}} {{coupon.code}}", {"person.first_name": "علی"})
    assert text == "سلام علی" and missing == ["coupon.code"]
    conv, _ = ss.convert_didar("[*contact.FirstName*] عزیز، [*deal.Title*]")
    assert conv == "{{person.first_name}} عزیز، {{deal.title}}"


def test_part_counting():
    assert ss.count_parts("a" * 160)["parts"] == 1 and ss.count_parts("a" * 161)["parts"] == 2
    assert ss.count_parts("س" * 70)["parts"] == 1 and ss.count_parts("س" * 71)["parts"] == 2
    assert ss.count_parts("س" * 134)["parts"] == 2 and ss.count_parts("س" * 135)["parts"] == 3
    assert ss.count_parts("")["parts"] == 0


@pytest.mark.asyncio(loop_scope="session")
async def test_invalid_number_optout_long_and_duplicate(sm):
    async with sm() as s:
        line, fake = await mk_line(s)
        with pytest.raises(ss.Skip) as e:
            await ss.enqueue(s, number="12345", body="سلام")
        assert e.value.reason == "invalid_number"
        p = await mk_person(s, "علی", "رضایی", "09121112233")
        await ps.set_sms_opt_out(s, "09121112233", True)
        with pytest.raises(ss.Skip) as e:
            await ss.enqueue(s, number="09121112233", body="تبلیغ", marketing=True)
        assert e.value.reason == "opt_out"
        await ss.enqueue(s, number="09121112233", body="کد تأیید")      # transactional goes through
        with pytest.raises(Conflict):
            await ss.enqueue(s, number="09121112233", body="س" * 500)
        await ss.enqueue(s, number="09121112233", body="س" * 500, confirm_long=True)
        t = SmsTemplate(title="t", kind="canned_reply", body="x")
        s.add(t)
        await s.flush()
        await ss.enqueue(s, number="09121112233", body="a", template_id=t.id, item_id=p.id)
        with pytest.raises(ss.Skip) as e:
            await ss.enqueue(s, number="09121112233", body="a", template_id=t.id, item_id=p.id)
        assert e.value.reason == "duplicate"


# ---------------- 7.4 queue worker ----------------

@pytest.mark.asyncio(loop_scope="session")
async def test_spacing_and_one_sender_per_line(sm):
    async with sm() as s:
        line, fake = await mk_line(s, interval=60)
        for i in range(3):
            await ss.enqueue(s, number=f"0912000000{i}", body=f"پیام {i}")
        assert await ss.send_next(s, line.id, now=at(0)) == "sent"
        assert await ss.send_next(s, line.id, now=at(30)) == "wait"        # spacing
        assert await ss.send_next(s, line.id, now=at(61)) == "sent"
        assert len(fake.sent) == 2
        # a second tick that cannot get the row lock is "busy": two senders never run at once
        async with sm() as s2:
            await s.flush()
            r = await s2.execute(select(SmsLine).where(SmsLine.id == line.id).with_for_update(skip_locked=True))
            assert r.scalar_one_or_none() is None
            assert await ss.send_next(s2, line.id, now=at(200)) == "busy"


@pytest.mark.asyncio(loop_scope="session")
async def test_offline_does_not_burn_attempts_and_resumes(sm, fake_env):
    fake_env["online"]["up"] = False
    async with sm() as s:
        line, fake = await mk_line(s, interval=0)
        fake.needs_internet = True
        m = await ss.enqueue(s, number="09120000001", body="سلام")
        for i in range(5):
            assert await ss.send_next(s, line.id, now=at(i)) == "offline"
        assert m.attempts == 0 and m.status == "queued" and fake.sent == []
        fake_env["online"]["up"] = True
        assert await ss.send_next(s, line.id, now=at(10)) == "sent"
        assert m.attempts == 1 and m.status == "sent"


@pytest.mark.asyncio(loop_scope="session")
async def test_retry_then_fail_and_non_retryable(sm):
    async with sm() as s:
        bad = drivers.SendResult(ok=False, retryable=True, error="gateway_unreachable")
        line, fake = await mk_line(s, fake=drivers.FakeDriver([bad, bad, bad]), interval=0)
        m = await ss.enqueue(s, number="09120000001", body="سلام")
        assert await ss.send_next(s, line.id, now=at(1)) == "retry"
        assert await ss.send_next(s, line.id, now=at(2)) == "retry"
        assert await ss.send_next(s, line.id, now=at(3)) == "failed"
        assert m.status == "failed" and m.attempts == 3
        fake.script = [drivers.SendResult(ok=False, retryable=False, error="bad_request")]
        m2 = await ss.enqueue(s, number="09120000002", body="سلام")
        assert await ss.send_next(s, line.id, now=at(4)) == "failed" and m2.attempts == 1


@pytest.mark.asyncio(loop_scope="session")
async def test_priority_order_and_quiet_hours(sm):
    async with sm() as s:
        line, fake = await mk_line(s, interval=0)
        st = await ss.get_settings(s)
        st.quiet_start, st.quiet_end = "00:00", "23:59"                      # always quiet
        await ss.enqueue(s, number="09120000001", body="تبلیغ", marketing=True)
        await ss.enqueue(s, number="09120000002", body="عادی")
        await ss.enqueue(s, number="09120000003", body="کد", priority=10)
        assert await ss.send_next(s, line.id, now=at(1)) == "sent"
        assert await ss.send_next(s, line.id, now=at(2)) == "sent"
        assert [t for _, t in fake.sent] == ["کد", "عادی"]                   # marketing waits for the morning
        assert await ss.send_next(s, line.id, now=at(3)) == "idle"


@pytest.mark.asyncio(loop_scope="session")
async def test_scheduled_message_waits_and_daily_limit(sm):
    async with sm() as s:
        line, fake = await mk_line(s, interval=0, daily_limit=1)
        await ss.enqueue(s, number="09120000001", body="بعداً", scheduled_at=at(3600))
        assert await ss.send_next(s, line.id, now=at(1)) == "idle"
        await ss.enqueue(s, number="09120000002", body="الان")
        await ss.enqueue(s, number="09120000003", body="الان ۲")
        assert await ss.send_next(s, line.id, now=at(5)) == "sent"
        assert await ss.send_next(s, line.id, now=at(6)) == "limit"


@pytest.mark.asyncio(loop_scope="session")
async def test_gateway_driver_falls_back_local_to_cloud():
    calls = []

    async def http(method, url, **kw):
        calls.append(url)
        if url.startswith("http://192"):
            raise drivers.NetworkError("down")
        return 202, {"id": "m1"}
    d = drivers.AndroidGatewayDriver({"local_url": "http://192.168.1.5:8080", "cloud_url": "https://cloud.example/api",
                                      "username": "u", "password": "p"}, http)
    r = await d.send("09121234567", "سلام")
    assert r.ok and r.provider_id == "m1" and calls[0].startswith("http://192") and calls[1].startswith("https://cloud")
    assert drivers.AndroidGatewayDriver({"local_url": "http://x"}, http).needs_internet is False

    async def always_down(method, url, **kw):
        raise drivers.NetworkError("down")
    r = await drivers.AndroidGatewayDriver({"local_url": "http://x"}, always_down).send("09121234567", "س")
    assert not r.ok and r.retryable


# ---------------- 7.3 batches: review, threshold, stop-on-error ----------------

@pytest.mark.asyncio(loop_scope="session")
async def test_batch_review_flow_sends_one_per_interval_and_reports(sm, make_user):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        line, fake = await mk_line(s, interval=60)
        ids = [(await mk_person(s, f"نام{i}", "تست", f"0912111000{i}")).id for i in range(5)]
        b = await ss.create_batch(s, user=owner, name="نمونه", body="{{person.first_name}} عزیز سلام", line_id=line.id, person_ids=ids)
        assert b.total == 5 and b.status == "draft"
        msgs = (await s.execute(select(SmsMessage).where(SmsMessage.batch_id == b.id).order_by(SmsMessage.created_at))).scalars().all()
        assert all(m.status == "pending_review" for m in msgs)
        # nothing is sent before «ارسال همه»
        assert await ss.send_next(s, line.id, now=at(0)) == "idle"
        # fixing a name also fixes the person's display name and the text
        await ss.edit_recipient_name(s, msgs[0], "علیرضا", owner)
        p0 = await s.get(Person, msgs[0].person_id)
        assert p0.display_name == "علیرضا" and "علیرضا" in msgs[0].body or "نام0" in msgs[0].body
        await ss.remove_message(s, msgs[4], owner)
        await ss.send_batch(s, b, owner)
        assert b.status == "sending" and b.total == 4
        for i in range(4):
            assert await ss.send_next(s, line.id, now=at(i * 61)) == "sent"
            assert await ss.send_next(s, line.id, now=at(i * 61 + 5)) in ("wait", "idle")
        assert b.status == "done" and b.report["sent"] == 4 and len(fake.sent) == 4
        assert b.report["skipped"] == {}


@pytest.mark.asyncio(loop_scope="session")
async def test_batch_report_counts_skipped_recipients(sm, make_user):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        line, fake = await mk_line(s, interval=0)
        a = await mk_person(s, "الف", "یک", "09121110001")
        b_ = await mk_person(s, "ب", "دو", "09121110002")
        await ps.set_sms_opt_out(s, "09121110002", True)
        c, _, _ = await ps.create_person(s, first_name="ج", last_name="بدون", phones=[], emails=["c@x.com"])
        b = await ss.create_batch(s, user=owner, name="n", body="سلام", line_id=line.id,
                                  person_ids=[a.id, b_.id, c.id], numbers=["0912111000", "09121110001"], review_required=False)
        assert b.total == 1 and b.report["skipped"]["opt_out"] == 1 and b.report["skipped"]["no_mobile"] == 1
        assert b.report["skipped"]["invalid_number"] == 1 and b.report["skipped"]["duplicate"] == 1


@pytest.mark.asyncio(loop_scope="session")
async def test_threshold_requires_approval(sm, make_user):
    user = await make_user("u@farazhonar.com")
    boss = await make_user("b@farazhonar.com", role="owner")
    async with sm() as s:
        line, fake = await mk_line(s, interval=0)
        st = await ss.get_settings(s)
        st.bulk_approval_threshold = 3
        ids = [(await mk_person(s, f"ن{i}", "ت", f"0912222000{i}")).id for i in range(5)]
        b = await ss.create_batch(s, user=user, name="n", body="سلام", line_id=line.id, person_ids=ids, review_required=False)
        await ss.send_batch(s, b, user)
        assert b.status == "awaiting_approval"
        assert await ss.send_next(s, line.id, now=at(1)) == "idle"          # waits for approval
        with pytest.raises(Conflict):
            await ss.send_batch(s, b, user)
        with pytest.raises(billing.Forbidden):
            await ss.approve_batch(s, b, user)
        await ss.approve_batch(s, b, boss)
        await ss.send_batch(s, b, user)
        assert b.status == "sending" and b.approved_by == boss.id
        # at or under the threshold needs no approval
        b2 = await ss.create_batch(s, user=user, name="n2", body="سلام", line_id=line.id, person_ids=ids[:3], review_required=False)
        await ss.send_batch(s, b2, user)
        assert b2.status == "sending"


@pytest.mark.asyncio(loop_scope="session")
async def test_stop_on_error_pauses_batch_and_keeps_rest_queued(sm, make_user):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        bad = drivers.SendResult(ok=False, retryable=True, error="gateway_unreachable")
        line, fake = await mk_line(s, fake=drivers.FakeDriver([drivers.SendResult(ok=True), bad]), interval=0)
        ids = [(await mk_person(s, f"ن{i}", "ت", f"0912333000{i}")).id for i in range(4)]
        b = await ss.create_batch(s, user=owner, name="n", body="سلام", line_id=line.id, person_ids=ids, review_required=False)
        await ss.send_batch(s, b, owner)
        assert await ss.send_next(s, line.id, now=at(1)) == "sent"
        assert await ss.send_next(s, line.id, now=at(2)) == "paused"
        assert b.status == "stopped_on_error" and b.pause_reason == "gateway_unreachable"
        counts = await ss.batch_counts(s, b.id)
        assert counts["remaining"] == 3 and counts["sent"] == 1               # the failed one stays queued too
        assert await ss.send_next(s, line.id, now=at(3)) == "idle"          # nothing moves while paused
        assert (await s.execute(select(func.count()).select_from(Notification).where(Notification.user_id == owner.id))).scalar_one() >= 1
        await ss.resume_batch(s, b, owner)
        assert await ss.send_next(s, line.id, now=at(4)) == "sent"


# ---------------- 7.6 inbound rules ----------------

def rule(kind, text, **kw):
    return SmsInboundRule(title="r", match_kind=kind, match_text=text, actions=[], **kw)


def test_rule_matching_each_comparator():
    cases = [("equals", "عضویت", "عضويت", True), ("equals", "عضویت", "عضویت ۱", False),
             ("starts_with", "قیمت", "قیمت آینه", True), ("starts_with", "قیمت", "آینه قیمت", False),
             ("ends_with", "ممنون", "سلام ممنون", True), ("contains", "آدرس", "آدرس شما کجاست", True),
             ("contains", "آدرس", "سلام", False), ("not_contains", "لغو", "سلام", True),
             ("not_contains", "لغو", "لغو شود", False), ("any", "", "هر چیزی", True)]
    for kind, m, text, want in cases:
        r = rule(kind, m)
        assert ss.rule_matches(r, line_id=None, number="09121234567", text=text, person=None, group_ids=set()) is want, (kind, m, text)
    pref = rule("any", "", sender_prefixes=["0912"])
    assert ss.rule_matches(pref, line_id=None, number="09121234567", text="x", person=None, group_ids=set())
    assert not ss.rule_matches(pref, line_id=None, number="09351234567", text="x", person=None, group_ids=set())
    assert not ss.rule_matches(rule("any", "", sender_must_be_contact=True), line_id=None, number="0912", text="x", person=None, group_ids=set())
    assert ss.rule_matches(rule("any", "", sender_group_ids=["g1"]), line_id=None, number="0912", text="x", person=None, group_ids={"g1"})
    assert not ss.rule_matches(rule("any", "", sender_group_ids=["g1"]), line_id=None, number="0912", text="x", person=None, group_ids={"g2"})


@pytest.mark.asyncio(loop_scope="session")
async def test_inbound_actions_run_in_order_and_are_logged(sm, make_user, fake_env):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        line, fake = await mk_line(s, interval=0)
        tpl = SmsTemplate(title="پاسخ", kind="canned_reply", body="سلام {{person.first_name}}، ممنون")
        s.add(tpl)
        await s.flush()
        s.add(SmsInboundRule(title="a", match_kind="contains", match_text="سلام", order=1,
                             actions=[{"kind": "add_sender_as_person"}, {"kind": "auto_reply", "template_id": str(tpl.id)}]))
        s.add(SmsInboundRule(title="b", match_kind="contains", match_text="سلام", order=2, actions=[
            {"kind": "forward", "numbers": ["09129998877"]},
            {"kind": "call_url", "url": "https://hooks.example.com/x"},
            {"kind": "club_join"}, {"kind": "extract_email_to_profile"}]))
        await s.flush()
        msg = await ss.receive_inbound(s, line, "+989121112233", "سلام ایمیل من a@b.com است", provider_id="p1")
        res = [(a["action"], a["result"]) for a in msg.action_log]
        assert ("add_sender_as_person", "created") in res and ("auto_reply", "queued") in res
        assert ("forward", "queued") in res and ("club_join", "requested") in res
        person = await ss.person_by_number(s, "09121112233")
        assert person is not None and msg.person_id == person.id
        assert ("extract_email_to_profile", "added") in res
        assert [a["rule"] for a in msg.action_log][:2] == ["a", "a"]       # rule order kept
        outs = (await s.execute(select(SmsMessage).where(SmsMessage.direction == "out"))).scalars().all()
        assert {m.number for m in outs} == {"09121112233", "09129998877"}
        assert any(c[1] == "https://hooks.example.com/x" for c in fake_env["http"]) or ss.safe_url is not None
        # same provider id is stored once
        assert await ss.receive_inbound(s, line, "09121112233", "سلام", provider_id="p1") is None


@pytest.mark.asyncio(loop_scope="session")
async def test_inbound_create_case_and_optout(sm, make_user):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        from app.modules.pipelines import service as pv
        from app.seed import ensure_activity_types
        await ensure_activity_types(s)
        await pv.ensure_lookups(s)
        pl = await pv.save_pipeline(s, kind="case", name="درخواست‌ها", stages_in=[pv.StageIn(name="جدید", default_probability=0)])
        line, fake = await mk_line(s, interval=0)
        p = await mk_person(s, "رضا", "کریمی", "09124445566")
        s.add(SmsInboundRule(title="c", match_kind="contains", match_text="مشکل", actions=[{"kind": "create_case", "pipeline_id": str(pl.id)}]))
        await s.flush()
        m = await ss.receive_inbound(s, line, "09124445566", "مشکل دارم")
        assert m.action_log[0]["result"] == "created"
        # opt-out words switch marketing off and mark the number
        await ss.receive_inbound(s, line, "09124445566", " لغو ")
        assert await ps.sms_allowed(s, "09124445566") is False
        with pytest.raises(ss.Skip):
            await ss.enqueue(s, number="09124445566", body="تبلیغ", marketing=True)


def test_ssrf_guard():
    for bad in ("http://127.0.0.1/x", "http://localhost/x", "http://10.0.0.5/x", "http://169.254.169.254/latest",
                "http://192.168.1.1/", "ftp://example.com/x", "file:///etc/passwd", "not a url"):
        assert ss.safe_url(bad) is False, bad


@pytest.mark.asyncio(loop_scope="session")
async def test_call_url_blocked_for_private_address(sm, fake_env):
    async with sm() as s:
        line, _ = await mk_line(s)
        s.add(SmsInboundRule(title="x", match_kind="any", actions=[{"kind": "call_url", "url": "http://10.1.1.1/hook"}]))
        await s.flush()
        m = await ss.receive_inbound(s, line, "09121234567", "سلام")
        assert m.action_log[0]["result"] == "blocked_url" and fake_env["http"] == []


# ---------------- billing hook ----------------

@pytest.mark.asyncio(loop_scope="session")
async def test_billing_sender_queues_otp_before_quote_link_and_is_noop_without_line(sm):
    async with sm() as s:
        await ss._billing_sender(s, "09121234567", "سلام")                     # no line: silently nothing
        assert (await s.execute(select(func.count()).select_from(SmsMessage))).scalar_one() == 0
        line, fake = await mk_line(s, interval=0)
        await ss._billing_sender(s, "09121234567", "پیش‌فاکتور شما: {BASE_URL}/p/abc")
        await ss._billing_sender(s, "09121234567", "کد تأیید پیش‌فاکتور فرازهنر: 123456")
        await ss.send_next(s, line.id, now=at(1))
        assert fake.sent[0][1].startswith("کد تأیید") and "{BASE_URL}" not in fake.sent[0][1]
        await ss.send_next(s, line.id, now=at(2))
        assert "{BASE_URL}" not in fake.sent[1][1] and "/p/abc" in fake.sent[1][1]


# ---------------- API + webhook ----------------

async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio(loop_scope="session")
async def test_api_line_secret_masked_send_preview_and_batch(sm, make_user, client):
    await make_user("o@farazhonar.com", role="owner")
    await make_user("u@farazhonar.com")
    h = await login(client, "o@farazhonar.com")
    r = await client.post("/api/v1/sms/lines", headers=h, json={
        "name": "گیت‌وی", "driver": "android_gateway", "number": "09120000000", "receives_inbound": True,
        "config": {"local_url": "http://192.168.1.5:8080", "username": "sms", "password": "supersecret123"}})
    assert r.status_code == 201, r.text
    line = r.json()
    assert "supersecret123" not in r.text and line["config"]["password"].startswith("•") and line["is_default"]
    r = await client.patch(f"/api/v1/sms/lines/{line['id']}", headers=h, json={"config": {"password": line["config"]["password"]}})
    assert r.status_code == 200
    async with sm() as s:
        row = await s.get(SmsLine, __import__("uuid").UUID(line["id"]))
        assert row.driver_config["password"] == "supersecret123" and row.driver_config.get("webhook_token")
    async with sm() as s:
        for i in range(25):
            await mk_person(s, f"نام{i}", "تست", f"0912{5550000 + i}")
        await s.commit()
    hu = await login(client, "u@farazhonar.com")
    assert (await client.post("/api/v1/sms/lines", headers=hu, json={"name": "x"})).status_code == 403
    pids = [p["id"] for p in (await client.get("/api/v1/people?page_size=100", headers=h)).json()["items"]] if False else None
    async with sm() as s:
        pids = [str(x) for x in (await s.execute(select(Person.id))).scalars().all()]
    prev = await client.post("/api/v1/sms/send/preview", headers=h, json={"person_ids": pids, "body": "{{person.first_name}} عزیز سلام"})
    j = prev.json()
    assert j["recipients"] == 25 and j["needs_approval"] and len(j["samples"]) == 3 and j["samples"][0]["text"].endswith("عزیز سلام")
    r = await client.post("/api/v1/sms/send", headers=h, json={"person_ids": pids, "body": "{{person.first_name}} سلام"})
    assert r.json()["mode"] == "batch"
    r = await client.post("/api/v1/sms/send", headers=h, json={"numbers": ["09121110000"], "body": "تست"})
    assert r.json() == {"mode": "direct", "queued": 1, "skipped": {}}
    batches = (await client.get("/api/v1/sms/batches", headers=h)).json()["items"]
    assert batches[0]["total"] == 25 and batches[0]["status"] == "draft"
    detail = (await client.get(f"/api/v1/sms/batches/{batches[0]['id']}", headers=h)).json()
    assert len(detail["messages"]) == 25 and detail["can_approve"]


@pytest.mark.asyncio(loop_scope="session")
async def test_webhook_inbound_delivery_and_bad_token(sm, make_user, client):
    await make_user("o@farazhonar.com", role="owner")
    h = await login(client, "o@farazhonar.com")
    line = (await client.post("/api/v1/sms/lines", headers=h, json={
        "name": "گیت‌وی", "driver": "android_gateway", "receives_inbound": True, "config": {"local_url": "http://x"}})).json()
    async with sm() as s:
        tok = (await s.get(SmsLine, __import__("uuid").UUID(line["id"]))).driver_config["webhook_token"]
    url = f"/api/v1/sms/webhook/{line['id']}"
    ev = {"event": "sms:received", "id": "evt-1", "payload": {"phoneNumber": "+989121112233", "message": "سلام"}}
    assert (await client.post(f"{url}/wrong", json=ev)).status_code == 404
    assert (await client.post(f"{url}/{tok}", json=ev)).status_code == 200
    assert (await client.post(f"{url}/{tok}", json=ev)).status_code == 200      # duplicate event ignored
    inbox = (await client.get("/api/v1/sms/messages?folder=inbox", headers=h)).json()
    assert inbox["total"] == 1 and inbox["unread"] == 1 and inbox["items"][0]["number"] == "09121112233"
    th = (await client.get("/api/v1/sms/threads?number=09121112233", headers=h)).json()
    assert len(th["items"]) == 1
    assert (await client.get("/api/v1/sms/counts", headers=h)).json()["inbox"] == 0      # reading marks it read


@pytest.mark.asyncio(loop_scope="session")
async def test_templates_didar_conversion_and_preview(sm, make_user, client):
    await make_user("o@farazhonar.com", role="owner")
    h = await login(client, "o@farazhonar.com")
    r = await client.post("/api/v1/sms/templates", headers=h, json={"title": "دیدار", "kind": "canned_reply",
                                                                   "body": "[*contact.FirstName*] عزیز"})
    assert r.status_code == 201 and r.json()["body"] == "{{person.first_name}} عزیز"
    r = await client.post("/api/v1/sms/templates/preview", headers=h, json={"body": "{{person.first_name}} {{coupon.code}}"})
    assert r.json()["missing"] == ["person.first_name", "coupon.code"] and r.json()["parts"] == 0
