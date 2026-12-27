"""One owner: nobody else can change the account, see its details, or create a second one."""
from sqlalchemy import select

from app.modules.identity.models import Role
from tests.conftest import PASSWORD
from tests.test_auth import _login, client  # noqa: F401


async def _role(sm, key):
    async with sm() as s:
        return str((await s.execute(select(Role.id).where(Role.key == key))).scalar_one())


async def test_owner_account_is_closed_to_others(sm, make_user, client):  # noqa: F811
    owner = await make_user("owner@x.com", role="owner")
    admin = await make_user("admin@x.com", perms=["users.manage", "settings.manage", "audit.view"])
    mine = await _login(client, "owner@x.com")
    h = await _login(client, "admin@x.com")
    base = f"/api/v1/users/{owner.id}"

    for method, url, kw in (("patch", base, {"json": {"full_name": "x y"}}),
                            ("post", f"{base}/password", {"json": {"password": "Another123!"}}),
                            ("post", f"{base}/avatar", {"files": {"file": ("a.png", b"\x89PNG\r\n\x1a\n0", "image/png")}}),
                            ("delete", f"{base}/avatar", {}),
                            ("get", f"{base}/deactivation-preview", {}),
                            ("post", f"{base}/deactivate", {"json": {}}),
                            ("post", f"{base}/activate", {})):
        r = await getattr(client, method)(url, headers=h, **kw)
        assert r.status_code == 403, (method, url, r.status_code)

    seen = next(u for u in (await client.get("/api/v1/users", headers=h)).json() if u["id"] == str(owner.id))
    assert seen["email"] == "" and seen["last_login_at"] is None and seen["code"] is None and seen["role"]["key"] == "owner"

    owner_role = await _role(sm, "owner")
    for who in (h, mine):           # not even the owner makes a second one
        r = await client.patch(f"/api/v1/users/{admin.id}", headers=who, json={"role_id": owner_role})
        assert r.status_code == 403
        r = await client.post("/api/v1/users", headers=who, json={"email": "two@x.com", "full_name": "دوم", "password": PASSWORD,
                                                                  "role_id": owner_role})
        assert r.status_code == 403

    sessions = (await client.get("/api/v1/sessions", headers=h)).json()
    assert sessions and all(s["user"] != owner.full_name for s in sessions)
    log = (await client.get("/api/v1/audit?limit=200", headers=h)).json()
    assert log and not any(str(r["entity_id"]) == str(owner.id) for r in log)

    family = next(s["family_id"] for s in (await client.get("/api/v1/sessions", headers=mine)).json() if s["user"] == owner.full_name)
    assert (await client.post(f"/api/v1/sessions/{family}/revoke", headers=h)).status_code == 403
    assert (await client.patch(base, headers=mine, json={"full_name": "مالک جدید"})).status_code == 200
    me = next(u for u in (await client.get("/api/v1/users", headers=mine)).json() if u["id"] == str(owner.id))
    assert me["email"] == "owner@x.com"
