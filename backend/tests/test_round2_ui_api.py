"""Round 2 UI endpoints: people/company header stats and the extra activity tab counts."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.conftest import PASSWORD


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def hdr(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_contact_stats_counts_vip_and_unowned(make_user, client):
    await make_user("boss@x.com", role="owner")
    h = await hdr(client, "boss@x.com")
    assert (await client.post("/api/v1/people", headers=h, json={"first_name": "علی", "last_name": "وی‌آی‌پی", "vip": True})).status_code == 201
    body = (await client.get("/api/v1/contacts/stats", headers=h)).json()
    assert body["person"]["total"] == 1 and body["person"]["vip"] == 1 and body["person"]["new_month"] == 1
    assert set(body["company"]) == {"total", "vip", "new_month", "no_owner", "mine"}


async def test_activity_query_counts_tomorrow_and_week(make_user, client):
    await make_user("boss@x.com", role="owner")
    h = await hdr(client, "boss@x.com")
    r = await client.post("/api/v1/activities/query", json={"tab": "past_to_today"}, headers=h)
    assert r.status_code == 200
    assert {"overdue", "today", "tomorrow", "week"} <= set(r.json()["counts"])


async def test_company_switch_requires_matching_email_account(make_user, client):
    from app.core.context import set_tenant
    import uuid as _uuid
    boss = await make_user("boss@x.com", role="owner")
    h = await hdr(client, "boss@x.com")
    other_tenant = _uuid.uuid4()
    r = await client.post(f"/api/v1/auth/switch-company/{other_tenant}", headers=h)
    assert r.status_code == 403
    companies = (await client.get("/api/v1/auth/companies", headers=h)).json()
    assert companies == [{"tenant_id": str(boss.tenant_id), "tenant_name": companies[0]["tenant_name"], "is_current": True}]
