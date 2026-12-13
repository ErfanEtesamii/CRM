"""SPEC 12.1 / 12.2: web forms (spam, dedupe, UTM, offline queue, webhook) and surveys (scoring, reward, low-score follow-up, NPS)."""
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.club import service as club
from app.modules.club.models import ClubMember
from app.modules.forms import service as fsv
from app.modules.forms.models import FormSubmission, WebForm
from app.modules.identity.models import Team, TeamMember
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.people.models import Person
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem
from app.modules.sms import drivers, service as ss
from app.modules.sms.models import SmsLine, SmsMessage
from app.modules.surveys import service as sv
from app.modules.surveys.models import Survey, SurveyResponse
from app.shared.models import Notification


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def sms_env():
    drivers.OVERRIDES.clear()
    old = ss.INTERNET_CHECK

    async def up():
        return True
    ss.INTERNET_CHECK = up
    yield
    ss.INTERNET_CHECK = old
    drivers.OVERRIDES.clear()


async def mk_line(s):
    line = SmsLine(name="خط", number="09120000000", driver="android_gateway", send_interval_sec=0, is_default=True, driver_config={"local_url": "http://x"})
    s.add(line)
    st = await ss.get_settings(s)
    st.quiet_start = st.quiet_end = "00:00"
    await s.flush()
    drivers.OVERRIDES[line.id] = drivers.FakeDriver()
    return line


FIELDS = [
    {"key": "name", "label": "نام", "type": "text", "maps_to": "person.first_name", "required": True},
    {"key": "family", "label": "نام خانوادگی", "type": "text", "maps_to": "person.last_name"},
    {"key": "mobile", "label": "موبایل", "type": "phone", "maps_to": "person.mobile", "required": True},
    {"key": "need", "label": "نیاز شما", "type": "select", "maps_to": "note", "options": ["هدیه سازمانی", "خرید شخصی"]},
    {"key": "msg", "label": "توضیح", "type": "textarea", "maps_to": "note"},
]


async def mk_form(s, owner=None, **kw):
    pl = await pv.save_pipeline(s, kind="case", name="سرنخ‌های وب", stages_in=[pv.StageIn(name="جدید")])
    f = WebForm(name="تماس با ما", fields=fsv.validate_definition(FIELDS), target={"kind": "case", "pipeline_id": str(pl.id)},
                owner_rule={"mode": "fixed", "user_id": str(owner.id)} if owner else {}, webhook_secret="s3cret",
                webhook_mapping={"fields.name": "name", "fields.phone": "mobile", "fields.note": "msg"}, **kw)
    s.add(f)
    await s.flush()
    return f, pl


GOOD = {"name": "سارا", "family": "احمدی", "mobile": "۰۹۱۲۱۲۳۴۵۶۷", "need": "هدیه سازمانی", "msg": "۵۰ عدد جعبه می‌خواهم"}


async def count(s, model, *where):
    return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


# ============================================================ 12.1 forms

def test_definition_validation():
    with pytest.raises(Conflict):
        fsv.validate_definition([])
    with pytest.raises(Conflict):
        fsv.validate_definition([{"key": "a", "label": "x", "type": "select", "maps_to": "note"}])          # select without options
    with pytest.raises(Conflict):
        fsv.validate_definition([{"key": "a", "label": "x", "type": "text", "maps_to": "person.passport"}])
    ok = fsv.validate_definition([{"label": "نام", "type": "text", "maps_to": "person.first_name"}])
    assert ok[0]["key"] == "f1"


async def test_submit_end_to_end_creates_person_case_utm_owner(sm, make_user):
    owner = await make_user("owner1@x.com", role="manager")
    async with sm() as s:
        f, pl = await mk_form(s, owner)
        sub = await fsv.submit(s, f, GOOD, ip="1.1.1.1", utm={"utm_source": "google", "utm_campaign": "eid", "junk": "x"}, referrer="https://farazhonar.com/gifts")
        await s.commit()
        assert sub.status == "ok" and sub.utm == {"source": "google", "campaign": "eid"}
        p = await s.get(Person, sub.person_id)
        assert p.display_name == "سارا احمدی"
        it = await s.get(PipelineItem, sub.item_id)
        assert it.kind == "case" and it.pipeline_id == pl.id and it.person_id == p.id and it.owner_id == owner.id
        assert "UTM: source=google" in it.description and "farazhonar.com/gifts" in it.description and "۵۰ عدد" in it.description
        n = await count(s, ContactPhoneModel(), ContactPhoneModel().number_norm == "09121234567")
        assert n == 1                                                         # Persian digits normalised


def ContactPhoneModel():
    from app.modules.people.models import ContactPhone
    return ContactPhone


async def test_duplicate_person_reused(sm):
    async with sm() as s:
        f, _ = await mk_form(s)
        a = await fsv.submit(s, f, GOOD)
        b = await fsv.submit(s, f, {**GOOD, "name": "ساره", "msg": "درخواست دوم"})
        await s.commit()
        assert a.person_id == b.person_id and a.item_id != b.item_id
        assert await count(s, Person, Person.system_key.is_(None)) == 1
        assert await count(s, PipelineItem, PipelineItem.kind == "case") == 2


async def test_spam_blocked_without_creating_anything(sm):
    async with sm() as s:
        f, _ = await mk_form(s, captcha={"honeypot": True, "min_seconds": 3, "rate_per_hour": 2})
        h = await fsv.submit(s, f, GOOD, honeypot="http://spam")
        fast = await fsv.submit(s, f, GOOD, elapsed_seconds=0.4)
        await s.commit()
        assert h.status == "spam" and h.reason == "honeypot" and fast.reason == "too_fast"
        assert await count(s, Person) == 0 and await count(s, PipelineItem) == 0
        await fsv.submit(s, f, GOOD, ip="9.9.9.9", elapsed_seconds=10)
        await fsv.submit(s, f, {**GOOD, "mobile": "09121110000"}, ip="9.9.9.9", elapsed_seconds=10)
        with pytest.raises(Conflict):
            await fsv.submit(s, f, {**GOOD, "mobile": "09121110001"}, ip="9.9.9.9", elapsed_seconds=10)       # 3rd from the same IP within the hour


async def test_validation_errors_do_not_leave_submissions(sm):
    async with sm() as s:
        f, _ = await mk_form(s)
        for bad in ({**GOOD, "mobile": "123"}, {**GOOD, "name": ""}, {**GOOD, "need": "چیز دیگر"}):
            with pytest.raises(Conflict):
                await fsv.submit(s, f, bad)
        await s.commit()
        assert await count(s, FormSubmission) == 0 and await count(s, Person) == 0


async def test_offline_queue_sync_is_idempotent(sm):
    async with sm() as s:
        f, _ = await mk_form(s)
        first = await fsv.submit(s, f, GOOD, client_id="tab-1-0001")
        again = await fsv.submit(s, f, GOOD, client_id="tab-1-0001")        # the tablet retried after reconnecting
        await s.commit()
        assert first.id == again.id
        assert await count(s, PipelineItem, PipelineItem.kind == "case") == 1


async def test_club_join_and_confirmation_sms(sm):
    async with sm() as s:
        await club.get_program(s)
        await mk_line(s)
        f, _ = await mk_form(s, club_join=True, confirmation_sms="سلام {name}، درخواست شما ثبت شد")
        sub = await fsv.submit(s, f, GOOD)
        await s.commit()
        assert await count(s, ClubMember, ClubMember.person_id == sub.person_id) == 1
        assert any("درخواست شما ثبت شد" in m.body for m in (await s.execute(select(SmsMessage))).scalars())


async def test_public_routes_and_webhook(sm, client):
    async with sm() as s:
        f, _ = await mk_form(s)
        await s.commit()
        fid = str(f.id)
    d = (await client.get(f"/api/v1/forms-public/{fid}")).json()
    assert d["honeypot"] is True and "webhook_secret" not in d and len(d["fields"]) == 5
    ok = await client.post(f"/api/v1/forms-public/{fid}/submit", json={"values": GOOD, "elapsed_seconds": 9, "client_id": "c1"})
    assert ok.status_code == 200 and ok.json()["ok"] and "ثبت" in ok.json()["message"]
    bad = await client.post(f"/api/v1/forms-public/{fid}/submit", json={"values": {**GOOD, "mobile": "x"}})
    assert bad.status_code == 409
    js = (await client.get(f"/api/v1/forms-public/{fid}/embed.js")).text
    assert "iframe" in js and fid in js
    # webhook (Gravity Forms style): wrong secret refused, mapped fields accepted
    body = {"fields": {"name": "رضا", "phone": "09131234567", "note": "از طریق وبهوک"}, "entry_id": 77, "utm": {"utm_source": "gf"}}
    assert (await client.post(f"/api/v1/forms-public/{fid}/webhook", json=body)).status_code == 401
    assert (await client.post(f"/api/v1/forms-public/{fid}/webhook", json=body, headers={"X-Form-Secret": "nope"})).status_code == 401
    w = await client.post(f"/api/v1/forms-public/{fid}/webhook", json=body, headers={"X-Form-Secret": "s3cret"})
    assert w.status_code == 200
    w2 = await client.post(f"/api/v1/forms-public/{fid}/webhook", json=body, headers={"X-Form-Secret": "s3cret"})
    assert w2.json()["id"] == w.json()["id"]                                   # same entry_id -> same submission
    async with sm() as s:
        assert await count(s, FormSubmission, FormSubmission.status == "ok") == 2
        assert (await s.execute(select(FormSubmission).where(FormSubmission.client_id == "77"))).scalar_one().utm == {"source": "gf"}


async def test_builder_api_permissions(sm, make_user, client):
    own = await make_user("o@x.com", role="owner")
    plain = await make_user("u@x.com", role="user")
    from tests.conftest import PASSWORD

    async def hdr(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    h, hp = await hdr("o@x.com"), await hdr("u@x.com")
    async with sm() as s:
        pl = await pv.save_pipeline(s, kind="case", name="سرنخ", stages_in=[pv.StageIn(name="جدید")])
        await s.commit()
    body = {"name": "فرم", "fields": FIELDS, "target": {"kind": "case", "pipeline_id": str(pl.id)}}
    assert (await client.post("/api/v1/forms", json=body, headers=hp)).status_code == 403
    r = await client.post("/api/v1/forms", json=body, headers=h)
    assert r.status_code == 201 and r.json()["share_link"].endswith(f"/f/{r.json()['id']}") and "<script" in r.json()["embed_code"]
    assert (await client.post("/api/v1/forms", json={**body, "target": {"kind": "deal", "pipeline_id": str(pl.id)}}, headers=h)).status_code == 409   # pipeline kind mismatch


# ============================================================ 12.2 surveys

QUESTIONS = [
    {"id": "nps", "type": "nps", "label": "چقدر ما را پیشنهاد می‌دهید؟", "required": True},
    {"id": "csat", "type": "csat", "label": "رضایت کلی", "required": True},
    {"id": "who", "type": "staff", "label": "همکاری که کمک کرد"},
    {"id": "c", "type": "text", "label": "توضیح"},
]


async def mk_survey(s, **kw):
    sv_ = Survey(name="رضایت از خرید", questions=sv.validate_questions(QUESTIONS), **kw)
    s.add(sv_)
    await s.flush()
    return sv_


async def mk_person(s, mobile="09121110000"):
    p, _, _ = await ps.create_person(s, first_name="علی", last_name="رضایی", phones=[ps.PhoneIn(mobile, "mobile", True, False)])
    return p


def test_question_validation():
    with pytest.raises(Conflict):
        sv.validate_questions([{"id": "a", "type": "single", "label": "x", "options": ["فقط یکی"]}])
    with pytest.raises(Conflict):
        sv.validate_questions([{"id": "a", "type": "star", "label": "x"}])


async def test_send_link_sms_and_single_use(sm, make_user):
    staff = await make_user("st@x.com")
    async with sm() as s:
        await mk_line(s)
        p = await mk_person(s)
        survey = await mk_survey(s)
        link = await sv.send(s, survey, person_id=p.id, staff_user_id=staff.id)
        await s.commit()
        assert link.sent_at is not None
        msg = (await s.execute(select(SmsMessage))).scalars().one()
        assert sv.link_url(link) in msg.body
        r = await sv.submit(s, link.token, {"nps": 10, "csat": 5, "who": {"rating": 5}, "c": "عالی"})
        await s.commit()
        assert (r.nps, r.csat, r.staff_rating, r.staff_user_id, r.low_score, r.comment) == (10, 5, 5, staff.id, False, "عالی")
        with pytest.raises(Conflict):
            await sv.submit(s, link.token, {"nps": 1, "csat": 1})                     # second answer refused
        with pytest.raises(Conflict):
            await sv.submit(s, "nope", {})


async def test_validation_and_expiry(sm):
    async with sm() as s:
        p = await mk_person(s)
        survey = await mk_survey(s)
        link = await sv.create_link(s, survey, person_id=p.id)
        with pytest.raises(Conflict):
            await sv.submit(s, link.token, {"csat": 5})                                # nps required
        with pytest.raises(Conflict):
            await sv.submit(s, link.token, {"nps": 11, "csat": 5})
        with pytest.raises(Conflict):
            await sv.submit(s, link.token, {"nps": 5, "csat": 0})
        link.expires_at = utcnow() - timedelta(minutes=1)
        with pytest.raises(Conflict):
            await sv.submit(s, link.token, {"nps": 5, "csat": 5})


async def test_low_score_opens_followup_case_for_manager(sm, make_user):
    mgr, staff = await make_user("mgr@x.com", role="manager"), await make_user("st2@x.com")
    async with sm() as s:
        t = Team(name="فروش", manager_user_id=mgr.id)
        s.add(t)
        await s.flush()
        s.add(TeamMember(team_id=t.id, user_id=staff.id))
        p = await mk_person(s)
        survey = await mk_survey(s)
        link = await sv.create_link(s, survey, person_id=p.id, staff_user_id=staff.id)
        r = await sv.submit(s, link.token, {"nps": 3, "csat": 2, "who": {"rating": 1}, "c": "جواب نداد"})
        await s.commit()
        assert r.low_score and r.followup_item_id
        case = await s.get(PipelineItem, r.followup_item_id)
        assert case.kind == "case" and case.owner_id == mgr.id and case.person_id == p.id and "جواب نداد" in case.description
        assert await count(s, Notification, Notification.user_id == mgr.id) >= 1


async def test_reward_points_only_for_members(sm):
    async with sm() as s:
        await club.get_program(s)
        member = await mk_person(s, "09121110000")
        other = await mk_person(s, "09122220000")
        m = await club.ensure_member(s, member)
        base_pts = m.points_available
        survey = await mk_survey(s, reward_points=40)
        a = await sv.create_link(s, survey, person_id=member.id)
        b = await sv.create_link(s, survey, person_id=other.id)
        await sv.submit(s, a.token, {"nps": 9, "csat": 5})
        await sv.submit(s, b.token, {"nps": 9, "csat": 5})
        await s.commit()
        assert (await s.get(ClubMember, m.id)).points_available == base_pts + 40
        assert await count(s, ClubMember) == 1                                         # a non-member is not enrolled by a survey


async def test_nps_csat_staff_report_and_dashboard_widget(sm, make_user):
    st1, st2 = await make_user("a@x.com"), await make_user("b@x.com")
    async with sm() as s:
        survey = await mk_survey(s)
        data = [(10, 5, 5, st1), (9, 4, 4, st1), (8, 3, 3, st2), (2, 1, 1, st2), (5, 2, 2, st2)]
        for nps, csat, rating, st in data:
            p = await mk_person(s, f"0912{uuid.uuid4().int % 10**7:07d}")
            link = await sv.create_link(s, survey, person_id=p.id, staff_user_id=st.id)
            await sv.submit(s, link.token, {"nps": nps, "csat": csat, "who": {"rating": rating}})
        await s.commit()
        res = await sv.results(s, survey.id)
        # promoters: 10, 9 -> 2; detractors (<=6): 2, 5 -> 2; passives: 8 -> 1; NPS = (2-2)/5*100 = 0
        assert (res["responses"], res["promoters"], res["detractors"], res["passives"], res["nps"]) == (5, 2, 2, 1, 0.0)
        assert res["csat_avg"] == 3.0
        worst = res["staff"][0]
        assert worst["user_id"] == st2.id and worst["avg"] == 2.0 and worst["low"] == 2
        from app.shared import jalali
        today = jalali.tehran_today()
        unhappy = await sv.unhappy_by_staff(s, today - timedelta(days=1), today + timedelta(days=1))
        assert unhappy == [{"user": "b", "count": 2}]


async def test_public_survey_routes(sm, client):
    async with sm() as s:
        p = await mk_person(s)
        survey = await mk_survey(s)
        link = await sv.create_link(s, survey, person_id=p.id)
        await s.commit()
        tok = link.token
    g = (await client.get(f"/api/v1/survey-public/{tok}")).json()
    assert g["state"] == "open" and {q["type"] for q in g["questions"]} == {"nps", "csat", "staff", "text"}
    assert (await client.post(f"/api/v1/survey-public/{tok}", json={"answers": {"nps": 7}})).status_code == 409        # csat required
    ok = await client.post(f"/api/v1/survey-public/{tok}", json={"answers": {"nps": 9, "csat": 5}})
    assert ok.status_code == 200 and ok.json()["ok"]
    assert (await client.get(f"/api/v1/survey-public/{tok}")).json()["state"] == "used"
    assert (await client.get("/api/v1/survey-public/zzz")).status_code == 404
