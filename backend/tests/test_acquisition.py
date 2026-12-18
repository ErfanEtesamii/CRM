"""Customer acquisition: booking links, lead capture (Lida), B2B occasion reminders, caller ID."""
from datetime import date, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.main import app
from app.modules.acquisition import service as acq
from app.modules.acquisition.models import Booking, BookingPage, CallEvent, CaptureEvent, CaptureLead, OccasionFire, OccasionReminder
from app.modules.activities.models import Activity, ActivityType
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.people.models import ContactGroup, ContactGroupMember, Person
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem
from app.shared import jalali
from app.shared.models import Holiday, Notification
from tests.conftest import PASSWORD

TZ = acq.TZ


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def types(s):
    s.add_all([ActivityType(name="تماس", icon="call", order=1), ActivityType(name="جلسه", icon="meeting", order=2)])
    await s.flush()


async def count(s, model, *where):
    return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


def at(d: date, hm: str) -> datetime:
    h, m = map(int, hm.split(":"))
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


# ------------------------------------------------------------ booking

async def test_slots_respect_week_holidays_notice_and_busy_time(sm, make_user):
    u = await make_user("host@x.com", role="manager")
    sat = date(2027, 1, 2)                                   # a Saturday
    now = at(sat, "08:00") - timedelta(days=1)               # Friday 08:00
    async with sm() as s:
        await types(s)
        s.add(Holiday(day=sat + timedelta(days=1), title="تعطیل"))          # Sunday off
        p = BookingPage(user_id=u.id, slug="host", title="مشاوره", duration_min=60, horizon_days=3, min_notice_hours=2,
                        weekly={"5": [["09:00", "12:00"]], "6": [["09:00", "12:00"]], "0": [["09:00", "11:00"]], "4": []})
        s.add(p)
        await s.flush()
        t = (await s.execute(select(ActivityType).where(ActivityType.icon == "meeting"))).scalar_one()
        from app.modules.activities import service as asv
        from datetime import time
        await asv.create_activity(s, type_id=t.id, due_date=sat, due_time=time(10, 0), duration_min=60, owner_id=u.id, title="جلسه دیگر")
        days = await acq.free_slots(s, p, now)
    by = {d["date"]: [x["label"] for x in d["slots"]] for d in days}
    assert by[sat.isoformat()] == ["09:00", "11:00"]                          # 10:00 busy
    assert (sat + timedelta(days=1)).isoformat() not in by                    # holiday
    assert by[(sat + timedelta(days=2)).isoformat()] == ["09:00", "10:00"]    # Monday window
    assert date(2027, 1, 1).isoformat() not in by                             # Friday: no window


async def test_book_creates_person_activity_notification_and_blocks_double_booking(sm, make_user):
    u = await make_user("host2@x.com", role="manager")
    async with sm() as s:
        await types(s)
        p = BookingPage(user_id=u.id, slug="sales", title="جلسه فروش", duration_min=30, horizon_days=10, min_notice_hours=0,
                        weekly={str(i): [["09:00", "17:00"]] for i in range(7)})
        s.add(p)
        await s.flush()
        now = acq.utcnow()
        slot = (await acq.free_slots(s, p, now))[1]["slots"][0]["start"]
        b = await acq.book(s, p, start_iso=slot, name="کامران نیکو", mobile="۰۹۱۳۱۱۱۲۲۳۳", note="۵۰ جعبه", ip="1.2.3.4", now=now)
        await s.commit()
        person = await s.get(Person, b.person_id)
        assert person.display_name == "کامران نیکو"
        a = await s.get(Activity, b.activity_id)
        assert a.owner_id == u.id and a.person_id == person.id and a.source == "booking" and a.duration_min == 30
        assert "۵۰ جعبه" in a.description
        assert await count(s, Notification, Notification.user_id == u.id, Notification.category == "assigned_to_me") == 1
        with pytest.raises(Conflict):
            await acq.book(s, p, start_iso=slot, name="دیگری", mobile="09130000000", now=now)
        with pytest.raises(Conflict):
            await acq.book(s, p, start_iso=slot, name="بد", mobile="12345", now=now)
        # cancelling frees the slot and removes the activity
        await acq.cancel_booking(s, b)
        await s.commit()
        assert (await s.get(Activity, b.activity_id)).deleted_at is not None
        free = {x["start"] for d in await acq.free_slots(s, p, now) for x in d["slots"]}
        assert slot in free


async def test_booking_api_public_and_private(sm, make_user, client):
    u = await make_user("host3@x.com", role="user")
    async with sm() as s:
        await types(s)
        await s.commit()
    h = {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": "host3@x.com", "password": PASSWORD})).json()["access_token"]}
    r = await client.post("/api/v1/acquisition/booking-pages", headers=h, json={"slug": "Bad Slug", "title": "x y"})
    assert r.status_code == 409
    r = await client.post("/api/v1/acquisition/booking-pages", headers=h,
                          json={"slug": "my-page", "title": "مشاوره", "min_notice_hours": 0, "weekly": {str(i): [["08:00", "20:00"]] for i in range(7)}})
    assert r.status_code == 201 and r.json()["link"].endswith("/b/my-page") and r.json()["user_id"] == str(u.id)
    r = await client.post("/api/v1/acquisition/booking-pages", headers=h, json={"slug": "my-page", "title": "تکراری"})
    assert r.status_code == 409
    pub = (await client.get("/api/v1/acquisition-public/book/my-page")).json()
    assert pub["title"] == "مشاوره" and pub["days"]
    slot = pub["days"][-1]["slots"][0]["start"]
    r = await client.post("/api/v1/acquisition-public/book/my-page", json={"start": slot, "name": "مینا", "mobile": "09121112233"})
    assert r.status_code == 200 and r.json()["ok"]
    rows = (await client.get("/api/v1/acquisition/bookings", headers=h)).json()
    assert len(rows) == 1 and rows[0]["name"] == "مینا"
    assert (await client.get("/api/v1/acquisition-public/book/nope")).status_code == 404


# ------------------------------------------------------------ lead capture

async def test_capture_staff_and_qr_with_offline_dedupe(sm, make_user):
    u = await make_user("booth@x.com", role="manager")
    async with sm() as s:
        await types(s)
        pl = await pv.save_pipeline(s, kind="case", name="سرنخ تازه", stages_in=[pv.StageIn(name="سرنخ اولیه")])
        g = ContactGroup(entity="person", name="نمایشگاه")
        s.add(g)
        await s.flush()
        ev = CaptureEvent(name="نمایشگاه تهران", slug="expo", pipeline_id=pl.id, owner_id=u.id, group_id=g.id, interests=["خاتم"])
        s.add(ev)
        await s.flush()
        lead = await acq.capture(s, ev, {"first_name": "نازنین", "last_name": "رحیمی", "mobile": "09123334455", "company": "بانک سپه",
                                         "rating": "hot", "interests": ["خاتم"]}, user=u, client_id="c1")
        again = await acq.capture(s, ev, {"name": "x", "mobile": "09123334455"}, user=u, client_id="c1")
        assert again.id == lead.id
        it = await s.get(PipelineItem, lead.item_id)
        assert it.kind == "case" and it.owner_id == u.id and "بانک سپه" in it.description and "داغ" in it.description
        assert await count(s, ContactGroupMember, ContactGroupMember.group_id == g.id) == 1
        # visitor via QR: mobile is required, the owner is notified
        with pytest.raises(Conflict):
            await acq.capture(s, ev, {"name": "بی‌شماره"}, user=None)
        await acq.capture(s, ev, {"name": "پویا شریفی", "mobile": "09351112233"}, user=None)
        await s.commit()
        assert await count(s, CaptureLead, CaptureLead.event_id == ev.id) == 2
        assert await count(s, Notification, Notification.user_id == u.id) >= 1
        ev.active = False
        with pytest.raises(Conflict):
            await acq.capture(s, ev, {"name": "دیر", "mobile": "09350000000"}, user=u)


# ------------------------------------------------------------ occasions

async def test_occasion_window_once_per_year(sm, make_user):
    u = await make_user("b2b@x.com", role="manager")
    async with sm() as s:
        await types(s)
        g = ContactGroup(entity="company", name="سازمانی")
        s.add(g)
        await s.flush()
        from app.modules.people.models import Company
        c1 = Company(name="بانک ملت", auto_code=1, owner_id=u.id)
        c2 = Company(name="فولاد مبارکه", auto_code=2)
        s.add_all([c1, c2])
        await s.flush()
        s.add_all([ContactGroupMember(group_id=g.id, member_id=c1.id), ContactGroupMember(group_id=g.id, member_id=c2.id)])
        r = OccasionReminder(name="شب یلدا", jmonth=9, jday=30, lead_days=10, entity="company", group_ids=[g.id], fallback_owner_id=u.id)
        s.add(r)
        await s.flush()
        yalda = jalali.from_jalali(1405, 9, 30)
        assert await acq.run_occasions(s, today=yalda - timedelta(days=11)) == 0          # before the window
        assert await acq.run_occasions(s, today=yalda - timedelta(days=5)) == 2
        assert await acq.run_occasions(s, today=yalda - timedelta(days=4)) == 0           # once per year
        await s.commit()
        acts = (await s.execute(select(Activity).where(Activity.source == "occasion"))).scalars().all()
        assert {a.company_id for a in acts} == {c1.id, c2.id} and all(a.owner_id == u.id for a in acts)
        assert any("بانک ملت" in a.title and "یلدا" in a.title for a in acts)
        assert await count(s, OccasionFire) == 2
        pv_ = await acq.preview_occasion(s, r, yalda - timedelta(days=5))
        assert pv_["members"] == 2 and pv_["fired"] == 2 and pv_["days_left"] == 5


def test_next_occurrence_rolls_over_year():
    r = OccasionReminder(name="نوروز", jmonth=1, jday=1, lead_days=30)
    after = jalali.from_jalali(1405, 1, 5)
    assert acq.next_occurrence(r, after) == jalali.from_jalali(1406, 1, 1)


# ------------------------------------------------------------ caller ID

async def test_caller_id_webhook_lookup_popup_and_log(sm, make_user, client):
    u = await make_user("tel@x.com", role="manager")
    async with sm() as s:
        await types(s)
        p, _, _ = await ps.create_person(s, first_name="رضا", last_name="امینی", phones=[ps.PhoneIn("09124445566", "mobile", True)], source="api")
        await acq.ensure_token(s)
        st = await acq.tel_settings(s)
        from app.modules.integrations import settings as modset
        await modset.put(s, "telephony", {"enabled": True, "extensions": {"101": str(u.id)}, "popup_unmapped": False})
        await s.commit()
        token = st["token"]
    assert (await client.get(f"/api/v1/acquisition-public/call/wrong?caller=0912")).status_code == 404
    r = await client.get(f"/api/v1/acquisition-public/call/{token}", params={"caller": "+98 912 444 5566", "ext": "101", "call_id": "abc"})
    assert r.status_code == 200 and r.json()["known"] is True
    # unknown caller on an unmapped extension is hidden when popup_unmapped is off
    await client.post(f"/api/v1/acquisition-public/call/{token}", json={"caller": "02133334444", "extension": "999"})
    h = {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": "tel@x.com", "password": PASSWORD})).json()["access_token"]}
    live = (await client.get("/api/v1/acquisition/calls/live", headers=h)).json()
    assert len(live) == 1 and live[0]["person"]["name"] == "رضا امینی"
    # same call_id updates the status instead of making a new popup
    await client.get(f"/api/v1/acquisition-public/call/{token}", params={"caller": "09124445566", "call_id": "abc", "status": "answered"})
    async with sm() as s:
        assert await count(s, CallEvent) == 2
    r = await client.post(f"/api/v1/acquisition/calls/{live[0]['id']}/log", headers=h, json={"result": "سفارش ۱۰ عدد"})
    assert r.status_code == 200
    async with sm() as s:
        a = await s.get(Activity, r.json()["activity_id"])
        assert a.done and a.person_id == p.id and a.result == "سفارش ۱۰ عدد"
    assert (await client.post(f"/api/v1/acquisition/calls/{live[0]['id']}/log", headers=h, json={})).status_code == 409
