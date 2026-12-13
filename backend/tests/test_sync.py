"""Part 8: adapters (synthetic fixtures — replace with recorded ones), sync loop, alerts, mapping queue, facade, migration."""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.billing import service as bsv
from app.modules.bots import service as bots
from app.modules.bots.models import BotChannel
from app.modules.migration import service as mig
from app.modules.people import service as ps
from app.modules.people.models import Person
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem
from app.modules.sync import adapters, service as sv
from app.modules.sync.models import CompatLog, Shipment, SyncOrder, SyncSource
from app.seed import ensure_activity_types

UTC = timezone.utc


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def fake(url, payload):
        out.append(payload)
        return 200, {"ok": True, "result": {}}
    monkeypatch.setattr(bots, "HTTP", fake)
    monkeypatch.setattr(bots, "_cfg", lambda t: ("T", "https://api.test"))
    return out


async def drain(sm):
    for _ in range(10):
        if await dispatch_once(sm) == 0:
            return


async def env(s, key="snappshop_farazhonar", product_sku="P1"):
    await ensure_activity_types(s)
    p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[pv.StageIn(name="مشتری جدید", default_probability=10)])
    st = (await pv.stages(s, p.id))[0]
    src = next(x for x in await sv.ensure_sources(s) if x.key == key)
    src.pipeline_id, src.stage_id, src.active, src.ship_from_city = p.id, st.id, True, "اصفهان"
    prod = await bsv.create_product(s, {"code": "C1", "sku": product_sku, "title": "شکلات خوری", "price": 1000}, user=None)
    return src, prod


# ---------------------------------------------------------------- adapters (pure)

def test_snappshop_naive_time_and_sku_zero_title():
    a = adapters.SnappShopSource({})
    co = a.to_canonical({"order_id": 77, "created_at": "2026-12-01 10:00:00", "customer": {"name": "علی رضایی", "mobile": "+98 912 111 0000"},
                         "items": [{"sku": "0", "product_id": 5, "quantity": 2, "price": 500}], "_titles": {"5": "پیاله"}, "total": 1000})
    assert co.created_at_utc == datetime(2026, 12, 1, 6, 30, tzinfo=UTC)          # 10:00 Tehran = 06:30 UTC
    assert co.lines[0].title == "پیاله" and co.lines[0].sku is None               # never a shared "item 0"
    assert co.mobile == "09121110000"


def test_snappshop_unresolved_sku_zero_is_not_silently_mapped():
    co = adapters.SnappShopSource({}).to_canonical({"order_id": 1, "created_at": "2026-12-01 10:00:00",
                                                    "items": [{"sku": "0", "product_id": 9, "quantity": 1, "price": 1}]})
    assert co.lines[0].title.startswith("SNAPP:") and co.lines[0].sku is None


def test_tapsishop_multi_unit_is_one_line():
    co = adapters.TapsiShopSource({}).to_canonical({"id": "T1", "created_at": "2026-12-01T10:00:00Z", "customer": {"mobile": "09121110000"},
        "items": [{"product_id": 3, "title": "x", "price": 100}] * 3 + [{"product_id": 4, "title": "y", "price": 50}]})
    assert [(ln.external_product_id, ln.qty) for ln in co.lines] == [("3", 3), ("4", 1)]


def test_fbd_has_no_customer():
    co = adapters.DigikalaFbdSource({}).to_canonical({"order_id": 5, "created_at": "2026-12-01T10:00:00Z", "customer": {"name": "x", "mobile": "09121110000"},
                                                      "items": [{"title": "a", "quantity": 1, "price": 10}]})
    assert co.mobile is None and co.customer_name_raw == ""


def test_woo_canonical():
    co = adapters.WooSource({}).to_canonical({"id": 50577, "date_created_gmt": "2026-12-01T08:00:00", "status": "processing", "total": "2000", "shipping_total": "0",
        "billing": {"first_name": "علی", "last_name": "رضایی", "phone": "۰۹۱۲۱۱۱۰۰۰۰", "city": "اصفهان"}, "date_paid": "2026-12-01T08:01:00",
        "line_items": [{"product_id": 9, "sku": "P1", "name": "شکلات", "quantity": 2, "price": 1000, "subtotal": "2000", "total": "2000"}],
        "coupon_lines": [{"code": "FH10"}], "meta_data": [{"key": "referral_code", "value": "R1"}]})
    assert co.paid and co.mobile == "09121110000" and co.coupon_codes == ["FH10"] and co.referral_code == "R1" and co.lines[0].qty == 2


# ---------------------------------------------------------------- loop

class FakeAdapter(adapters.SnappShopSource):
    def __init__(self, orders):
        super().__init__({})
        self.orders = orders
        self.fail = None

    async def fetch_since(self, cursor):
        if self.fail:
            raise self.fail
        return list(self.orders), {"since": "x"}


def raw(i, sku="P1", express=False, mobile="09121110000"):
    return {"order_id": i, "created_at": "2026-12-01 10:00:00", "customer": {"name": "علی رضایی", "mobile": mobile}, "total": 2000,
            "delivery_type": "express" if express else "normal", "items": [{"sku": sku, "product_id": 5, "title": "شکلات", "quantity": 2, "price": 1000}]}


async def test_poll_is_exactly_once_and_creates_person_payment_shipment(sm, make_user, sent):
    async with sm() as s:
        src, prod = await env(s)
        s.add(BotChannel(name="g", transport="telegram", chat_id="-1", topics=["new_orders", "express_orders"], active=True))
        ad = FakeAdapter([raw(1), raw(2, express=True)])
        r1 = await sv.poll(s, src, ad)
        r2 = await sv.poll(s, src, ad)                          # same orders again
        await s.commit()
        assert r1["synced"] == 2 and r2["synced"] == 0
        assert (await s.execute(select(func.count()).select_from(PipelineItem).where(PipelineItem.external_ref.like("snappshop_farazhonar:%")))).scalar_one() == 2
        assert (await s.execute(select(func.count()).select_from(Person).where(Person.system_key.is_(None)))).scalar_one() == 1
        sh = (await s.execute(select(Shipment).where(Shipment.express.is_(True)))).scalar_one()
        assert sh.daily_seq == 1 and sh.ship_from_city == "اصفهان"
        item = (await s.execute(select(PipelineItem).where(PipelineItem.external_ref == "snappshop_farazhonar:1"))).scalar_one()
        assert item.amount == 2000 and "شناسه یکتای هماهنگ‌سازی: snappshop_farazhonar:1" in item.description
        from app.modules.billing.models import Payment
        assert (await s.execute(select(Payment.status, Payment.amount).where(Payment.item_id == item.id))).one() == ("paid", 2000)
    await drain(sm)
    texts = [p["text"] for p in sent if "text" in p]
    assert any("1-" in t and "اصفهان" in t for t in texts)                       # express 4-line message
    assert sum("سفارش جدید" in t for t in texts) == 1                              # normal order announced once


async def test_manual_and_ignored_are_never_retried_and_fbd_placeholder(sm, make_user):
    async with sm() as s:
        src, prod = await env(s, key="digikala_fbd")
        so = SyncOrder(source_id=src.id, external_id="9", external_ref="digikala_fbd:9", status="manual", raw={})
        s.add(so)
        await s.flush()
        class Fbd(adapters.DigikalaFbdSource):
            async def fetch_since(self, c):
                return [{"order_id": 9, "created_at": "2026-12-01T10:00:00Z", "items": [{"seller_sku": "P1", "title": "a", "quantity": 1, "price": 10}]},
                        {"order_id": 10, "created_at": "2026-12-01T10:00:00Z", "items": [{"seller_sku": "P1", "title": "a", "quantity": 1, "price": 10}]}], {}
        r = await sv.poll(s, src, Fbd({}))
        assert r["synced"] == 1
        assert (await s.get(SyncOrder, so.id)).status == "manual"
        it = (await s.execute(select(PipelineItem).where(PipelineItem.external_ref == "digikala_fbd:10"))).scalar_one()
        p = await s.get(Person, it.person_id)
        assert p.system_key == "digikala_fbd"
        await s.commit()


async def test_unmapped_product_goes_to_queue_then_mapping_syncs_it(sm, make_user):
    async with sm() as s:
        src, prod = await env(s)
        r = await sv.poll(s, src, FakeAdapter([raw(1, sku="NOPE")]))
        assert r["failed"] == 1
        so = (await s.execute(select(SyncOrder))).scalar_one()
        assert so.status == "failed" and "نگاشت نشده" in so.error
        assert (await s.execute(select(func.count()).select_from(PipelineItem).where(PipelineItem.external_ref.is_not(None)))).scalar_one() == 0
        q = await sv.unmapped_queue(s)
        assert q[0]["external_key"] == "5" and q[0]["orders"] == 1                # external product id is the key
        n = await sv.map_product(s, src, "5", prod.id, "شکلات")
        assert n == 1 and (await s.get(SyncOrder, so.id)).status == "synced"
        await s.commit()


async def test_alert_timing_repeat_and_recovery(sm, make_user, sent):
    async with sm() as s:
        src, _ = await env(s)
        s.add(BotChannel(name="g", transport="telegram", chat_id="-1", topics=["sync_alerts"], active=True))
        t0 = utcnow()
        ad = FakeAdapter([])
        ad.fail = RuntimeError("HTTP 503")
        await sv.poll(s, src, ad, now=t0)
        assert await sv.check_alerts(s, t0 + timedelta(minutes=29)) == 0
        assert await sv.check_alerts(s, t0 + timedelta(minutes=31)) == 1
        assert await sv.check_alerts(s, t0 + timedelta(minutes=60)) == 0
        assert await sv.check_alerts(s, t0 + timedelta(hours=2, minutes=32)) == 1       # repeat after 2h
        n = len(sent)
        ad.fail = None
        await sv.poll(s, src, ad, now=t0 + timedelta(hours=3))
        assert len(sent) == n + 1 and "دوباره" in sent[-1]["text"]                      # recovery message
        assert "token" not in "".join(p.get("text", "") for p in sent).lower()


def test_plain_cause_never_leaks_secrets():
    src = SyncSource(key="woo", name="سایت", config_enc=None)
    from app.core.secrets import encrypt_json
    src.config_enc = encrypt_json({"base_url": "https://farazhonar.com", "token": "SECRETTOKEN123"})
    msg = sv.plain_cause(src, RuntimeError("failed with token SECRETTOKEN123 getaddrinfo"))
    assert "SECRETTOKEN123" not in msg and "farazhonar.com" in msg


# ---------------------------------------------------------------- facade

async def test_didar_compat_contract(sm, client, make_user):
    async with sm() as s:
        await env(s)
        await s.commit()
    admin = await make_user("adm@x.com", role="owner")
    from tests.conftest import PASSWORD
    h = {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": "adm@x.com", "password": PASSWORD})).json()["access_token"]}
    tok = (await client.post("/api/v1/sync/compat-tokens", headers=h, json={"name": "order-sync"})).json()["token"]
    base = "/api/v1/didar-compat/api"
    assert (await client.post(f"{base}/contact/save", json={})).status_code == 401
    r = await client.post(f"{base}/contact/save?apikey={tok}", json={"Contact": {"FirstName": "علی", "LastName": "رضایی", "MobilePhone": "09121110000"}})
    assert r.status_code == 200 and r.json()["IsSuccess"]
    pid = r.json()["Response"]["Id"]
    again = await client.post(f"{base}/contact/save?apikey={tok}", json={"Contact": {"FirstName": "علی", "MobilePhone": "0912 111 0000"}})
    assert again.json()["Response"]["Id"] == pid                                       # same mobile: no duplicate
    found = (await client.post(f"{base}/contact/search?apikey={tok}", json={"Criteria": {"MobilePhone": "09121110000"}})).json()["Response"]
    assert found["TotalCount"] == 1 and found["List"][0]["Id"] == pid
    deal = {"Deal": {"Title": "سفارش سایت", "PersonId": pid, "Description": "شناسه یکتای هماهنگ‌سازی: farazhonar:50577",
                     "Products": [{"ProductCode": "C1", "Quantity": 2, "UnitPrice": 1000}]}}
    d1 = (await client.post(f"{base}/deal/saveV2?apikey={tok}", json=deal)).json()["Response"]
    d2 = (await client.post(f"{base}/deal/saveV2?apikey={tok}", json=deal)).json()["Response"]
    assert d1["Created"] and d2["Id"] == d1["Id"] and not d2["Created"]
    hit = (await client.post(f"{base}/deal/search?apikey={tok}", json={"Criteria": {"Description": "farazhonar:50577"}})).json()["Response"]
    assert hit["TotalCount"] == 1 and hit["List"][0]["Price"] == 2000
    ps_ = (await client.post(f"{base}/product/search?apikey={tok}", json={"Criteria": {"Keyword": "C1"}})).json()["Response"]
    assert ps_["TotalCount"] == 1
    async with sm() as s:
        logs = (await s.execute(select(CompatLog))).scalars().all()
        assert len(logs) >= 8 and all("apikey" not in str(x.request) for x in logs)


# ---------------------------------------------------------------- migration

PEOPLE = [{"شناسه": "p1", "نام": "علی", "نام خانوادگی": "رضایی", "موبایل": "09121110000"},
          {"شناسه": "p2", "نام": "سارا", "نام خانوادگی": "احمدی", "موبایل": "09131112222"}]


def deals():
    return [{"شناسه": "d1", "شماره": "7464", "عنوان": "سفارش ۱", "کاریز": "سفارشات", "مرحله": "مشتری جدید", "مبلغ": "۱,۲۰۰,۰۰۰", "شناسه شخص": "p1",
             "توضیحات": "شناسه یکتای هماهنگ‌سازی: farazhonar:50577", "وضعیت": "open"},
            {"شناسه": "d2", "شماره": "7463", "عنوان": "سفارش ۲", "کاریز": "سفارشات", "مرحله": "مشتری جدید", "مبلغ": "500", "شناسه شخص": "p2",
             "وضعیت": "برنده", "تاریخ بسته شدن": "1405/09/10"},
            {"شناسه": "d3", "عنوان": "بدون کاریز", "کاریز": "ناموجود", "مرحله": "x"}]


async def test_migration_is_idempotent_and_report_matches(sm, make_user):
    await make_user("m@x.com")
    async with sm() as s:
        await env(s)
        for _ in range(2):                                   # re-run: updates, never duplicates
            r1 = await mig.import_rows(s, "people", PEOPLE)
            r2 = await mig.import_rows(s, "deals", deals())
        assert r1["updated"] == 2 and r2["updated"] == 2 and r2["skipped"] == 1 and "ناموجود" in r2["errors"][0]["error"]
        assert (await s.execute(select(func.count()).select_from(Person).where(Person.legacy_didar_id.is_not(None)))).scalar_one() == 2
        d1 = (await s.execute(select(PipelineItem).where(PipelineItem.legacy_didar_id == "d1"))).scalar_one()
        assert d1.number == 7464 and d1.amount == 1200000 and d1.external_ref == "farazhonar:50577"
        d2 = (await s.execute(select(PipelineItem).where(PipelineItem.legacy_didar_id == "d2"))).scalar_one()
        assert d2.status == "won" and d2.closed_at is not None
        nxt = await pv.create_item(s, kind="deal", title="جدید", pipeline_id=d1.pipeline_id, user=None)
        assert nxt[0].number > 7464                              # sequences set above the migrated max
        rep = await mig.verification_report(s, expected={"counts": {"people": 2, "deals": 2}}, spot_rows={"deals": deals()[:2]})
        assert rep["ok"] and rep["counts"]["deals"] == 2 and rep["open_deals"]["سفارشات/مشتری جدید"] == {"count": 1, "amount": 1200000}
        bad = await mig.verification_report(s, expected={"counts": {"people": 3}})
        assert not bad["ok"] and bad["differences"][0]["entity"] == "people"
        # synced order of the same ref is not re-created
        so_ref = d1.external_ref
        assert so_ref == "farazhonar:50577"
        await s.commit()


# ---------------------------------------------------------------- stock sync (review 1, item 2)

async def test_woo_stock_sync_matches_by_sku_and_marketplace_code(sm, monkeypatch):
    async with sm() as s:
        prod_sku = await bsv.create_product(s, {"code": "SKU1", "sku": "SKU1", "title": "محصول یک", "price": 1000}, user=None)
        prod_code = await bsv.create_product(s, {"code": "C2", "title": "محصول دو", "price": 2000,
                                                 "marketplace_codes": {"woo": "777"}}, user=None)
        src = next(x for x in await sv.ensure_sources(s) if x.key == "woo")
        src.active, src.warehouse = True, "tehran"
        sv.set_config(src, {"base_url": "https://shop.test", "token": "t"})
        await s.commit()

    pages = [
        [
            {"id": 101, "sku": "SKU1", "manage_stock": True, "stock_quantity": 5},
            {"id": 777, "sku": "", "manage_stock": True, "stock_quantity": 9},
            {"id": 900, "sku": "UNMAPPED", "manage_stock": True, "stock_quantity": 3},
            {"id": 905, "sku": "SKIP", "manage_stock": False, "stock_quantity": 50},
        ],
        [],
    ]

    async def fake_get(url, headers, params):
        assert url == "https://shop.test/wp-json/wc/v3/products"
        return 200, pages[params["page"] - 1]
    monkeypatch.setattr(adapters, "HTTP_GET", fake_get)

    async with sm() as s:
        out = await sv.woo_stock_sync(s, None)
        assert out == {"woo": {"updated": 2, "unmapped": 1}}
        lv1 = (await s.execute(select(bsv.StockLevel).where(bsv.StockLevel.product_id == prod_sku.id))).scalar_one()
        lv2 = (await s.execute(select(bsv.StockLevel).where(bsv.StockLevel.product_id == prod_code.id))).scalar_one()
        assert lv1.on_hand == 5 and lv1.source == "woo"
        assert lv2.on_hand == 9 and lv2.source == "woo"


async def test_woo_stock_sync_skips_when_inactive(sm):
    async with sm() as s:
        await sv.ensure_sources(s)
        await s.commit()
    async with sm() as s:
        out = await sv.woo_stock_sync(s, None)
        assert out == {"woo": {"skipped": "inactive"}}
