import uuid

from tests.conftest import PASSWORD
from tests.test_auth import _login, client  # noqa: F401


async def test_delete_keeps_history_and_can_be_undone(make_user, client):  # noqa: F811
    await make_user("owner@x.com", role="owner")
    left = await make_user("left@x.com")
    h = await _login(client, "owner@x.com")
    url = f"/api/v1/users/{left.id}"
    uid = str(left.id)

    assert (await client.delete(url, headers=h)).status_code == 409          # still active
    owner = next(x for x in (await client.get("/api/v1/users", headers=h)).json() if x["role"]["key"] == "owner")
    assert (await client.delete(f"/api/v1/users/{owner['id']}", headers=h)).status_code == 403
    assert (await client.delete(f"/api/v1/users/{uuid.uuid4()}", headers=h)).status_code == 404
    assert (await client.post(url + "/deactivate", headers=h, json={"target_user_id": None})).status_code == 200
    person = await client.post("/api/v1/people", headers=h, json={"last_name": "مشتری", "owner_id": uid})
    assert person.status_code == 201, person.text

    assert (await client.delete(url, headers=h)).status_code == 200
    gone = next(x for x in (await client.get("/api/v1/users", headers=h)).json() if x["id"] == uid)
    assert gone["deleted_at"] and gone["full_name"] == left.full_name       # still there to name old work
    kept = await client.get(f"/api/v1/people/{person.json()['id']}", headers=h)
    assert kept.json()["owner_id"] == uid
    assert (await client.patch(url, headers=h, json={"full_name": "x"})).status_code == 409
    assert (await client.post(url + "/activate", headers=h)).status_code == 409
    assert (await client.post("/api/v1/auth/login", json={"email": "left@x.com", "password": PASSWORD})).status_code != 200
    role = gone["role"]["id"]
    again = await client.post("/api/v1/users", headers=h, json={"full_name": "x y", "email": "left@x.com",
                                                                "password": "Passw0rd!123", "role_id": role})
    assert again.status_code == 409 and "حذف‌شده" in again.text

    assert (await client.post(url + "/restore", headers=h)).status_code == 200
    assert (await client.post(url + "/activate", headers=h)).status_code == 200
