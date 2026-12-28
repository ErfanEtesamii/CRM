"""Order automation: the API panel, the engine environment, the Didar-compatible API and the order webhook."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.secrets import decrypt_json
from app.main import app
from app.modules.activities.models import Activity, ActivityType, Attachment, Note
from app.modules.ordersync import bootstrap, runner, service
from app.modules.people.models import Person
from app.modules.pipelines.models import PipelineItem, Stage
from app.modules.sms.models import SmsLine
from tests.conftest import PASSWORD

BASE = "/api/v1/ordersync"


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def owner(client, make_user):
    await make_user("own@x.ir", role="owner")
    r = await client.post("/api/v1/auth/login", json={"email": "own@x.ir", "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _engine(sm, client):
    """(call(path, body) with the engine's key, ids)."""
    async with sm() as s:
        ids = await bootstrap.ensure(s)
        key = decrypt_json((await bootstrap.state_row(s)).token_enc)["t"]
        await s.commit()

    async def call(path, body=None, apikey=key):
        return await client.post(f"{BASE}/didar{path}", params={"apikey": apikey}, json=body or {})
    return call, ids


async def test_panel_masks_secrets_and_builds_env(client, owner, sm, make_user):
    r = await client.put(f"{BASE}/connections/basalam", headers=owner, json={"enabled": True, "config": {}})
    assert r.status_code == 400                                     # token required
    r = await client.put(f"{BASE}/connections/basalam", headers=owner,
                         json={"enabled": True, "config": {"access_token": "bs-secret"}})
    assert r.status_code == 200 and "bs-secret" not in r.text
    await client.put(f"{BASE}/connections/basalam", headers=owner, json={"enabled": True, "config": {"access_token": ""}})
    await client.put(f"{BASE}/connections/modirpayamak", headers=owner,
                     json={"enabled": True, "config": {"token": "mp-secret", "from_number": "+983000"}})
    r = await client.put(f"{BASE}/settings", headers=owner, json={
        "bale": {"enabled": True, "token": "bale-secret", "chats": [{"id": "11", "name": "مدیر"}]}})
    assert r.status_code == 200 and "bale-secret" not in r.text
    r = await client.put(f"{BASE}/settings", headers=owner, json={"extra_env": {"JWT_SECRET": "x"}})
    assert r.status_code == 400
    async with sm() as s:
        env, warnings = await service.build_env(s)
        line = (await s.execute(select(SmsLine))).scalar_one()
    assert env["ORDERSYNC_SOURCES"] == "basalam" and env["BASALAM_ACCESS_TOKEN"] == "bs-secret"
    assert env["BALE_BOT_TOKEN"] == "bale-secret" and env["BALE_CHAT_ID_1"] == "11"
    assert "TELEGRAM_BOT_TOKEN" not in env and env["CUSTOMER_SMS_ENABLED"] == "false"
    assert env["MODIR_PAYAMAK_TOKEN"] == "mp-secret" and line.driver_config["api_key"] == "mp-secret"
    assert env["DIDAR_BASE_URL"].endswith("/ordersync/didar") and not warnings
    await make_user("u@x.ir")
    r = await client.post("/api/v1/auth/login", json={"email": "u@x.ir", "password": PASSWORD})
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"{BASE}/connections", headers=other)).status_code == 403


async def test_engine_api_stores_an_order_like_didar(client, owner, sm):
    call, ids = await _engine(sm, client)
    assert (await call("/search/search", {"Keyword": "x", "Types": ["deal"]}, apikey="wrong")).status_code == 401
    contact = {"CustomerCode": "09121234567", "FirstName": "علی", "LastName": "رضایی", "MobilePhone": "09121234567",
               "ProvinceName": "تهران", "Addresses": {"KeyValues": [{"Key": "", "Value": "خیابان ۱", "Title": ""}]}}
    pid = (await call("/contact/save", {"Contact": contact})).json()["Response"]["Id"]
    assert (await call("/contact/save", {"Contact": contact})).json()["Response"]["Id"] == pid
    found = (await call("/search/search", {"Keyword": "09121234567", "Types": ["contact"]})).json()["Response"]["List"]
    assert found[0]["Id"] == pid and found[0]["CustomerCode"] == "09121234567"

    title = "گز " * 40                                               # a marketplace title used as the product code
    prod = (await call("/product/save", {"Product": {"Code": title.strip(), "Title": title, "UnitPrice": 1000,
                                                     "Unit": "عدد"}})).json()["Response"]["Id"]
    labels = (await client.get(f"{BASE}/didar/Label/GetDealLabels", params={
        "apikey": await _key(sm)})).json()["Response"]
    label = next(x["Id"] for x in labels if x["Title"] == "با سلام")
    ref = "شناسه یکتای هماهنگ‌سازی: basalam:77"
    deal = {"Deal": {"Title": "معامله علی رضایی", "PersonId": pid, "PipelineId": ids["DIDAR_PIPELINE_ID"],
                     "PipelineStageId": ids["DIDAR_PIPELINE_STAGE_ID"], "LabelIds": [label],
                     "Description": f"فروشگاه: باسلام\n{ref}"},
            "DealItems": [{"ProductId": prod, "Quantity": 3, "UnitPrice": 1000, "Discount": 100,
                           "Description": "کد رهگیری: 55"}]}
    did = (await call("/deal/save_v2", deal)).json()["Response"]["Id"]
    assert (await call("/deal/save_v2", deal)).json()["Response"]["Id"] == did          # idempotent
    hit = (await call("/search/search", {"Keyword": "basalam:77", "Types": ["deal"]})).json()["Response"]["List"]
    assert ref in hit[0]["Description"].splitlines()

    due = "2026-12-30T06:30:00.000Z"
    act = (await call("/activity/save", {"Activity": {"ActivityTypeId": ids["DIDAR_ACTIVITY_TYPE_SMS1_ID"],
                      "Title": "پیامک 1", "DealId": did, "DueDate": due}, "SetDone": False})).json()["Response"]["Id"]
    await call("/activity/save", {"Activity": {"ActivityTypeId": "00000000-0000-0000-0000-000000000000",
               "ResultNote": "ارسال به انبار", "DealId": did, "IsDone": True}})
    r = await client.post(f"{BASE}/didar/activity/AttachFilesToActivity", params={"apikey": await _key(sm)},
                          data={"activityId": act}, files=[("uploads", ("p.jpg", b"img", "image/jpeg"))])
    assert r.status_code == 200

    search = (await call("/deal/search_v2", {"Criteria": {"PipelineId": ids["DIDAR_PIPELINE_ID"],
                         "LabelIds": [label], "Status": "Pending"}, "From": 0, "Limit": 1})).json()["Response"]
    assert search["TotalCount"] == 1 and search["TotalPrice"] == 2700
    detail = (await call("/deal/getdealdetail", {"Id": did})).json()["Response"]
    assert detail["Person"]["DisplayName"] == "علی رضایی" and detail["Price"] == 2700
    async with sm() as s:
        item = (await s.execute(select(PipelineItem))).scalar_one()
        assert item.external_ref == "basalam:77" and item.owner_id and "کد رهگیری: 55" in item.description
        a = (await s.execute(select(Activity))).scalar_one()
        kind = await s.get(ActivityType, a.type_id)
        assert kind.name == "پیامک ۱" and a.due_time.strftime("%H:%M") == "10:00" and a.source == "sync"
        assert (await s.execute(select(Note.body))).scalar_one() == "ارسال به انبار"
        assert (await s.execute(select(Attachment.size))).scalar_one() == 3


async def _key(sm):
    async with sm() as s:
        return decrypt_json((await bootstrap.state_row(s)).token_enc)["t"]


async def test_generic_webhook(client, owner, sm):
    url = (await client.get(f"{BASE}/webhook", headers=owner)).json()["url"]
    path = url[url.index("/api/"):]
    order = {"source": "shop2", "source_label": "فروشگاه دوم", "order_id": "A-1", "price_unit": "toman",
             "customer": {"name": "مریم احمدی", "phone": "+989121111111", "city": "شیراز"},
             "items": [{"title": "سوهان", "quantity": 2, "unit_price": 5000}]}
    assert (await client.post("/api/v1/hooks/orders/bad", json=order)).status_code == 401
    first = (await client.post(path, json=order)).json()
    again = (await client.post(path, json=order)).json()
    assert first["created"] and not again["created"] and first["id"] == again["id"]
    assert (await client.post(path, json={**order, "source": "digikala"})).status_code == 422
    async with sm() as s:
        item = (await s.execute(select(PipelineItem))).scalar_one()
        assert item.amount == 100_000 and item.external_ref == "shop2:A-1"
        assert (await s.get(Stage, item.stage_id)).name == "مشتری جدید"
        assert (await s.execute(select(func.count(Activity.id)))).scalar() == 6
        assert (await s.execute(select(func.count(Person.id)).where(Person.system_key.is_(None)))).scalar() == 1


async def test_runner_starts_restarts_and_stops_the_engine(client, owner, sm, tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(runner, "data_dir", lambda: tmp_path)
    engine = runner.Engine([sys.executable, "-c", "import time,os; print(os.environ.get('JWT_SECRET')); time.sleep(60)"])
    await runner.tick(engine)
    assert not engine.running
    assert (await client.post(f"{BASE}/start", headers=owner)).status_code == 200
    await runner.tick(engine)
    first = engine.process.pid
    await runner.tick(engine)
    assert engine.process.pid == first
    await client.post(f"{BASE}/restart", headers=owner)
    await runner.tick(engine)
    assert engine.running and engine.process.pid != first
    for _ in range(100):
        if engine.lines:
            break
        import asyncio
        await asyncio.sleep(0.05)
    assert engine.lines[-1] == "None"                               # the CRM's own secrets are not inherited
    status = (await client.get(f"{BASE}/status", headers=owner)).json()
    assert status["running"] and status["runner_alive"]
    await client.post(f"{BASE}/stop", headers=owner)
    await runner.tick(engine)
    assert not engine.running


async def test_panel_dashboard_orders_followups_and_manual_order(client, owner, sm):
    client.headers.update(owner)
    order = {"customer": {"name": "مینا احمدی", "phone": "09121112233", "city": "تبریز"},
             "items": [{"title": "گز ویژه", "quantity": 2, "unit_price": 100000}]}
    made = await client.post("/api/v1/ordersync/orders/manual", json=order)
    assert made.status_code == 201 and made.json()["created"]
    assert (await client.post("/api/v1/ordersync/orders/manual",
                              json={**order, "customer": {}})).status_code == 400

    d = (await client.get("/api/v1/ordersync/dashboard?days=7")).json()
    assert d["today"] == {"orders": 1, "revenue": 2_000_000, "average": 2_000_000, "lost": 0}
    assert len(d["daily"]) == 7 and d["daily"][-1]["sources"] == {"manual": 1}
    assert d["products"][0]["title"] == "گز ویژه" and d["cities"] == [{"city": "تبریز", "count": 1}]
    assert [s["count"] for s in d["stages"]] == [1, 0, 0, 0]

    for query in ("", "q=مینا", "q=09121112233", "q=۱۱۱۲۲۳۳", "source=manual&days=1&status=open"):
        found = (await client.get(f"/api/v1/ordersync/orders?{query}")).json()
        assert found["total"] == 1, query
    row = found["items"][0]
    assert row["person"]["phone"].endswith("9121112233") and row["pending"] == 6 and row["source_label"] == "ثبت دستی"
    assert (await client.get("/api/v1/ordersync/orders?q=%25")).json()["total"] == 0
    assert (await client.get("/api/v1/ordersync/orders?source=basalam")).json()["total"] == 0

    tasks = (await client.get("/api/v1/ordersync/followups")).json()
    assert {t["item_id"] for t in tasks} <= {row["id"]}
    health = (await client.get("/api/v1/ordersync/sources")).json()
    assert {h["source"] for h in health} >= {"basalam", "farazhonar"} and not any(h["enabled"] for h in health)


async def test_bot_test_and_chat_discovery(client, owner, sm, monkeypatch):
    client.headers.update(owner)
    from app.modules.ordersync import panel
    assert (await client.post("/api/v1/ordersync/bots/telegram/test")).status_code == 400       # no token yet
    await client.put("/api/v1/ordersync/settings", json={"telegram": {
        "enabled": True, "token": "123:secret-token", "chats": [{"id": "42", "name": "a"}]}})
    calls = []

    async def fake(url, method, **params):
        calls.append((method, params))
        return {"ok": True, "result": [{"message": {"chat": {"id": 42, "first_name": "علی"}}}]}

    monkeypatch.setattr(panel, "_bot_call", fake)
    assert (await client.post("/api/v1/ordersync/bots/telegram/test")).json()["results"][0]["ok"]
    assert (await client.get("/api/v1/ordersync/bots/telegram/chats")).json() == [{"id": "42", "name": "علی"}]
    await client.post("/api/v1/ordersync/start")
    assert (await client.get("/api/v1/ordersync/bots/telegram/chats")).status_code == 409
    assert [c[0] for c in calls] == ["sendMessage", "getUpdates"]


async def test_followup_checklist_is_editable(client, owner, sm):
    client.headers.update(owner)
    r = await client.put("/api/v1/ordersync/settings", json={"checklist": {
        "builtin": {"SMS2": {"enabled": False}, "NEW_CALL": {"title": "زنگ خوش‌آمد", "shift_hours": 2},
                    "nope": {"enabled": False}},
        "custom": [{"title": "ارسال کاتالوگ", "after_hours": 24, "type": "SMS1"}, {"title": " "}]}})
    assert r.status_code == 200 and list(r.json()["settings"]["checklist"]["builtin"]) == ["SMS2", "NEW_CALL"]
    order = {"customer": {"name": "مینا احمدی", "phone": "09121112233"}, "items": [{"title": "گز", "unit_price": 1000}]}
    made = (await client.post("/api/v1/ordersync/orders/manual", json=order)).json()
    async with sm() as s:
        titles = set((await s.execute(select(Activity.title).where(Activity.item_id == uuid.UUID(made["id"])))).scalars())
    assert titles == {"زنگ خوش‌آمد", "پیامک 1", "ارسال محصول", "پیامک 3", "تماس رضایت", "ارسال کاتالوگ"}


async def test_sms_panel_hands_commands_to_the_engine(client, owner, sm, tmp_path, monkeypatch):
    import json, time
    from app.modules.ordersync import panel
    client.headers.update(owner)
    monkeypatch.setattr(panel, "_panel_dir", lambda: tmp_path)
    assert (await client.get("/api/v1/ordersync/sms")).json()["live"] is False
    assert (await client.post("/api/v1/ordersync/sms/start", json={})).status_code == 409   # engine not running
    (tmp_path / "state.json").write_text(json.dumps({"at": time.time(), "results": []}))

    async def answer(_seconds):          # stands in for the engine
        for path in (tmp_path / "inbox").glob("*.json"):
            command = json.loads(path.read_text())
            (tmp_path / "state.json").write_text(json.dumps({"at": time.time(), "results": [
                {"id": command["id"], "ok": command["action"] != "clear", "message": command["args"]["phone"]}]}))
            path.unlink()

    monkeypatch.setattr(panel.asyncio, "sleep", answer)
    r = await client.post("/api/v1/ordersync/sms/demo", json={"phone": "0912"})
    assert r.status_code == 200 and r.json() == {"message": "0912"}
    assert (await client.post("/api/v1/ordersync/sms/clear", json={})).status_code == 400
    await client.put("/api/v1/ordersync/settings", json={"customer_sms": {"hidden_buttons": ["demo"], "text": "{name} سلام"}})
    assert (await client.post("/api/v1/ordersync/sms/demo", json={})).status_code == 403
    async with sm() as s:
        env, _ = await service.build_env(s)
    assert env["CUSTOMER_SMS_HIDDEN"] == "demo"
