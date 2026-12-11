"""Module 2: custom fields, Persian search, Jalali, sequences, outbox, notifications, redaction."""
import asyncio
from datetime import date, datetime, timezone
import logging

import pytest
from sqlalchemy import func, select

from app.core import events
from app.core.logging import RedactingFilter, redact
from app.shared import custom_fields as cf, filter_engine as fe, jalali, notifications as nt
from app.shared.models import CustomFieldDef, Notification, OutboxEvent
from app.shared.search import Hit, SearchProvider, build_search_text, global_search, normalize_fa, normalize_phone, \
    rank, register_provider, PROVIDERS
from app.shared.sequences import next_code, next_number
from tests.conftest import load_user
from tests.demo_models import DemoItem


# ---------------- custom fields ----------------

async def test_custom_field_validation(sm):
    async with sm() as s:
        city = await cf.create_def(s, "person", "شهر محل تولد", "select", options=["تهران", "اصفهان"], required=True)
        n = await cf.create_def(s, "person", "Tedad", "number")
        ph = await cf.create_def(s, "person", "Tel", "phone")
        em = await cf.create_def(s, "person", "Email2", "email")
        when = await cf.create_def(s, "person", "Date", "date")
        multi = await cf.create_def(s, "person", "Colors", "multi_select", options=["red", "blue"])
        await s.commit()
        defs = await cf.defs_for(s, "person")
    ok = cf.validate_custom(defs, {str(city.id): "اصفهان", str(n.id): "12.5", str(ph.id): "+98 912 345 6789",
                                   str(when.id): "2026-12-11", str(multi.id): ["red"]})
    assert ok[str(ph.id)] == "09123456789" and ok[str(n.id)] == 12.5 and ok[str(when.id)] == "2026-12-11"
    with pytest.raises(cf.CustomFieldError) as e:
        cf.validate_custom(defs, {})
    assert e.value.errors == {"شهر محل تولد": "این فیلد اجباری است"}
    with pytest.raises(cf.CustomFieldError):
        cf.validate_custom(defs, {str(city.id): "شیراز"})
    with pytest.raises(cf.CustomFieldError):
        cf.validate_custom(defs, {str(city.id): "تهران", str(multi.id): ["green"]})
    with pytest.raises(cf.CustomFieldError):
        cf.validate_custom(defs, {str(city.id): "تهران", str(em.id): "not-an-email"})
    with pytest.raises(cf.CustomFieldError):
        cf.validate_custom(defs, {str(city.id): "تهران", "unknown": 1})
    assert city.key == "field" or city.key   # slug generated
    assert n.key == "tedad"


async def test_custom_field_order_delete_restore(sm):
    async with sm() as s:
        a = await cf.create_def(s, "deal", "A", "text")
        b = await cf.create_def(s, "deal", "B", "text")
        await cf.reorder(s, "deal", [b.id, a.id])
        await cf.soft_delete(s, a)
        await s.commit()
        assert [d.label for d in await cf.defs_for(s, "deal")] == ["B"]
        await cf.restore(s, a)
        await s.commit()
        assert [d.label for d in await cf.defs_for(s, "deal")] == ["B", "A"]


async def test_type_change_blocked_by_bad_values_and_filter_registration(sm, make_user):
    u = await make_user("a@x.com")
    async with sm() as s:
        d = await cf.create_def(s, "deal", "Code", "text")
        await s.commit()
        s.add_all([DemoItem(title="a", owner_id=u.id, custom={str(d.id): "12"}),
                   DemoItem(title="b", owner_id=u.id, custom={str(d.id): "abc"})])
        await s.commit()
        with pytest.raises(cf.CustomFieldError) as e:
            await cf.change_type(s, d, "number", "test_demo_items")
        assert "1 مقدار" in e.value.errors["type"]
        cf.register_defs("demo", [d], DemoItem)
        stmt = fe.apply_filter(select(DemoItem.title), {"field": "deal.custom.code", "cmp": "eq", "value": "12"}, "demo")
        assert (await s.execute(stmt)).scalars().all() == ["a"]
        # fix bad value, then conversion succeeds
        b = (await s.execute(select(DemoItem).where(DemoItem.title == "b"))).scalar_one()
        b.custom = {str(d.id): "7"}
        await s.commit()
        assert await cf.change_type(s, d, "number", "test_demo_items") == 2
    fe.REGISTRY["demo"].fields.pop("deal.custom.code", None)


# ---------------- Persian search ----------------

def test_normalize_fa():
    assert normalize_fa("علي  كريمي") == "علی کریمی"
    assert normalize_fa("مُحَمَّد") == "محمد"
    assert normalize_fa("فرازـــهنر") == "فرازهنر"
    assert normalize_fa("می‌خواهم") == normalize_fa("می خواهم")
    assert normalize_fa("کد ۱۲۳ و ١٢٣ ABC") == "کد 123 و 123 abc"


@pytest.mark.parametrize("raw", ["09123456789", "+98 912 345 6789", "0098-912-345-6789", "۰۹۱۲۳۴۵۶۷۸۹",
                                 "989123456789", "9123456789"])
def test_normalize_phone(raw):
    assert normalize_phone(raw) == "09123456789"


def test_rank_order():
    q = normalize_fa("0912")
    assert rank("09123456789", ["09123456789"], "x", 0.1) == 3.0
    assert rank("علی", [], "علی کریمی", 0.4) > rank("علی", [], "کریمی", 0.4)


async def test_global_search_respects_visibility(sm, make_user):
    from app.core.visibility import visible
    from app.modules.identity.models import VisibilityGroup
    async with sm() as s:
        g = VisibilityGroup(name="own", rules={"deal": "owner_only"})
        s.add(g)
        await s.commit()
    me = await make_user("me@x.com", group=g)
    other = await make_user("o@x.com", group=g)
    async with sm() as s:
        for title, o in [("علی کریمی", me), ("علي كريمي دوم", other), ("رضا", me)]:
            s.add(DemoItem(title=title, owner_id=o.id, search_text=build_search_text(title)))
        await s.commit()

    async def run(session, user, q):
        stmt = visible(select(DemoItem.id, DemoItem.title, DemoItem.search_text,
                              func.similarity(DemoItem.search_text, q).label("sim"))
                       .where(DemoItem.search_text.op("%")(q) | DemoItem.search_text.contains(q)),
                       user, "deal", DemoItem)
        return [Hit("demo", str(r.id), r.title, rank=rank(q, [], r.search_text, r.sim))
                for r in (await session.execute(stmt)).all()]

    register_provider(SearchProvider("demo", "نمونه", run))
    try:
        async with sm() as s:
            u = await load_user(s, me.id)
        res = await global_search(sm, u, "علي")
        assert [h.title for h in res["demo"]] == ["علی کریمی"]
    finally:
        PROVIDERS.pop("demo")


# ---------------- Jalali ----------------

def test_jalali_basics():
    assert jalali.format_jalali_date(date(2026, 12, 11)) == "۱۴۰۵/۰۹/۲۰"
    assert jalali.from_jalali(1405, 1, 1) == date(2026, 3, 21)
    assert jalali.month_bounds(date(2026, 12, 11)) == (date(2026, 11, 22), date(2026, 12, 21))
    assert jalali.week_start(date(2026, 12, 11)) == date(2026, 12, 5)          # Saturday
    assert jalali.week_start(date(2026, 12, 5)) == date(2026, 12, 5)
    assert jalali.month_name(date(2026, 12, 11)) == "آذر ۱۴۰۵"
    assert jalali.add_jalali_months(jalali.from_jalali(1405, 6, 31), 1) == jalali.from_jalali(1405, 7, 30)
    assert jalali.month_length(1403, 12) == 30 and jalali.month_length(1404, 12) == 29
    assert jalali.local_day_start_utc(date(2026, 12, 11)) == datetime(2026, 12, 10, 20, 30, tzinfo=timezone.utc)


def test_days_ago():
    now = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
    assert jalali.days_ago(datetime(2026, 12, 6, 12, tzinfo=timezone.utc), now) == "۵ روز پیش"
    assert jalali.days_ago(datetime(2026, 12, 10, 12, tzinfo=timezone.utc), now) == "دیروز"
    assert jalali.days_ago(now, now) == "همین الان"


def test_add_business_days_skips_fridays_and_holidays():
    thu = date(2026, 12, 10)
    assert jalali.add_business_days(thu, 1) == date(2026, 12, 12)            # skips Friday 11th
    assert jalali.add_business_days(thu, 1, {date(2026, 12, 12)}) == date(2026, 12, 13)
    assert jalali.add_business_days(date(2026, 12, 12), -1) == date(2026, 12, 10)


# ---------------- sequences ----------------

async def test_sequences(sm):
    async with sm() as s:
        assert await next_number(s, "deal") == 7465
        assert await next_number(s, "deal") == 7466
        assert await next_code(s, "proforma") == "Q-24"
        await s.commit()
    with pytest.raises(LookupError):
        async with sm() as s:
            await next_number(s, "nope")


async def test_sequences_concurrent_no_duplicates(sm):
    async def take():
        async with sm() as s:
            n = await next_number(s, "case")
            await asyncio.sleep(0.01)
            await s.commit()
            return n
    nums = await asyncio.gather(*(take() for _ in range(20)))
    assert sorted(nums) == list(range(1, 21))


async def test_sequence_rolled_back_is_not_consumed(sm):
    async with sm() as s:
        assert await next_number(s, "ticket") == 1
        await s.rollback()
    async with sm() as s:
        assert await next_number(s, "ticket") == 1


# ---------------- outbox ----------------

async def test_outbox_written_in_same_transaction(sm):
    async with sm() as s:
        events.emit(s, "x.test", payload={"a": 1})
        await s.rollback()
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(OutboxEvent))).scalar_one() == 0


async def test_dispatch_in_order_and_retry_dead_letter(sm):
    seen = []

    @events.subscribe("t.ok")
    async def ok(session, evt):
        seen.append(evt.payload["n"])

    calls = {"n": 0}

    @events.subscribe("t.fail")
    async def fail(session, evt):
        calls["n"] += 1
        raise RuntimeError("boom")

    try:
        async with sm() as s:
            for i in range(3):
                events.emit(s, "t.ok", payload={"n": i})
            events.emit(s, "t.fail")
            await s.commit()
        assert await events.dispatch_once(sm) == 4
        assert seen == [0, 1, 2]
        async with sm() as s:
            f = (await s.execute(select(OutboxEvent).where(OutboxEvent.type == "t.fail"))).scalar_one()
            assert f.processed_at is None and f.attempts == 1 and f.next_attempt_at is not None
            f.attempts = events.MAX_ATTEMPTS - 1
            f.next_attempt_at = None
            await s.commit()
        await events.dispatch_once(sm)
        async with sm() as s:
            f = (await s.execute(select(OutboxEvent).where(OutboxEvent.type == "t.fail"))).scalar_one()
            assert f.dead is True and "boom" in f.last_error
        assert await events.dispatch_once(sm) == 0
    finally:
        events._subscribers["t.ok"].clear()
        events._subscribers["t.fail"].clear()


# ---------------- notifications ----------------

async def test_notifications_tabs_and_marking(sm, make_user):
    u = await make_user("a@x.com")
    async with sm() as s:
        user = await load_user(s, u.id)
        await nt.notify(s, user, "mention", "نام برده شد")
        await nt.notify(s, user, "system", "سیستمی")
        await nt.notify(s, user, "security", "امنیتی")
        await s.commit()
        assert await nt.unread_count(s, u.id) == {"unread": 3, "important": 1}
        assert len(await nt.list_for(s, u.id, "comments")) == 1
        assert len(await nt.list_for(s, u.id, "important")) == 1
        await nt.mark(s, u.id, None, True)
        await s.commit()
        assert await nt.unread_count(s, u.id) == {"unread": 0, "important": 0}
        one = (await nt.list_for(s, u.id, "system"))[0]
        await nt.mark(s, u.id, [one.id], False)
        await s.commit()
        assert len(await nt.list_for(s, u.id, "unread")) == 1


async def test_notification_channel_preferences(sm, make_user):
    u = await make_user("a@x.com")
    sent = []

    async def fake_telegram(user, n):
        sent.append(n.title)
        return True

    nt.register_transport("telegram", fake_telegram)
    try:
        async with sm() as s:
            user = await load_user(s, u.id)
            user.settings = {"notify_channels": {"security": ["telegram", "bale"]}}
            n = await nt.notify(s, user, "security", "هشدار")
            assert sent == ["هشدار"] and n.delivered == ["inapp", "telegram", "bale:pending"]
    finally:
        nt.TRANSPORTS.pop("telegram")


# ---------------- secrets redaction ----------------

def test_secrets_redacted():
    s = redact("Authorization: Bearer abc.def.ghi api_key=SECRET123 token: XYZ password=hunter2")
    assert "SECRET123" not in s and "XYZ" not in s and "hunter2" not in s and "abc.def" not in s
    rec = logging.LogRecord("x", logging.INFO, "", 0, "refresh_token=%s", ("tok",), None)
    RedactingFilter().filter(rec)
    assert "***" in rec.getMessage()
