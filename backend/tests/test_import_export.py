"""SPEC 3.4/3.6: header detection and auto-mapping, dry run equals the real run, error file,
undo removes only that job's rows, export respects visibility and permission."""
import io

from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook, load_workbook
import pytest
from sqlalchemy import func, select

from app.main import app
from app.modules.identity.models import AuditLog, VisibilityGroup
from app.modules.people import service as ps
from app.modules.people.models import Company, ContactGroup, ContactGroupMember, Person
from app.shared import io as sio
from app.shared.models import ImportJob
from tests.conftest import PASSWORD

ROWS = [
    ["گزارش مشتریان فروشگاه", None, None, None, None],          # title row above the header
    ["نام و نام خانوادگی", "شماره موبایل", "ایمیل", "شهر", "شرکت"],
    ["مریم احمدی", "09121234567", "m@x.com", "تهران", None],
    ["Ali Karimi", "۰۹۱۳ ۱۱۱ ۲۲۳۳", None, "اصفهان", "فولاد مبارکه"],
    ["زهرا موسوی", "09139876543", None, "اصفهان", "فولاد مبارکه"],
    ["بدون شماره درست", "12345", None, None, None],               # error: bad mobile
    ["مریم احمدی", "09121234567", None, "تهران", None],           # same file duplicate -> update/skip
    ["علی قدیمی", "09350000000", None, "شیراز", None],             # already in the CRM
]


def xlsx(rows) -> bytes:
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _counts(sm):
    async with sm() as s:
        return ((await s.execute(select(func.count()).select_from(Person).where(Person.deleted_at.is_(None)))).scalar_one(),
                (await s.execute(select(func.count()).select_from(Company))).scalar_one())


async def test_import_dry_run_equals_real_run_and_undo(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        old, _, _ = await ps.create_person(s, first_name="علی", last_name="قدیمی", phones=[ps.PhoneIn("09350000000")])
        g = ContactGroup(entity="person", name="نمایشگاه الکامپ")
        s.add(g)
        await s.commit()
        old_id, gid = old.id, str(g.id)
    h = await login(client, "o@x.com")
    r = await client.post("/api/v1/imports/person/upload", headers=h,
                          files={"file": ("customers.xlsx", xlsx(ROWS), "application/octet-stream")})
    assert r.status_code == 200, r.text
    up = r.json()
    assert up["headers"][0] == "نام و نام خانوادگی" and up["total"] == 6
    m = up["suggested_mapping"]
    assert m == {"0": "full_name", "1": "mobile", "2": "email", "3": "city", "4": "company"}
    opts = {"dedupe_key": "mobile", "on_match": "update_empty", "group_id": gid}
    before = await _counts(sm)
    dry = (await client.post(f"/api/v1/imports/{up['id']}/dry-run", headers=h,
                             json={"mapping": m, "options": opts})).json()
    assert await _counts(sm) == before                              # nothing written
    assert dry["counts"] == {"new": 3, "updated": 1, "skipped": 1, "errors": 1}
    assert dry["sample"][3]["outcome"] == "error" and "موبایل" in dry["sample"][3]["error"]
    run = (await client.post(f"/api/v1/imports/{up['id']}/run", headers=h,
                             json={"mapping": m, "options": opts})).json()
    assert run["status"] == "done" and run["counts"] == dry["counts"] and run["has_errors"]
    err = await client.get(f"/api/v1/imports/{up['id']}/errors", headers=h)
    ws = load_workbook(io.BytesIO(err.content)).active
    assert ws.cell(1, 6).value == "دلیل خطا" and ws.max_row == 2
    async with sm() as s:
        ali = (await s.execute(select(Person).where(Person.name_raw == "Ali Karimi"))).scalar_one()
        assert ali.display_name == "علی کریمی"
        assert (await s.execute(select(func.count()).select_from(ContactGroupMember).where(
            ContactGroupMember.group_id == g.id))).scalar_one() == 4     # 3 new + the updated one
        # a second, unrelated import must survive the undo of the first
        p2, _, _ = await ps.create_person(s, first_name="نفر", last_name="دیگر", phones=[ps.PhoneIn("09111111111")])
        other_job = ImportJob(entity="person", filename="x.csv", file_key="x", created_by=owner.id, status="done")
        s.add(other_job)
        await s.flush()
        p2.import_job_id = other_job.id
        await s.commit()
    r = await client.post(f"/api/v1/imports/{up['id']}/undo", headers=h)
    assert r.json()["removed"] == 4                                   # 3 people + 1 company it created
    async with sm() as s:
        names = set((await s.execute(select(Person.display_name).where(Person.deleted_at.is_(None)))).scalars())
        assert names == {"علی قدیمی", "نفر دیگر"}
        assert await s.get(Person, old_id) is not None
        assert (await s.execute(select(func.count()).select_from(Company))).scalar_one() == 0
        assert (await s.execute(select(AuditLog).where(AuditLog.action == "import"))).scalars().first()
    r = await client.post(f"/api/v1/imports/{up['id']}/run", headers=h, json={"mapping": m, "options": opts})
    assert r.status_code == 409                                       # a file is imported once


async def test_remembers_last_mapping_and_csv(sm, make_user):
    u = await make_user("o@x.com", role="owner")
    async with sm() as s:
        job, info = await sio.upload(s, "person", "a.csv", "Col A,Col B\nمریم,09121234567\n".encode(), u.id)
        assert info["suggested_mapping"] == {}
        job.mapping = {"0": "first_name", "1": "mobile"}
        await s.commit()
        job2, info2 = await sio.upload(s, "person", "b.csv", "Col A;Col B\nعلي;09131112233\n".encode("cp1256"), u.id)
        assert info2["suggested_mapping"] == {"0": "first_name", "1": "mobile"}


async def test_import_requires_permission(sm, make_user, client):
    await make_user("u@x.com")
    h = await login(client, "u@x.com")
    r = await client.post("/api/v1/imports/person/upload", headers=h,
                          files={"file": ("a.xlsx", xlsx(ROWS), "application/octet-stream")})
    assert r.status_code == 403


async def test_export_respects_visibility_and_permission(sm, make_user, client):
    async with sm() as s:
        vg = VisibilityGroup(name="فقط خودم", rules={"person": "owner_only", "company": "owner_only",
                                                       "deal": "owner_only", "case": "owner_only"})
        s.add(vg)
        await s.commit()
    exporter = await make_user("e@x.com", group=vg, perms=["people.manage", "people.export"])
    other = await make_user("x@x.com", group=vg)
    async with sm() as s:
        for first, mob, owner in (("سارا", "09125556677", exporter), ("رضا", "09124445566", exporter),
                                  ("امیر", "09102223344", other)):
            await ps.create_person(s, first_name=first, last_name="نمونه", phones=[ps.PhoneIn(mob)],
                                   owner_id=owner.id)
        await s.commit()
    h = await login(client, "e@x.com")
    r = await client.post("/api/v1/exports", headers=h, json={"entity": "person",
                                                              "columns": ["display_name", "mobile", "owner"]})
    assert r.status_code == 200 and r.json()["status"] == "done" and r.json()["count"] == 2
    f = await client.get(f"/api/v1/exports/{r.json()['id']}/download", headers=h)
    ws = load_workbook(io.BytesIO(f.content)).active
    assert [c.value for c in ws[1]] == ["نام کامل", "موبایل", "مسئول"]
    assert sorted(ws.cell(i, 1).value for i in (2, 3)) == ["رضا نمونه", "سارا نمونه"] and ws.max_row == 3
    flt = {"op": "and", "items": [{"field": "person.first_name", "cmp": "eq", "value": "سارا"}]}
    r = await client.post("/api/v1/exports", headers=h, json={"entity": "person", "filter": flt, "columns": []})
    assert r.json()["count"] == 1
    lst = (await client.get("/api/v1/exports", headers=h)).json()
    assert len(lst) == 2 and lst[0]["downloadable"] and lst[0]["expires_at"]
    h2 = await login(client, "x@x.com")
    assert (await client.post("/api/v1/exports", headers=h2, json={"entity": "person"})).status_code == 403
    assert (await client.get(f"/api/v1/exports/{lst[0]['id']}/download", headers=h2)).status_code == 404
    async with sm() as s:
        logs = (await s.execute(select(AuditLog).where(AuditLog.action == "export"))).scalars().all()
        assert len(logs) == 3                    # two exports + one download
        from app.shared.models import OutboxEvent
        assert (await s.execute(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.type == "export.created"))).scalar_one() == 2
