"""SPEC 1.3/1.5: login guard, lockout + security notification, IP allow-list, refresh
rotation, last-owner protection, permission revocation mid-session, audit immutability."""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.core.events import dispatch_once
from app.main import app
from app.modules.identity import service as svc
from app.modules.identity.models import AuditLog, Role, SecuritySettings, User
from app.shared.models import Notification
from tests.conftest import PASSWORD, load_user


async def test_three_wrong_passwords_lock_and_notify(sm, make_user):
    await make_user("owner@x.com", role="owner")
    await make_user("u@x.com")
    for _ in range(3):
        async with sm() as s:
            with pytest.raises(svc.AuthError):
                await svc.login(s, "u@x.com", "wrong", "1.2.3.4")
    async with sm() as s:
        with pytest.raises(svc.AuthError) as e:
            await svc.login(s, "u@x.com", PASSWORD, "1.2.3.4")   # right password, still locked
        assert e.value.code == "locked"
    await dispatch_once(sm)
    async with sm() as s:
        notes = (await s.execute(select(Notification).where(Notification.category == "security"))).scalars().all()
        fails = (await s.execute(select(AuditLog).where(AuditLog.action == "login_failed"))).scalars().all()
    assert len(notes) == 1 and "قفل" in notes[0].title
    assert len(fails) == 4


async def test_ip_allowlist(sm, make_user):
    await make_user("u@x.com")
    async with sm() as s:
        sec = await svc.get_security(s)
        sec.ip_allowlist = ["10.0.0.0/8"]
        await s.commit()
    async with sm() as s:
        with pytest.raises(svc.Forbidden):
            await svc.login(s, "u@x.com", PASSWORD, "5.6.7.8")
    async with sm() as s:
        t = await svc.login(s, "u@x.com", PASSWORD, "10.1.2.3")
    assert t.access_token


async def test_refresh_rotation_and_reuse_revokes_family(sm, make_user):
    await make_user("u@x.com")
    async with sm() as s:
        t1 = await svc.login(s, "u@x.com", PASSWORD, "1.1.1.1")
    async with sm() as s:
        t2 = await svc.refresh(s, t1.refresh_token)
    assert t2.refresh_token != t1.refresh_token
    async with sm() as s:
        with pytest.raises(svc.AuthError) as e:
            await svc.refresh(s, t1.refresh_token)            # reuse of a rotated token
        assert e.value.code == "token_reuse"
    async with sm() as s:
        with pytest.raises(svc.AuthError):
            await svc.refresh(s, t2.refresh_token)            # whole family is revoked
        assert not await svc.is_session_active(s, t2.session_id)


async def test_last_owner_cannot_be_demoted_or_deactivated(sm, make_user):
    o = await make_user("owner@x.com", role="owner")
    async with sm() as s:
        owner = await load_user(s, o.id)
        user_role = (await s.execute(select(Role).where(Role.key == "user"))).scalar_one()
        with pytest.raises(svc.Conflict):
            await svc.set_role(s, owner, user_role)
        with pytest.raises(svc.Conflict):
            await svc.deactivate(s, owner, None)
    o2 = await make_user("owner2@x.com", role="owner")
    async with sm() as s:
        owner = await load_user(s, o.id)
        user_role = (await s.execute(select(Role).where(Role.key == "user"))).scalar_one()
        await svc.set_role(s, owner, user_role)               # allowed now: another owner exists
        await s.commit()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_permission_revoked_mid_session(sm, make_user, client):
    u = await make_user("a@x.com", perms=["audit.view"])
    h = await _login(client, "a@x.com")
    assert (await client.get("/api/v1/audit", headers=h)).status_code == 200
    async with sm() as s:
        user = await load_user(s, u.id)
        role = await s.get(Role, user.role_id)
        role.permissions = []
        await s.commit()
    r = await client.get("/api/v1/audit", headers=h)
    assert r.status_code == 403


async def test_deactivated_user_denied_next_request(sm, make_user, client):
    await make_user("owner@x.com", role="owner")
    u = await make_user("a@x.com")
    h = await _login(client, "a@x.com")
    assert (await client.get("/api/v1/auth/me", headers=h)).status_code == 200
    async with sm() as s:
        await svc.deactivate(s, await load_user(s, u.id), None)
        await s.commit()
    assert (await client.get("/api/v1/auth/me", headers=h)).status_code == 401


async def test_audit_rows_are_immutable(sm, make_user, client):
    await make_user("owner@x.com", role="owner")
    h = await _login(client, "owner@x.com")
    rows = (await client.get("/api/v1/audit", headers=h)).json()
    assert any(r["action"] == "login" for r in rows)
    rid = rows[0]["id"]
    assert (await client.delete(f"/api/v1/audit/{rid}", headers=h)).status_code in (404, 405)
    async with sm() as s:
        with pytest.raises(Exception):
            await s.execute(text("DELETE FROM audit_logs"))
        await s.rollback()
        with pytest.raises(Exception):
            await s.execute(text("UPDATE audit_logs SET action='x'"))


async def test_me_and_roles_api(make_user, client):
    await make_user("owner@x.com", role="owner")
    h = await _login(client, "owner@x.com")
    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert "settings.manage" in me["permissions"]
    roles = (await client.get("/api/v1/roles", headers=h)).json()
    assert {r["key"] for r in roles} >= {"owner", "manager", "user"}
    r = await client.put(f"/api/v1/roles/{[x for x in roles if x['key']=='owner'][0]['id']}", headers=h,
                         json={"name": "xx", "permissions": []})
    assert r.status_code == 409
    perms = (await client.get("/api/v1/permissions", headers=h)).json()
    assert all(p["label"] and p["description"] for p in perms)


async def test_security_settings_refuses_self_lockout(make_user, client):
    await make_user("owner@x.com", role="owner")
    h = await _login(client, "owner@x.com")
    r = await client.put("/api/v1/security", headers=h,
                         json={"ip_allowlist": ["10.0.0.0/8"], "notify_on": [], "max_failed_logins": 3})
    assert r.status_code == 409
    r = await client.put("/api/v1/security", headers=h,
                         json={"ip_allowlist": ["not-an-ip"], "notify_on": [], "max_failed_logins": 3})
    assert r.status_code == 422
