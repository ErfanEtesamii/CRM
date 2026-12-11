"""SPEC 2.1 tests: every comparator on every type; nested and/or; Jalali this_month
boundaries; unknown field rejected; visibility still applied."""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.modules.identity.models import VisibilityGroup
from app.shared import filter_engine as fe, jalali
from tests.conftest import load_user
from tests.demo_models import DemoItem, DemoStage, DemoTag

# "now" fixed at 1405/09/20 12:00 Tehran = 2026-12-11 08:30 UTC
NOW = datetime(2026, 12, 11, 8, 30, tzinfo=timezone.utc)


@pytest.fixture
async def data(sm, make_user):
    owner = await make_user("owner@x.com", role="owner")
    other = await make_user("other@x.com")
    async with sm() as s:
        st = DemoStage(name="ارسال")
        t1, t2 = DemoTag(name="فوری"), DemoTag(name="vip")
        s.add_all([st, t1, t2])
        await s.flush()
        month_start, month_end = jalali.month_bounds(date(2026, 12, 11))   # 1405/09/01 .. 1405/09/30
        rows = [
            dict(title="سفارش خاتم اصفهان", amount=50_000_000, city="اصفهان", status="open", tags=[t1.id], vip=True,
                 stage_id=st.id, owner_id=owner.id,
                 happened_at=jalali.local_day_start_utc(month_start), due_on=date(2026, 12, 11)),   # first second of month
            dict(title="قاب مسی", amount=10_000_000, city="تهران", status="won", tags=[t2.id], vip=False,
                 owner_id=other.id, happened_at=jalali.local_day_start_utc(month_start) - timedelta(seconds=1),
                 due_on=date(2026, 12, 10)),                                                        # last second of prev month
            dict(title="ساعت مینا", amount=None, city=None, status="lost", tags=[], vip=None, owner_id=owner.id,
                 happened_at=jalali.local_day_start_utc(month_end) + timedelta(hours=23, minutes=59),
                 due_on=None),                                                                     # last minute of month
            dict(title="پک هدیه", amount=90_000_000, city="شیراز", status="open", tags=[t1.id, t2.id], vip=True,
                 owner_id=other.id, happened_at=NOW - timedelta(days=10), due_on=date(2026, 12, 20)),
        ]
        for r in rows:
            s.add(DemoItem(**r))
        await s.commit()
        return dict(owner=owner, other=other, stage=st, t1=t1, t2=t2)


async def run(sm, node, user=None):
    async with sm() as s:
        u = await load_user(s, user.id) if user else None
        stmt = fe.apply_filter(select(DemoItem.title), node, "demo", u, fe.Ctx(user_id=u.id if u else None, now=NOW))
        return set((await s.execute(stmt)).scalars().all())


def leaf(field, cmp, value=None):
    return {"field": field, "cmp": cmp, "value": value}


ALL = {"سفارش خاتم اصفهان", "قاب مسی", "ساعت مینا", "پک هدیه"}


@pytest.mark.parametrize("cmp,value,expected", [
    ("eq", "قاب مسی", {"قاب مسی"}),
    ("neq", "قاب مسی", ALL - {"قاب مسی"}),
    ("contains", "خاتم", {"سفارش خاتم اصفهان"}),
    ("not_contains", "خاتم", ALL - {"سفارش خاتم اصفهان"}),
    ("starts_with", "پک", {"پک هدیه"}),
    ("ends_with", "مینا", {"ساعت مینا"}),
    ("empty", None, set()),
    ("not_empty", None, ALL),
])
async def test_text(sm, data, cmp, value, expected):
    assert await run(sm, leaf("demo.title", cmp, value)) == expected


async def test_text_empty_on_nullable(sm, data):
    assert await run(sm, leaf("person.city", "empty")) == {"ساعت مینا"}
    assert await run(sm, leaf("demo.title", "contains", "%")) == set()   # LIKE wildcard escaped


@pytest.mark.parametrize("cmp,value,expected", [
    ("eq", 10_000_000, {"قاب مسی"}),
    ("neq", 10_000_000, ALL - {"قاب مسی"}),
    ("gt", 50_000_000, {"پک هدیه"}),
    ("gte", 50_000_000, {"پک هدیه", "سفارش خاتم اصفهان"}),
    ("lt", 50_000_000, {"قاب مسی"}),
    ("lte", 50_000_000, {"قاب مسی", "سفارش خاتم اصفهان"}),
    ("between", [10_000_000, 50_000_000], {"قاب مسی", "سفارش خاتم اصفهان"}),
    ("empty", None, {"ساعت مینا"}),
])
async def test_money(sm, data, cmp, value, expected):
    assert await run(sm, leaf("demo.amount", cmp, value)) == expected


async def test_this_month_jalali_boundaries(sm, data):
    # first second of Azar and last minute of Azar are inside, last second of Aban is outside
    assert await run(sm, leaf("demo.happened_at", "this_month")) == {"سفارش خاتم اصفهان", "ساعت مینا", "پک هدیه"}


@pytest.mark.parametrize("cmp,value,expected", [
    ("on", "1405/09/20", {"سفارش خاتم اصفهان"}),
    ("on", "2026-12-11", {"سفارش خاتم اصفهان"}),
    ("before", "1405/09/20", {"قاب مسی"}),
    ("after", "1405/09/20", {"سفارش خاتم اصفهان", "پک هدیه"}),
    ("between", ["1405/09/19", "1405/09/20"], {"سفارش خاتم اصفهان", "قاب مسی"}),
    ("today", None, {"سفارش خاتم اصفهان"}),
    ("yesterday", None, {"قاب مسی"}),
    ("this_week", None, {"سفارش خاتم اصفهان", "قاب مسی"}),   # week of Sat 1405/09/15 .. Fri 09/21
    ("this_month", None, {"سفارش خاتم اصفهان", "قاب مسی", "پک هدیه"}),
    ("last_n_days", 2, {"سفارش خاتم اصفهان", "قاب مسی"}),
    ("next_n_days", 10, {"سفارش خاتم اصفهان", "پک هدیه"}),
    ("older_than_days", 0, {"قاب مسی"}),
    ("empty", None, {"ساعت مینا"}),
])
async def test_date(sm, data, cmp, value, expected):
    assert await run(sm, leaf("demo.due_on", cmp, value)) == expected


async def test_datetime_comparators(sm, data):
    assert await run(sm, leaf("demo.happened_at", "older_than_days", 7)) == {"سفارش خاتم اصفهان", "قاب مسی", "پک هدیه"}
    assert await run(sm, leaf("demo.happened_at", "last_n_days", 11)) == {"پک هدیه"}
    assert await run(sm, leaf("demo.happened_at", "next_n_days", 30)) == {"ساعت مینا"}
    assert await run(sm, leaf("demo.happened_at", "on", "1405/09/01")) == {"سفارش خاتم اصفهان"}
    assert await run(sm, leaf("demo.happened_at", "before", "1405/09/01")) == {"قاب مسی"}
    assert await run(sm, leaf("demo.happened_at", "today")) == set()
    assert await run(sm, leaf("demo.happened_at", "yesterday")) == set()
    assert await run(sm, leaf("demo.happened_at", "this_week")) == set()
    assert await run(sm, leaf("demo.happened_at", "between", ["1405/09/01", "1405/09/30"])) == {
        "سفارش خاتم اصفهان", "ساعت مینا", "پک هدیه"}
    assert await run(sm, leaf("demo.happened_at", "after", "1405/09/30")) == {"ساعت مینا"}
    assert await run(sm, leaf("demo.happened_at", "empty")) == set()


async def test_enum_user_tags_relation_bool(sm, data):
    assert await run(sm, leaf("demo.status", "in", ["open"])) == {"سفارش خاتم اصفهان", "پک هدیه"}
    assert await run(sm, leaf("demo.status", "not_in", ["open", "won"])) == {"ساعت مینا"}
    assert await run(sm, leaf("demo.status", "empty")) == set()
    assert await run(sm, leaf("demo.owner_id", "in", [str(data["owner"].id)])) == {"سفارش خاتم اصفهان", "ساعت مینا"}
    assert await run(sm, leaf("demo.owner_id", "in", ["me"]), data["other"]) == {"قاب مسی", "پک هدیه"}
    assert await run(sm, leaf("demo.owner_id", "not_in", [str(data["owner"].id)])) == {"قاب مسی", "پک هدیه"}
    assert await run(sm, leaf("demo.owner_id", "empty")) == set()
    assert await run(sm, leaf("demo.tags", "in", [str(data["t1"].id)])) == {"سفارش خاتم اصفهان", "پک هدیه"}
    assert await run(sm, leaf("demo.tags", "not_in", [str(data["t1"].id)])) == {"قاب مسی", "ساعت مینا"}
    assert await run(sm, leaf("demo.tags", "empty")) == {"ساعت مینا"}
    assert await run(sm, leaf("demo.stage_id", "in", [str(data["stage"].id)])) == {"سفارش خاتم اصفهان"}
    assert await run(sm, leaf("demo.stage_id", "not_in", [str(data["stage"].id)])) == ALL - {"سفارش خاتم اصفهان"}
    assert await run(sm, leaf("demo.stage_id", "empty")) == ALL - {"سفارش خاتم اصفهان"}
    assert await run(sm, leaf("demo.vip", "is", True)) == {"سفارش خاتم اصفهان", "پک هدیه"}
    assert await run(sm, leaf("demo.vip", "is", False)) == {"قاب مسی", "ساعت مینا"}


async def test_join_field(sm, data):
    assert await run(sm, leaf("demo.stage_name", "eq", "ارسال")) == {"سفارش خاتم اصفهان"}


async def test_nested_and_or(sm, data):
    node = {"op": "and", "items": [
        leaf("demo.status", "in", ["open", "won"]),
        {"op": "or", "items": [leaf("person.city", "eq", "اصفهان"), leaf("demo.amount", "gte", 60_000_000)]},
    ]}
    assert await run(sm, node) == {"سفارش خاتم اصفهان", "پک هدیه"}
    assert await run(sm, {"op": "or", "items": []}) == ALL


@pytest.mark.parametrize("node", [
    leaf("demo.nope", "eq", 1),
    leaf("demo.amount", "contains", "x"),
    leaf("demo.amount", "between", [1]),
    leaf("demo.status", "in", ["bogus"]),
    leaf("demo.vip", "is", "yes"),
    leaf("demo.owner_id", "in", ["not-a-uuid"]),
    {"op": "xor", "items": []},
    "garbage",
])
async def test_rejects_invalid(sm, data, node):
    with pytest.raises(fe.FilterError):
        await run(sm, node)


async def test_visibility_still_applied(sm, data, make_user):
    async with sm() as s:
        g = VisibilityGroup(name="own", rules={"deal": "owner_only"})
        s.add(g)
        await s.commit()
        u = await load_user(s, data["other"].id)
        u.visibility_group_id = g.id
        await s.commit()
    # 'other' sees only own rows even though the filter matches everything
    assert await run(sm, leaf("demo.title", "not_empty"), data["other"]) == {"قاب مسی", "پک هدیه"}


def test_describe_persian_chip():
    chips = fe.describe(leaf("demo.due_on", "after", "2026-11-22"), "demo")
    assert chips == ["سررسید مساوی یا بعد از ۱۴۰۵/۰۹/۰۱"]
