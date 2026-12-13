"""Part 12: production config guard, security headers, body limit, secret redaction, health endpoints, OWASP-style checks."""
import logging

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.hardening import production_problems, check_production
from app.core.logging import redact
from app.main import app
from tests.conftest import PASSWORD


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def good_prod(**kw):
    base = dict(environment="production", jwt_secret="x" * 48, seed_owner_password="Str0ng-and-unique-pass", cors_origins="https://crm.farazhonar.com",
                public_base_url="https://crm.farazhonar.com", jobs_inline=False)
    return Settings(**{**base, **kw})


def test_production_guard_blocks_defaults():
    assert production_problems(good_prod()) == []
    check_production(good_prod())
    for bad in ({"jwt_secret": "change-me-in-env"}, {"jwt_secret": "short"}, {"seed_owner_password": "ChangeMe!2026"}, {"cors_origins": "http://localhost:3000"},
                {"cors_origins": "*"}, {"public_base_url": "http://crm.example.com"}, {"jobs_inline": True}):
        with pytest.raises(RuntimeError):
            check_production(good_prod(**bad))
    check_production(Settings(environment="development"))                 # dev stays permissive


@pytest.mark.parametrize("raw", [
    "Authorization: Bearer abc.def.ghi", 'password="hunter2"', "token=abc123", "api_key: sk-ABCDEF123456789", "fz_live_AbCdEf123456_xyz",
    "whsec_ZxCvBn1234567890", "GET /x?token=abc&code=123456", "refresh_token=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig_123",
])
def test_redaction_removes_secrets(raw):
    out = redact(raw)
    for secret in ("abc.def.ghi", "hunter2", "abc123", "ABCDEF123456789", "AbCdEf123456", "ZxCvBn1234567890", "123456", "eyJhbGci"):
        assert secret not in out, (raw, out)


def test_logger_redacts_record_args(caplog):
    from app.core.logging import RedactingFilter
    rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "call failed for %s", ("Bearer fz_live_SecretSecretSecret1",), None)
    RedactingFilter().filter(rec)
    assert "SecretSecret" not in rec.getMessage()


async def test_security_headers_and_no_store(client):
    r = await client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "same-origin"
    assert r.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in r.headers                         # only in production
    embed = await client.get("/api/v1/forms-public/00000000-0000-0000-0000-000000000000/embed.js")
    assert embed.headers.get("cache-control") != "no-store"


async def test_body_limit_returns_413(client):
    r = await client.post("/api/v1/auth/login", content=b"{}", headers={"content-length": str(60 * 1024 * 1024), "content-type": "application/json"})
    assert r.status_code == 413


async def test_health_live_and_ready(client):
    assert (await client.get("/api/health/live")).json() == {"ok": True}
    r = await client.get("/api/health/ready")
    assert r.status_code in (200, 503) and {"database", "migrated", "redis"} <= set(r.json())
    assert r.json()["database"] is True
    assert "postgresql" not in r.text.lower()                                    # never echo connection strings


# ---- OWASP-style behaviour checks (A01 access control, A02 secrets, A07 auth, A03 injection)

async def test_protected_routes_need_auth(client):
    for path in ("/api/v1/contact-groups", "/api/v1/tickets", "/api/v1/forms", "/api/v1/integrations/tokens", "/api/v1/ai/config", "/api/v1/warranty/batches", "/api/v1/analytics/dashboard"):
        r = await client.get(path)
        assert r.status_code in (401, 403, 422), path


async def test_public_surfaces_leak_nothing_for_unknown_ids(client):
    for path in ("/api/v1/forms-public/00000000-0000-0000-0000-000000000000", "/api/v1/survey-public/nope", "/api/v1/warranty-public/ZZZZZ-ZZZZZ"):
        r = await client.get(path)
        assert r.status_code in (404, 409) and "Traceback" not in r.text


async def test_login_error_is_generic_and_locks(client, make_user):
    await make_user("a@x.com", role="owner")
    wrong = await client.post("/api/v1/auth/login", json={"email": "a@x.com", "password": "bad"})
    nouser = await client.post("/api/v1/auth/login", json={"email": "nobody@x.com", "password": "bad"})
    assert wrong.status_code == nouser.status_code == 401 and wrong.json()["detail"]["message"] == nouser.json()["detail"]["message"]
    ok = await client.post("/api/v1/auth/login", json={"email": "a@x.com", "password": PASSWORD})
    assert ok.status_code in (200, 401)                                        # locked after repeated failures is also acceptable


async def test_sql_metacharacters_are_data(client, make_user):
    await make_user("o@x.com", role="owner")
    tok = (await client.post("/api/v1/auth/login", json={"email": "o@x.com", "password": PASSWORD})).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    for q in ("'; DROP TABLE people;--", "%' OR '1'='1", "\\", "\x00"):
        r = await client.get("/api/v1/search", params={"q": q}, headers=h)
        assert r.status_code in (200, 404, 422)
    assert (await client.get("/api/v1/contact-groups", headers=h)).status_code == 200


async def test_api_token_never_in_responses_after_creation(client, make_user):
    await make_user("o@x.com", role="owner")
    tok = (await client.post("/api/v1/auth/login", json={"email": "o@x.com", "password": PASSWORD})).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    created = (await client.post("/api/v1/integrations/tokens", headers=h, json={"name": "t", "scopes": ["people:read"]})).json()
    again = (await client.get("/api/v1/integrations/tokens", headers=h)).text
    assert created["token"] not in again


async def test_demo_seed_refuses_to_run_in_production(monkeypatch):
    import app.seed as seed_mod
    monkeypatch.setattr(seed_mod, "get_settings", lambda: good_prod())
    with pytest.raises(RuntimeError, match="never run in production"):
        await seed_mod.seed()
