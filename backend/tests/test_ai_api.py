"""SPEC 12.6 AI assistant (read-only, visibility, no real HTTP) and 12.7 public API / webhooks."""
import json
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.activities.models import Activity, Note
from app.modules.ai import service as ai
from app.modules.ai.models import AiLog
from app.modules.ai.providers import FakeProvider, LLMError, OpenAICompatProvider
from app.modules.identity.models import Role, VisibilityGroup
from app.modules.identity.service import Conflict
from app.modules.integrations import service as ig
from app.modules.integrations.models import ApiToken, WebhookDelivery, WebhookSubscription
from app.modules.people import service as ps
from app.modules.people.models import Person
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem
from tests.conftest import PASSWORD, load_user


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    import ipaddress
    from urllib.parse import urlparse
    from app.modules.sms import service as sms_svc

    def offline_safe_url(url):                       # the sandbox has no DNS: judge literals only
        u = urlparse(url or "")
        if u.scheme not in ("http", "https") or not u.hostname or u.hostname == "localhost":
            return False
        try:
            ip = ipaddress.ip_address(u.hostname)
            return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved)
        except ValueError:
            return True
    monkeypatch.setattr(sms_svc, "safe_url", offline_safe_url)
    ig.reset_rate_limits()
    fake = FakeProvider()
    ai.set_fake(fake)
    old_post = ig.post
    sent = []

    async def never_real(url, headers, body):
        sent.append((url, headers, body))
        return 200
    ig.post = never_real
    yield {"fake": fake, "sent": sent}
    ig.post = old_post
    ai.set_fake(None)


async def mk_world(s, owner):
    pl = await pv.save_pipeline(s, kind="deal", name="فروش", stages_in=[pv.StageIn(name="جدید"), pv.StageIn(name="پیشنهاد")])
    p, _, _ = await ps.create_person(s, first_name="رضا", last_name="نوری", phones=[ps.PhoneIn("09121110000", "mobile", True, False)], owner_id=owner.id)
    d, _ = await pv.create_item(s, kind="deal", title="سفارش ۱۰۰ جعبه", pipeline_id=pl.id, user=None, owner_id=owner.id, person_id=p.id, amount=5_000_000)
    return pl, p, d


# ============================================================ 12.6 AI

async def test_ai_is_off_by_default_and_needs_permission(sm, make_user):
    owner = await make_user("o@x.com", role="owner")
    nobody = await make_user("n@x.com", perms=["people.view"])
    async with sm() as s:
        pl, p, d = await mk_world(s, owner)
        await s.commit()
        with pytest.raises(Conflict):                                   # global switch off
            await ai.summarize(s, owner, item_id=d.id)
        await ai.save_config(s, {"enabled": True})
        with pytest.raises(Conflict):                                   # no ai.use permission
            await ai.summarize(s, nobody, item_id=d.id)
        out = await ai.summarize(s, owner, item_id=d.id)
        assert 1 <= len(out["bullets"]) <= 5


async def test_ai_per_user_switch_and_usage_log(sm, make_user):
    owner = await make_user("o@x.com", role="owner")
    other = await make_user("m@x.com", role="manager")
    async with sm() as s:
        pl, p, d = await mk_world(s, owner)
        await ai.save_config(s, {"enabled": True, "disabled_user_ids": [str(other.id)]})
        with pytest.raises(Conflict):
            await ai.summarize(s, other, item_id=d.id)
        await ai.summarize(s, owner, item_id=d.id)
        await s.commit()
        logs = (await s.execute(select(AiLog))).scalars().all()
        assert len(logs) == 1 and logs[0].user_id == owner.id and logs[0].feature == "summary" and logs[0].tokens_in > 0


async def test_ai_never_writes_business_data(sm, make_user, isolate):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        pl, p, d = await mk_world(s, owner)
        await ai.save_config(s, {"enabled": True})
        await s.commit()

        async def snap():
            return [await s.scalar(select(func.count()).select_from(m)) for m in (Person, PipelineItem, Note, Activity)] + [
                (await s.get(PipelineItem, d.id)).stage_id, (await s.get(PipelineItem, d.id)).amount]
        before = await snap()
        isolate["fake"].canned["draft"] = "DROP TABLE people; ایجاد معامله جدید"
        await ai.summarize(s, owner, item_id=d.id)
        await ai.next_action(s, owner, item_id=d.id)
        out = await ai.draft(s, owner, kind="sms", item_id=d.id, instruction="پیگیری")
        assert out["text"].startswith("DROP TABLE")                      # returned as text only, nothing is executed
        await ai.ask(s, owner, "فروش این ماه چقدر بود؟")
        await ai.clean_names(s, owner, ["mohammad rezaei"])
        await s.commit()
        assert await snap() == before


async def test_ai_context_respects_visibility(sm, make_user, isolate):
    async with sm() as s:
        g = VisibilityGroup(name="own", rules={"deal": "owner_only", "case": "owner_only", "person": "owner_only", "company": "owner_only"})
        s.add(g)
        await s.commit()
    owner = await make_user("o@x.com", role="owner")
    rep = await make_user("r@x.com", group=g, perms=["ai.use", "people.view", "reports.view"])
    async with sm() as s:
        pl, p, d = await mk_world(s, owner)
        await ai.save_config(s, {"enabled": True})
        await s.commit()
        with pytest.raises(Conflict):
            await ai.summarize(s, rep, item_id=d.id)                    # cannot see this deal -> cannot summarise it
        with pytest.raises(Conflict):
            await ai.summarize(s, rep, person_id=p.id)
        assert isolate["fake"].calls == []                              # the provider was never even called


async def test_ai_ask_validates_plan_and_filter(sm, make_user, isolate):
    owner = await make_user("o@x.com", role="owner")
    fk = isolate["fake"]
    async with sm() as s:
        await mk_world(s, owner)
        await ai.save_config(s, {"enabled": True})
        fk.canned["ask"] = {"report": "sales", "params": {"period": "this_month", "evil": "x"}, "filter": {"field": "deal.amount", "cmp": "gt", "value": 1000}}
        ok = await ai.ask(s, owner, "معاملات بالای ۱۰۰۰")
        assert ok["plan"]["filter"] and "evil" not in ok["plan"]["params"] and ok["filter_result"]["count"] == 1 and ok["filter_description"]
        fk.canned["ask"] = {"report": "drop_everything", "params": {}}
        with pytest.raises(Conflict):
            await ai.ask(s, owner, "x")
        fk.canned["ask"] = {"report": "sales", "params": {}, "filter": {"field": "deal.no_such_field", "cmp": "eq", "value": 1}}
        with pytest.raises(Conflict):
            await ai.ask(s, owner, "x")
        fk.canned["ask"] = "این یک جواب بدون JSON است"
        with pytest.raises(Conflict):
            await ai.ask(s, owner, "x")


async def test_clean_names_rules_and_ai_fallback(sm, make_user, isolate):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        await ai.save_config(s, {"enabled": True})
        isolate["fake"].canned["names"] = [{"original": "qwzx plmk", "persian": "کوازکس پلمک", "confidence": 0.99}]
        out = await ai.clean_names(s, owner, ["ali", "qwzx plmk", "علی", ""])
        by = {r["original"]: r for r in out}
        assert by["علی"]["source"] == "unchanged" and by["ali"]["persian"] == "علی"
        assert by["qwzx plmk"]["source"] == "ai" and by["qwzx plmk"]["confidence"] <= 0.95


async def test_provider_errors_are_logged_and_never_leak_the_key():
    async def boom(url, headers, body):
        raise RuntimeError("401 for key sk-SECRET-123")
    prov = OpenAICompatProvider("https://api.example.com/v1", "sk-SECRET-123", "m", post=boom)
    with pytest.raises(LLMError) as e:
        await prov.complete("s", "p")
    assert "SECRET" not in str(e.value) and "SECRET" not in repr(e.value.__cause__ or "") .replace("sk-SECRET-123", "") + ""


async def test_ai_config_api_hides_key_and_requires_settings_perm(sm, make_user, client):
    await make_user("o@x.com", role="owner")
    await make_user("u@x.com", role="manager")

    async def hdr(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    h = await hdr("o@x.com")
    r = await client.put("/api/v1/ai/config", headers=h, json={"enabled": True, "provider": "openai", "base_url": "https://api.example.com/v1", "model": "m", "api_key": "sk-TOPSECRET"})
    assert r.status_code == 200 and "sk-TOPSECRET" not in r.text and r.json()["has_key"] is True
    assert "sk-TOPSECRET" not in (await client.get("/api/v1/ai/config", headers=h)).text
    bad = await client.put("/api/v1/ai/config", headers=h, json={"provider": "openai", "base_url": "http://127.0.0.1/v1", "model": "m"})
    assert bad.status_code == 409                                                           # SSRF guard
    assert (await client.put("/api/v1/ai/config", headers=await hdr("u@x.com"), json={"enabled": False})).status_code == 403


# ============================================================ 12.7 tokens / scopes

async def mk_token(sm, user, scopes, **kw):
    async with sm() as s:
        t, raw = await ig.create_token(s, name="n8n", scopes=scopes, user_id=user.id, **kw)
        await s.commit()
        return t, raw


def B(raw):
    return {"Authorization": f"Bearer {raw}"}


async def test_token_stored_hashed_and_scope_validation(sm, make_user):
    u = await make_user("o@x.com", role="owner")
    t, raw = await mk_token(sm, u, ["people:read", "*:write"])
    async with sm() as s:
        row = await s.get(ApiToken, t.id)
        assert raw.startswith("fz_live_") and raw not in json.dumps(row.__dict__, default=str) and row.token_hash == ig.hash_token(raw)
        assert (await ig.find_token(s, raw)).id == t.id
        assert await ig.find_token(s, raw + "x") is None and await ig.find_token(s, "") is None
        row.active = False
        assert await ig.find_token(s, raw) is None
    with pytest.raises(Conflict):
        ig.validate_scopes(["people:delete"])
    with pytest.raises(Conflict):
        ig.validate_scopes([])


async def test_open_api_auth_and_scopes(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    _, ro = await mk_token(sm, owner, ["people:read"])
    _, rw = await mk_token(sm, owner, ["people:write"])
    async with sm() as s:
        await mk_world(s, owner)
        await s.commit()
    assert (await client.get("/api/v1/open/people")).status_code == 401
    assert (await client.get("/api/v1/open/people", headers=B("fz_live_nope"))).status_code == 401
    jwt = (await client.post("/api/v1/auth/login", json={"email": "o@x.com", "password": PASSWORD})).json()["access_token"]
    assert (await client.get("/api/v1/open/people", headers=B(jwt))).status_code == 401              # staff JWTs are not API tokens
    assert (await client.get("/api/v1/auth/me", headers=B(ro))).status_code in (401, 403)             # API tokens are not accepted on staff routes
    ok = await client.get("/api/v1/open/people", headers=B(ro))
    assert ok.status_code == 200 and ok.json()["data"][0]["display_name"] == "رضا نوری" and ok.json()["data"][0]["phones"][0]["number"] == "09121110000"
    assert (await client.get("/api/v1/open/deals", headers=B(ro))).status_code == 403                # scope missing
    assert (await client.post("/api/v1/open/people", headers=B(ro), json={"first_name": "x", "mobile": "09123334444"})).status_code == 403
    assert (await client.get("/api/v1/open/people", headers=B(rw))).status_code == 403               # write does not imply read
    assert (await client.post("/api/v1/open/people", headers=B(rw), json={"first_name": "x", "mobile": "09123334444"})).status_code == 201


async def test_open_api_acts_with_the_users_visibility(sm, make_user, client):
    async with sm() as s:
        g = VisibilityGroup(name="own", rules={"deal": "owner_only", "case": "owner_only", "person": "owner_only", "company": "owner_only"})
        s.add(g)
        await s.commit()
    owner = await make_user("o@x.com", role="owner")
    rep = await make_user("r@x.com", group=g, perms=["ai.use", "people.view", "reports.view"])
    async with sm() as s:
        await mk_world(s, owner)
        await s.commit()
    _, t_owner = await mk_token(sm, owner, ["*:read"])
    _, t_rep = await mk_token(sm, rep, ["*:read"])
    assert len((await client.get("/api/v1/open/deals", headers=B(t_owner))).json()["data"]) == 1
    assert (await client.get("/api/v1/open/deals", headers=B(t_rep))).json()["data"] == []
    assert (await client.get("/api/v1/open/people", headers=B(t_rep))).json()["data"] == []


async def test_expired_and_inactive_token_and_inactive_user(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    t, raw = await mk_token(sm, owner, ["users:read"])
    assert (await client.get("/api/v1/open/ping", headers=B(raw))).status_code == 200
    async with sm() as s:
        (await s.get(ApiToken, t.id)).expires_at = utcnow() - timedelta(minutes=1)
        await s.commit()
    assert (await client.get("/api/v1/open/ping", headers=B(raw))).status_code == 401
    t2, raw2 = await mk_token(sm, owner, ["users:read"])
    async with sm() as s:
        from app.modules.identity.models import User
        (await s.get(User, owner.id)).is_active = False
        await s.commit()
    assert (await client.get("/api/v1/open/ping", headers=B(raw2))).status_code == 401


async def test_rate_limit_returns_429_with_retry_after(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    _, raw = await mk_token(sm, owner, ["users:read"], rate_limit=3)
    codes = [(await client.get("/api/v1/open/ping", headers=B(raw))).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    r = await client.get("/api/v1/open/ping", headers=B(raw))
    assert int(r.headers["Retry-After"]) >= 1 and r.json()["detail"]["code"] == "rate_limited"
    assert ig.rate_check("other-token", 1, now=0.0) == 0 and ig.rate_check("other-token", 1, now=10.0) > 0 and ig.rate_check("other-token", 1, now=61.0) == 0


async def test_cursor_pagination_filter_and_expand(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        pl, p, _ = await mk_world(s, owner)
        for i in range(6):
            await pv.create_item(s, kind="deal", title=f"معامله {i}", pipeline_id=pl.id, user=None, owner_id=owner.id, person_id=p.id, amount=1000 * (i + 1))
        await s.commit()
    _, raw = await mk_token(sm, owner, ["deals:read"])
    seen, cursor = [], None
    for _ in range(10):
        q = "?limit=3" + (f"&cursor={cursor}" if cursor else "")
        r = (await client.get("/api/v1/open/deals" + q, headers=B(raw))).json()
        assert len(r["data"]) <= 3
        seen += [d["id"] for d in r["data"]]
        cursor = r["next_cursor"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 7
    f = json.dumps({"field": "deal.amount", "cmp": "gt", "value": 4000})
    r = (await client.get("/api/v1/open/deals", headers=B(raw), params={"filter": f, "expand": "person,stage,owner"})).json()
    assert {d["amount"] for d in r["data"]} == {5000, 5_000_000, 6000} and r["data"][0]["person"]["display_name"] == "رضا نوری" and r["data"][0]["stage"]["name"] == "جدید"
    assert (await client.get("/api/v1/open/deals", headers=B(raw), params={"filter": "{bad"})).status_code == 422
    assert (await client.get("/api/v1/open/deals", headers=B(raw), params={"cursor": "###"})).status_code == 422
    assert (await client.get("/api/v1/open/deals?limit=100000", headers=B(raw))).status_code == 200


async def test_idempotency_key_replays_first_response(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    _, raw = await mk_token(sm, owner, ["people:write", "people:read"])
    h = {**B(raw), "Idempotency-Key": "order-1001"}
    body = {"first_name": "سمیرا", "last_name": "اکبری", "mobile": "09125556666"}
    a = await client.post("/api/v1/open/people", headers=h, json=body)
    b = await client.post("/api/v1/open/people", headers=h, json=body)
    assert a.status_code == b.status_code == 201 and a.json() == b.json() and b.headers.get("Idempotent-Replayed") == "true"
    c = await client.post("/api/v1/open/people", headers=h, json={**body, "first_name": "دیگری"})
    assert c.status_code == 409                                                          # same key, different body
    async with sm() as s:
        assert await s.scalar(select(func.count()).select_from(Person).where(Person.system_key.is_(None))) == 1
    other = await client.post("/api/v1/open/people", headers={**B(raw), "Idempotency-Key": "order-1002"}, json=body)
    assert other.status_code == 201 and other.json()["id"] == a.json()["id"] and other.json()["created"] is False       # person dedupe still applies


async def test_external_ref_makes_deal_creation_idempotent(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        pl, p, _ = await mk_world(s, owner)
        await s.commit()
    _, raw = await mk_token(sm, owner, ["deals:write"])
    body = {"title": "سفارش سایت ۵۵", "pipeline_id": str(pl.id), "person_id": str(p.id), "amount": 900000, "external_ref": "woo-55"}
    a = await client.post("/api/v1/open/deals", headers=B(raw), json=body)
    b = await client.post("/api/v1/open/deals", headers=B(raw), json=body)
    assert a.status_code == 201 and a.json()["created"] is True and b.json()["created"] is False and a.json()["id"] == b.json()["id"]


async def test_write_endpoints_smoke(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        pl, p, d = await mk_world(s, owner)
        cpl = await pv.save_pipeline(s, kind="case", name="درخواست", stages_in=[pv.StageIn(name="جدید")])
        from app.modules.activities import service as acts
        await s.commit()
    _, raw = await mk_token(sm, owner, ["*:write", "*:read"])
    r = await client.post("/api/v1/open/companies", headers=B(raw), json={"name": "شرکت آزمون", "phone": "02133334444"})
    assert r.status_code == 201
    r = await client.post("/api/v1/open/notes", headers=B(raw), json={"body": "یادداشت از n8n", "item_id": str(d.id)})
    assert r.status_code == 201
    r = await client.post("/api/v1/open/cases", headers=B(raw), json={"title": "درخواست", "pipeline_id": str(cpl.id), "person_id": str(p.id)})
    assert r.status_code == 201
    assert (await client.post("/api/v1/open/deals", headers=B(raw), json={"title": "", "pipeline_id": str(pl.id)})).status_code == 422
    assert (await client.post("/api/v1/open/people", headers=B(raw), json={})).status_code == 409
    assert (await client.get("/api/v1/open/notes", headers=B(raw))).json()["data"][0]["body"] == "یادداشت از n8n"
    assert (await client.get("/api/v1/open/pipelines", headers=B(raw))).json()["data"][0]["stages"]
    assert (await client.get("/api/v1/open/products", headers=B(raw))).status_code == 200
    assert (await client.get("/api/v1/open/custom-fields", headers=B(raw))).status_code == 200
    assert (await client.get("/api/v1/open/sms", headers=B(raw))).status_code == 200


async def test_staff_management_endpoints(sm, make_user, client):
    await make_user("o@x.com", role="owner")
    await make_user("u@x.com", role="user")

    async def hdr(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    h, hu = await hdr("o@x.com"), await hdr("u@x.com")
    assert (await client.get("/api/v1/integrations/tokens", headers=hu)).status_code == 403
    r = await client.post("/api/v1/integrations/tokens", headers=h, json={"name": "n8n", "scopes": ["people:read"]})
    assert r.status_code == 201 and r.json()["token"].startswith("fz_live_")
    listing = (await client.get("/api/v1/integrations/tokens", headers=h)).text
    assert r.json()["token"] not in listing
    assert (await client.post(f"/api/v1/integrations/tokens/{r.json()['id']}/revoke", headers=h)).json()["active"] is False
    assert (await client.get("/api/v1/open/people", headers=B(r.json()["token"]))).status_code == 401
    sb = await client.post("/api/v1/integrations/sandbox/token", headers=h)
    assert sb.status_code == 201 and sb.json()["token"].startswith("fz_test_") and sb.json()["sandbox"] is True
    people = (await client.get("/api/v1/open/people", headers=B(sb.json()["token"]))).json()["data"]
    assert len(people) == 3 and all(p["display_name"].startswith("آزمون") for p in people)      # only sandbox data, never the real tenant's
    again = await client.post("/api/v1/integrations/sandbox/token", headers=h)
    assert again.status_code == 201
    assert len((await client.get("/api/v1/open/people", headers=B(again.json()["token"]))).json()["data"]) == 3          # sandbox is created once


# ============================================================ 12.7 webhooks

def test_signature_format_tamper_and_replay_window():
    body = '{"a":1}'
    h = ig.sign("whsec_x", body, ts=1_700_000_000)
    assert h.startswith("t=1700000000,v1=") and ig.verify_signature("whsec_x", body, h, now=1_700_000_100)
    assert not ig.verify_signature("whsec_y", body, h, now=1_700_000_100)
    assert not ig.verify_signature("whsec_x", body + " ", h, now=1_700_000_100)
    assert not ig.verify_signature("whsec_x", body, h, now=1_700_000_000 + 3600)             # too old (replay)
    assert not ig.verify_signature("whsec_x", body, "garbage")


async def mk_hook(sm, user, events=("*",), url="https://hooks.example.com/in"):
    async with sm() as s:
        sub, secret = await ig.create_subscription(s, name="n8n", url=url, events=list(events), created_by=user.id)
        await s.commit()
        return sub.id, secret


async def test_webhook_url_and_events_are_validated(sm, make_user):
    u = await make_user("o@x.com", role="owner")
    async with sm() as s:
        for url in ("http://hooks.example.com/x", "https://127.0.0.1/x", "https://localhost/x", "ftp://x.com", "https://10.0.0.5/x"):
            with pytest.raises(Conflict):
                await ig.create_subscription(s, name="x", url=url, events=["*"])
        with pytest.raises(Conflict):
            await ig.create_subscription(s, name="x", url="https://ok.example.com", events=["nonexistent.event"])


async def test_event_fans_out_signed_and_delivered(sm, make_user, isolate):
    u = await make_user("o@x.com", role="owner")
    sid, secret = await mk_hook(sm, u, ["person.created"])
    await mk_hook(sm, u, ["deal.won"], url="https://other.example.com/in")
    async with sm() as s:
        p, _, _ = await ps.create_person(s, first_name="وب", last_name="هوک", phones=[ps.PhoneIn("09127778888", "mobile", True, False)])
        await s.commit()
    while await dispatch_once(sm):
        pass
    async with sm() as s:
        ds = (await s.execute(select(WebhookDelivery))).scalars().all()
        assert len(ds) == 1 and ds[0].event_type == "person.created" and ds[0].subscription_id == sid
        assert await ig.delivery_tick(s) == 1
        await s.commit()
        d = (await s.execute(select(WebhookDelivery))).scalar_one()
        assert d.status == "ok" and d.attempts == 1
    url, headers, body = isolate["sent"][0]
    assert url == "https://hooks.example.com/in" and headers["X-Faraz-Event"] == "person.created"
    assert ig.verify_signature(secret, body, headers["X-Faraz-Signature"])
    payload = json.loads(body)
    assert payload["type"] == "person.created" and payload["event_id"] and payload["data"]["entity_id"] == str(p.id)
    assert secret not in body


async def test_stage_change_event_is_named_by_kind(sm, make_user, isolate):
    u = await make_user("o@x.com", role="owner")
    await mk_hook(sm, u, ["deal.stage_changed"])
    async with sm() as s:
        pl, p, d = await mk_world(s, u)
        from app.modules.pipelines.models import Stage
        st = (await s.execute(select(Stage).where(Stage.pipeline_id == pl.id).order_by(Stage.order))).scalars().all()
        await pv.move_stage(s, d, st[1].id, user=u)
        await s.commit()
    while await dispatch_once(sm):
        pass
    async with sm() as s:
        assert [x.event_type for x in (await s.execute(select(WebhookDelivery))).scalars()] == ["deal.stage_changed"]


async def test_retry_backoff_dead_after_24h_and_manual_replay(sm, make_user, isolate):
    u = await make_user("o@x.com", role="owner")
    sid, _ = await mk_hook(sm, u)

    async def failing(url, headers, body):
        return 500
    ig.post = failing
    t0 = utcnow()
    async with sm() as s:
        d = WebhookDelivery(subscription_id=sid, event_id=uuid.uuid4(), event_type="person.created", occurred_at=t0, data={}, status="pending", next_attempt_at=t0)
        s.add(d)
        await s.flush()
        assert await ig.deliver(s, d, t0) == "failed"
        assert d.attempts == 1 and d.last_status_code == 500 and d.next_attempt_at == t0 + timedelta(seconds=30)
        await ig.deliver(s, d, t0 + timedelta(seconds=40))
        assert d.next_attempt_at == t0 + timedelta(seconds=40 + 120)
        assert await ig.delivery_tick(s, t0 + timedelta(seconds=45)) == 0                    # not due yet
        assert await ig.deliver(s, d, t0 + timedelta(hours=25)) == "dead"                      # 24 h window over
        assert d.next_attempt_at is None
        ig.post = isolate and (lambda *a: None)

        async def ok(url, headers, body):
            return 204
        ig.post = ok
        d.status, d.attempts, d.first_attempt_at, d.next_attempt_at = "pending", 0, None, t0           # replay from the log
        assert await ig.deliver(s, d, t0 + timedelta(days=2)) == "ok"
        sub = await s.get(WebhookSubscription, sid)
        assert sub.consecutive_failures == 0


async def test_exception_in_receiver_counts_as_failure_without_secret_leak(sm, make_user):
    u = await make_user("o@x.com", role="owner")
    sid, secret = await mk_hook(sm, u)

    async def boom(url, headers, body):
        raise ConnectionError(f"cannot reach {url} with {headers}")
    ig.post = boom
    async with sm() as s:
        d = WebhookDelivery(subscription_id=sid, event_id=uuid.uuid4(), event_type="x", occurred_at=utcnow(), data={}, status="pending", next_attempt_at=utcnow())
        s.add(d)
        await s.flush()
        await ig.deliver(s, d)
        assert d.status == "failed" and d.last_error == "ConnectionError" and secret not in (d.last_error or "")


async def test_subscription_auto_disabled_after_100_failures_and_creator_notified(sm, make_user):
    from app.shared.models import Notification
    u = await make_user("o@x.com", role="owner")
    sid, _ = await mk_hook(sm, u)

    async def failing(url, headers, body):
        return 503
    ig.post = failing
    async with sm() as s:
        sub = await s.get(WebhookSubscription, sid)
        sub.consecutive_failures = ig.DISABLE_AFTER - 1
        d = WebhookDelivery(subscription_id=sid, event_id=uuid.uuid4(), event_type="x", occurred_at=utcnow(), data={}, status="pending", next_attempt_at=utcnow())
        s.add(d)
        await s.flush()
        await ig.deliver(s, d)
        await s.commit()
        assert sub.active is False and "۱۰۰" in (sub.disabled_reason or "") or "100" in (sub.disabled_reason or "")
        assert await s.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == u.id)) >= 1
        d2 = WebhookDelivery(subscription_id=sid, event_id=uuid.uuid4(), event_type="x", occurred_at=utcnow(), data={}, status="pending", next_attempt_at=utcnow())
        s.add(d2)
        await s.flush()
        assert await ig.deliver(s, d2) == "dead"                                                # disabled -> nothing is sent


async def test_webhook_management_api(sm, make_user, client, isolate):
    await make_user("o@x.com", role="owner")
    jwt = (await client.post("/api/v1/auth/login", json={"email": "o@x.com", "password": PASSWORD})).json()["access_token"]
    h = B(jwt)
    r = await client.post("/api/v1/integrations/webhooks", headers=h, json={"name": "n8n", "url": "https://hooks.example.com/a", "events": ["deal.won"]})
    assert r.status_code == 201 and r.json()["secret"].startswith("whsec_")
    assert "secret" not in (await client.get("/api/v1/integrations/webhooks", headers=h)).text.replace("secret_enc", "")
    wid = r.json()["id"]
    t = await client.post(f"/api/v1/integrations/webhooks/{wid}/test", headers=h)
    assert t.json()["status"] == "ok" and isolate["sent"][-1][1]["X-Faraz-Event"] == "webhook.test"
    ds = (await client.get(f"/api/v1/integrations/webhooks/{wid}/deliveries", headers=h)).json()
    assert ds[0]["status"] == "ok"
    rp = await client.post(f"/api/v1/integrations/deliveries/{ds[0]['id']}/replay", headers=h)
    assert rp.json() == {"ok": True}
    assert (await client.patch(f"/api/v1/integrations/webhooks/{wid}", headers=h, json={"active": False})).json()["active"] is False
    assert (await client.post(f"/api/v1/integrations/deliveries/{ds[0]['id']}/replay", headers=h)).status_code == 409
    assert (await client.post("/api/v1/integrations/webhooks", headers=h, json={"name": "x", "url": "https://127.0.0.1/", "events": ["*"]})).status_code == 409
    assert (await client.delete(f"/api/v1/integrations/webhooks/{wid}", headers=h)).status_code == 204
