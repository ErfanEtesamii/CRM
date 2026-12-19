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
