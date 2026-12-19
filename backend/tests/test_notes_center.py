"""Notes center (Didar «یادداشت‌ها»): filters, visibility, hashtag catalog and rename."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.activities import service as av
from app.modules.pipelines import service as pv
from tests.conftest import PASSWORD


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def hdr(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_hashtag_regex_stops_at_persian_punctuation():
    assert av.MENTION.findall("چک #چکی؛ و #نقدی، #بسته_بندی.") == ["چکی", "نقدی", "بسته_بندی"]


async def test_notes_center_filters_visibility_and_hashtags(sm, make_user, client):
    from app.modules.identity.models import VisibilityGroup
    boss = await make_user("boss@x.com", role="owner")
    async with sm() as s:
        g = VisibilityGroup(name="خودم", rules={"deal": "owner_only", "case": "owner_only", "person": "owner_only", "company": "owner_only"})
        s.add(g)
        await s.commit()
    alone = await make_user("alone@x.com", group=g)
    async with sm() as s:
        p = await pv.save_pipeline(s, kind="deal", name="فروش", stages_in=[pv.StageIn(name="جدید")])
        a, _ = await pv.create_item(s, kind="deal", title="الف", pipeline_id=p.id, owner_id=boss.id)
        b, _ = await pv.create_item(s, kind="deal", title="ب", pipeline_id=p.id, owner_id=alone.id)
        await av.add_note(s, boss, "پرداخت #قسطی شد", item_id=a.id)
        await av.add_note(s, alone, "پرداخت #نقدی", item_id=b.id)
        await s.commit()
    hb, ha = await hdr(client, "boss@x.com"), await hdr(client, "alone@x.com")
    r = (await client.get("/api/v1/notes", headers=hb)).json()
    assert r["total"] == 2 and r["items"][0]["link"]["href"].startswith("/deals/")
    assert (await client.get("/api/v1/notes", headers=ha)).json()["total"] == 1                  # only her own deal
    assert (await client.get("/api/v1/notes?hashtag=قسطی", headers=hb)).json()["total"] == 1
    assert (await client.get(f"/api/v1/notes?author_id={alone.id}", headers=hb)).json()["total"] == 1
    assert (await client.get("/api/v1/notes?kind=person", headers=hb)).json()["total"] == 0
    assert (await client.get("/api/v1/notes?q=نقدی", headers=hb)).json()["total"] == 1
    tags = {t["name"]: t for t in (await client.get("/api/v1/hashtags", headers=hb)).json()}
    assert set(tags) == {"قسطی", "نقدی"} and tags["قسطی"]["uses"] == 1                          # used tags self-register
    r = await client.patch(f"/api/v1/hashtags/{tags['قسطی']['id']}", headers=hb, json={"name": "اقساطی", "active": False})
    assert r.status_code == 200
    n = (await client.get("/api/v1/notes?hashtag=اقساطی", headers=hb)).json()
    assert n["total"] == 1 and "#اقساطی" in n["items"][0]["body"]
    assert (await client.post("/api/v1/hashtags", headers=ha, json={"name": "x"})).status_code == 403
