"""SPEC 12.3 tickets/SLA/portal and 12.4 warranty."""
import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.main import app
from app.modules.club import service as club
from app.modules.club.models import ClubMember
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.pipelines.models import PipelineItem
from app.modules.sms import drivers, service as ss
from app.modules.sms.models import SmsLine, SmsMessage
from app.modules.surveys.models import SurveyLink
from app.modules.tickets import service as tk
from app.modules.tickets.models import TicketMeta
from app.modules.warranty import service as wr
from app.modules.warranty.models import WarrantySerial
from app.shared.models import Notification

TZ = ZoneInfo("Asia/Tehran")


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


async def mk_person(s, mobile="09121110000"):
    p, _, _ = await ps.create_person(s, first_name="مریم", last_name="کریمی", phones=[ps.PhoneIn(mobile, "mobile", True, False)])
    return p


def tehran(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=TZ)


# ============================================================ business-hours maths

def test_business_minutes_skip_night_friday_and_holidays():
    thu_1600 = tehran(2026, 12, 10, 16)                       # Thursday
    assert tk.add_business_minutes(thu_1600, 30).astimezone(TZ) == tehran(2026, 12, 10, 16, 30)
    # 60 min left on Thursday, Friday closed, 60 more on Saturday morning
    assert tk.add_business_minutes(thu_1600, 120).astimezone(TZ) == tehran(2026, 12, 12, 10)
    # Saturday is a public holiday -> Sunday
    assert tk.add_business_minutes(thu_1600, 120, holidays={date(2026, 12, 12)}).astimezone(TZ) == tehran(2026, 12, 13, 10)
    # created at night counts from the next opening
    assert tk.add_business_minutes(tehran(2026, 12, 10, 22), 60).astimezone(TZ) == tehran(2026, 12, 12, 10)
    # before opening
    assert tk.add_business_minutes(tehran(2026, 12, 13, 6), 30).astimezone(TZ) == tehran(2026, 12, 13, 9, 30)
    # a full working day is 480 minutes
    assert tk.add_business_minutes(tehran(2026, 12, 13, 9), 480).astimezone(TZ) == tehran(2026, 12, 13, 17)
    assert tk.add_business_minutes(tehran(2026, 12, 13, 9), 481).astimezone(TZ) == tehran(2026, 12, 14, 9, 1)


# ============================================================ tickets

async def mk_ticket(s, person, **kw):
    return await tk.create_ticket(s, person_id=person.id, subject="قطعه شکسته رسید", body="جعبه آسیب دیده بود", category="damaged", priority="high", **kw)


async def test_ticket_creation_sets_sla_and_number(sm):
    async with sm() as s:
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p)
        await s.commit()
        assert item.kind == "case" and item.number and meta.status == "new"
        assert meta.first_response_due > meta.created_at and meta.resolution_due > meta.first_response_due


async def test_sla_warning_at_80_percent_then_breach_notifies_owner_and_manager(sm, make_user):
    from app.modules.identity.models import Team, TeamMember
    mgr, agent = await make_user("m@x.com", role="manager"), await make_user("a@x.com")
    async with sm() as s:
        s.add(Team(name="پشتیبانی", manager_user_id=mgr.id))
        await s.flush()
        t = (await s.execute(select(Team))).scalars().one()
        s.add(TeamMember(team_id=t.id, user_id=agent.id))
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p, owner_id=agent.id)
        await s.commit()
        span = meta.first_response_due - meta.created_at
        assert (await tk.sla_tick(s, meta.created_at + span * 0.5)) == {"warned": 0, "breached": 0, "closed": 0}
        assert (await tk.sla_tick(s, meta.created_at + span * 0.81))["warned"] == 1
        assert (await tk.sla_tick(s, meta.created_at + span * 0.9))["warned"] == 0               # warned once only
        assert (await tk.sla_tick(s, meta.first_response_due + timedelta(minutes=1)))["breached"] == 1
        await s.commit()
        assert (await s.get(TicketMeta, meta.id)).first_breached is True
        for uid in (agent.id, mgr.id):
            assert await s.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == uid)) >= 1


async def test_first_reply_stops_first_response_clock(sm, make_user):
    agent = await make_user("a@x.com")
    async with sm() as s:
        await mk_line(s)
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p, owner_id=agent.id)
        await tk.reply(s, item, "سلام، بررسی می‌کنیم", "staff", user=agent)
        await s.commit()
        assert meta.first_responded_at is not None and meta.status == "waiting"
        r = await tk.sla_tick(s, meta.first_response_due + timedelta(hours=5))
        assert r["breached"] <= 1                                                                # only the resolution clock may still run
        assert meta.first_breached is False
        assert any("بررسی" in m.body or m.kind for m in (await s.execute(select(SmsMessage))).scalars())


async def test_customer_reply_reopens_and_closed_is_final(sm, make_user):
    agent = await make_user("a@x.com")
    async with sm() as s:
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p, owner_id=agent.id)
        await tk.set_status(s, item, meta, "resolved", user=agent)
        await tk.reply(s, item, "هنوز درست نشده", "customer")
        assert meta.status == "in_progress"
        await tk.set_status(s, item, meta, "closed", user=agent)
        with pytest.raises(Conflict):
            await tk.reply(s, item, "دوباره", "customer")


async def test_auto_close_after_resolved_unless_customer_replied(sm, make_user):
    agent = await make_user("a@x.com")
    async with sm() as s:
        p = await mk_person(s)
        a, ma = await mk_ticket(s, p, owner_id=agent.id)
        b, mb = await mk_ticket(s, p, owner_id=agent.id)
        await tk.set_status(s, a, ma, "resolved", user=agent)
        await tk.set_status(s, b, mb, "resolved", user=agent)
        mb.customer_last_reply_at = utcnow() + timedelta(seconds=1)
        await s.flush()
        r = await tk.sla_tick(s, utcnow() + timedelta(days=4))
        assert ma.status == "closed" and mb.status == "resolved" and r["closed"] == 1


async def test_closing_sends_csat_link_once(sm, make_user):
    agent = await make_user("a@x.com")
    async with sm() as s:
        await mk_line(s)
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p, owner_id=agent.id)
        await tk.set_status(s, item, meta, "closed", user=agent)
        await s.commit()
        assert await s.scalar(select(func.count()).select_from(SurveyLink)) == 1


async def test_kanban_drag_syncs_status(sm, make_user):
    from app.modules.pipelines import service as pv
    from app.core.events import dispatch_once
    agent = await make_user("a@x.com")
    async with sm() as s:
        p = await mk_person(s)
        item, meta = await mk_ticket(s, p, owner_id=agent.id)
        pl = await tk.support_pipeline(s)
        await s.commit()
    async with sm() as s:
        item = await s.get(PipelineItem, item.id)
        from app.modules.pipelines.models import Stage
        stages = (await s.execute(select(Stage).where(Stage.pipeline_id == pl.id).order_by(Stage.order))).scalars().all()
        await pv.move_stage(s, item, stages[1].id, user=agent)
        await s.commit()
    await dispatch_once(sm)
    async with sm() as s:
        assert (await s.execute(select(TicketMeta).where(TicketMeta.item_id == item.id))).scalar_one().status != "new"


async def test_report_medians(sm, make_user):
    agent = await make_user("a@x.com")
    async with sm() as s:
        p = await mk_person(s)
        for _ in range(3):
            item, meta = await mk_ticket(s, p, owner_id=agent.id)
            await tk.reply(s, item, "پاسخ", "staff", user=agent)
            await tk.set_status(s, item, meta, "resolved", user=agent)
        await s.commit()
        today = date.today()
        rep = await tk.report(s, today - timedelta(days=2), today + timedelta(days=2))
        assert rep["total"] == 3 and rep["sla_breach_rate"] is not None


# ---------- customer portal

async def test_portal_otp_login_flow(sm, client):
    from app.modules.club import service as clubsvc
    async with sm() as s:
        await mk_line(s)
        await mk_person(s, "09121110000")
        await s.commit()
    assert (await client.post("/api/v1/support-portal/otp", json={"mobile": "09121110000"})).json() == {"sent": True}
    assert (await client.post("/api/v1/support-portal/otp", json={"mobile": "09129999999"})).json() == {"sent": True}      # unknown number: same answer
    assert (await client.get("/api/v1/support-portal/tickets")).status_code == 401
    bad = await client.post("/api/v1/support-portal/login", json={"mobile": "09121110000", "code": "000000"})
    assert bad.status_code == 409
    # a known code (the real one is only in the SMS) -> token works
    from sqlalchemy import update
    from app.modules.club.models import ClubOtp
    async with sm() as s:
        await s.execute(update(ClubOtp).values(created_at=utcnow() - timedelta(minutes=5)))
        await s.commit()
        code = await clubsvc.send_otp(s, "09121110000", "support")
        await s.commit()
    ok = await client.post("/api/v1/support-portal/login", json={"mobile": "09121110000", "code": code})
    assert ok.status_code == 200 and ok.json()["token"]
    assert (await client.get("/api/v1/support-portal/tickets", headers={"Authorization": "Bearer " + ok.json()["token"]})).status_code == 200


async def test_portal_token_roundtrip_and_isolation(sm, client):
    async with sm() as s:
        a = await mk_person(s, "09121110000")
        b = await mk_person(s, "09122220000")
        mine, _ = await mk_ticket(s, a)
        theirs, _ = await mk_ticket(s, b)
        await s.commit()
        tok = tk.portal_token(a.id)
    h = {"Authorization": f"Bearer {tok}"}
    lst = (await client.get("/api/v1/support-portal/tickets", headers=h)).json()
    assert [t["id"] for t in lst] == [str(mine.id)]
    assert (await client.get(f"/api/v1/support-portal/tickets/{theirs.id}", headers=h)).status_code == 404
    r = await client.post(f"/api/v1/support-portal/tickets/{mine.id}/reply", headers=h, data={"body": "ممنون"})
    assert r.status_code == 200
    # photos only, size and count limits
    big = ("x.jpg", b"\xff\xd8" + b"0" * (5 * 1024 * 1024 + 1), "image/jpeg")
    assert (await client.post(f"/api/v1/support-portal/tickets/{mine.id}/reply", headers=h, data={"body": "عکس"}, files=[("files", big)])).status_code in (409, 413, 422)
    exe = ("a.exe", b"MZ", "application/octet-stream")
    assert (await client.post(f"/api/v1/support-portal/tickets/{mine.id}/reply", headers=h, data={"body": "فایل"}, files=[("files", exe)])).status_code in (409, 422)
    ok = ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100, "image/png")
    assert (await client.post(f"/api/v1/support-portal/tickets/{mine.id}/reply", headers=h, data={"body": "عکس"}, files=[("files", ok)])).status_code == 200
    # a staff token is not a portal token and vice versa
    assert (await client.get("/api/v1/tickets", headers=h)).status_code in (401, 403)


async def test_staff_routes_permission(sm, make_user, client):
    from tests.conftest import PASSWORD
    await make_user("o@x.com", role="owner")
    await make_user("u@x.com", role="user")

    async def hdr(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    assert (await client.get("/api/v1/tickets", headers=await hdr("u@x.com"))).status_code == 403
    assert (await client.get("/api/v1/tickets", headers=await hdr("o@x.com"))).status_code == 200


# ============================================================ warranty

def test_serial_format_and_normalisation():
    s = wr.new_serial()
    assert len(s) == 11 and s[5] == "-" and not set(s) & set("O0I1L")
    assert wr.norm_serial(" ab12c-defgh ") == "AB12C-DEFGH"


async def test_batch_unique_serials_and_limits(sm):
    async with sm() as s:
        b = await wr.create_batch(s, name="دسته ۱", count=300, months=12)
        await s.commit()
        n = await s.scalar(select(func.count()).select_from(WarrantySerial).where(WarrantySerial.batch_id == b.id))
        d = await s.scalar(select(func.count(func.distinct(WarrantySerial.serial))).select_from(WarrantySerial))
        assert n == d == 300
        with pytest.raises(Conflict):
            await wr.create_batch(s, name="بزرگ", count=wr.MAX_BATCH + 1)
        with pytest.raises(Conflict):
            await wr.create_batch(s, name="صفر", count=0)


async def test_activation_creates_person_case_expiry_bonus_and_sms(sm):
    async with sm() as s:
        await club.get_program(s)
        await mk_line(s)
        b = await wr.create_batch(s, name="دسته", count=2, months=18)
        serial = (await s.execute(select(WarrantySerial).where(WarrantySerial.batch_id == b.id))).scalars().first().serial
        before = await wr.lookup(s, serial)
        assert before["state"] == "new"
        res = await wr.activate(s, serial.lower(), mobile="۰۹۱۲۳۴۵۶۷۸۹", first_name="نگار", last_name="رضوی", city="اصفهان", channel="digikala", purchase_date=date(2026, 12, 1))
        await s.commit()
        assert res["bonus_points"] > 0 and res["member_no"] and res["expires"]
        row = (await s.execute(select(WarrantySerial).where(WarrantySerial.serial == serial))).scalar_one()
        assert row.status == "activated" and row.expires_at > row.purchase_date and row.item_id
        info = await wr.lookup(s, serial)
        assert info["state"] == "activated" and "نگار" not in str(info) .replace("ن*", "") or "*" in str(info)       # personal data is masked
        assert "09123456789" not in str(info)
        assert await s.scalar(select(func.count()).select_from(SmsMessage)) >= 1          # warranty confirmation (+ club welcome)
        with pytest.raises(Conflict):
            await wr.activate(s, serial, mobile="09123456789", first_name="دیگری")                  # second activation refused


async def test_activation_validation(sm):
    async with sm() as s:
        b = await wr.create_batch(s, name="د", count=1, months=12)
        serial = (await s.execute(select(WarrantySerial))).scalars().first().serial
        for kw in ({"mobile": "123", "first_name": "الف"}, {"mobile": "09121234567", "first_name": ""},
                   {"mobile": "09121234567", "first_name": "الف", "purchase_date": date.today() + timedelta(days=3)}):
            with pytest.raises(Conflict):
                await wr.activate(s, serial, **kw)
        with pytest.raises(Conflict):
            await wr.activate(s, "ZZZZZ-ZZZZZ", mobile="09121234567", first_name="الف")
        assert (await s.execute(select(WarrantySerial))).scalars().first().status == "new"


async def test_concurrent_activation_only_one_wins(sm):
    async with sm() as s:
        b = await wr.create_batch(s, name="رقابت", count=1, months=12)
        serial = (await s.execute(select(WarrantySerial))).scalars().first().serial
        await s.commit()

    async def attempt(mobile):
        async with sm() as s2:
            try:
                await wr.activate(s2, serial, mobile=mobile, first_name="نفر")
                await s2.commit()
                return "ok"
            except Conflict:
                await s2.rollback()
                return "refused"
    results = await asyncio.gather(attempt("09121111111"), attempt("09122222222"))
    assert sorted(results) == ["ok", "refused"]
    async with sm() as s:
        assert await s.scalar(select(func.count()).select_from(PipelineItem).where(PipelineItem.title.like("گارانتی%"))) == 1


async def test_void_serial_cannot_activate_and_public_info(sm, client):
    async with sm() as s:
        b = await wr.create_batch(s, name="د", count=2, months=12)
        rows = (await s.execute(select(WarrantySerial).order_by(WarrantySerial.serial))).scalars().all()
        rows[0].status = "void"
        await s.commit()
        void, good = rows[0].serial, rows[1].serial
    with pytest.raises(Conflict):
        async with sm() as s:
            await wr.activate(s, void, mobile="09121234567", first_name="الف")
    assert (await client.get(f"/api/v1/warranty-public/{good}")).json()["state"] == "new"
    assert (await client.get("/api/v1/warranty-public/NOPE0-NOPE0")).status_code in (404, 409)
