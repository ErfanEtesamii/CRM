"""SPEC 3.6 + 3.5: duplicate detection by each signal, API upsert, merge (every child type,
club points), periodic follow-up, Finglish names, shared phones, SMS opt-out, filters, search."""
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.events import dispatch_once
from app.main import app
from app.modules.identity.models import AuditLog
from app.modules.people import service as ps
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroup, ContactGroupMember,
                                       ContactPhone, FollowupRule, MergeCandidate, Person, PersonCompany)
from app.shared import filter_engine as fe
from app.shared.models import OutboxEvent
from tests.conftest import PASSWORD, load_user
from tests.demo_models import DemoClubAccount, DemoPersonChild

P, A = ps.PhoneIn, ps.AddressIn


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def mk(s, first, last, mobile=None, email=None, city=None, **kw):
    p, created, hits = await ps.create_person(
        s, first_name=first, last_name=last, phones=[P(mobile)] if mobile else [],
        emails=[email] if email else [], addresses=[A(city=city)] if city else [], **kw)
    return p, created, hits


# ---------------- duplicate detection ----------------

async def test_duplicate_by_phone_blocks_ui_and_force_flags_shared(sm):
    async with sm() as s:
        a, _, _ = await mk(s, "مریم", "احمدی", "۰۹۱۲ ۱۲۳ ۴۵۶۷")
        with pytest.raises(ps.DuplicateFound) as e:
            await mk(s, "محسن", "احمدی", "+989121234567")
        assert e.value.hits[0].id == a.id and e.value.hits[0].score == 100
        b, created, _ = await mk(s, "محسن", "احمدی", "+989121234567", force=True)
        await s.commit()
        assert created
        shared = (await s.execute(select(ContactPhone.is_shared).where(
            ContactPhone.number_norm == "09121234567"))).scalars().all()
        assert shared == [True, True]
        # sync never auto-attaches a shared number: it creates a new person + candidates
        c, created, hits = await mk(s, "رضا", "احمدی", "09121234567", source="api")
        assert created and all(h.score < 100 for h in hits)


async def test_duplicate_by_email_scores_90_and_creates_candidate(sm):
    async with sm() as s:
        a, _, _ = await mk(s, "زهرا", "موسوی", email="Z.Mousavi@Example.com")
        b, created, hits = await mk(s, "زینب", "کریمی", email="z.mousavi@example.com")
        await s.commit()
        assert created and hits[0].id == a.id and hits[0].score == 90
        cand = (await s.execute(select(MergeCandidate))).scalars().all()
        assert len(cand) == 1 and cand[0].score == 90


async def test_duplicate_by_similar_name_needs_same_city_or_company(sm):
    async with sm() as s:
        a, _, _ = await mk(s, "محمدرضا", "کریمی", "09120000001", city="اصفهان")
        _, _, hits_other_city = await mk(s, "محمد رضا", "کريمي", "09120000002", city="تهران")
        assert hits_other_city == []
        _, _, hits = await mk(s, "محمد رضا", "کریمی", "09120000003", city="اصفهان")
        assert [h.id for h in hits] == [a.id] and hits[0].score == 60
        co, _, _ = await ps.create_company(s, name="فولاد مبارکه")
        b, _, _ = await mk(s, "حسین", "نجفی", "09120000004", companies=[ps.CompanyLinkIn(co.id)])
        _, _, hits2 = await mk(s, "حسين", "نجفي", "09120000005", companies=[ps.CompanyLinkIn(co.id)])
        assert hits2 and hits2[0].id == b.id


async def test_company_duplicate_by_national_id(sm):
    async with sm() as s:
        await ps.create_company(s, name="بانک ملت", national_id="10100834460")
        with pytest.raises(ps.DuplicateFound):
            await ps.create_company(s, name="بانک ملت شعبه مرکزی", national_id="10100834460")


async def test_api_upsert_returns_existing_person(sm, make_user, client):
    await make_user("u@x.com")
    h = await login(client, "u@x.com")
    body = {"first_name": "علی", "last_name": "رضایی", "phones": [{"number": "09131112233"}]}
    r1 = await client.post("/api/v1/people/upsert", json=body, headers=h)
    r2 = await client.post("/api/v1/people/upsert", json={**body, "first_name": "Ali"}, headers=h)
    assert r1.json()["created"] is True and r2.json()["created"] is False
    assert r1.json()["id"] == r2.json()["id"]
    # the UI path blocks instead, with the duplicate listed
    r3 = await client.post("/api/v1/people", json=body, headers=h)
    assert r3.status_code == 409 and r3.json()["detail"]["duplicates"][0]["id"] == r1.json()["id"]
    assert r3.json()["detail"]["can_force"] is False
    r4 = await client.post("/api/v1/people", json={**body, "force": True}, headers=h)
    assert r4.status_code == 403
    async with sm() as s:
        log = (await s.execute(select(AuditLog).where(AuditLog.entity_type == "people",
                                                      AuditLog.action == "create"))).scalar_one()
        assert log.actor_type == "api"


# ---------------- merge ----------------

async def test_merge_moves_every_child_and_sums_club_points(sm, make_user, client):
    owner = await make_user("o@x.com", role="owner")
    async with sm() as s:
        g1 = ContactGroup(entity="person", name="باشگاه مشتریان")
        g2 = ContactGroup(entity="person", name="سفارشات اینترنتی")
        s.add_all([g1, g2])
        await s.flush()
        co, _, _ = await ps.create_company(s, name="گالری نقش جهان")
        a, _, _ = await mk(s, "مریم", "احمدی", "09121234567", "m@x.com", "تهران", group_ids=[g1.id])
        b, _, _ = await mk(s, "مريم", "احمدي", "09901234567", "m@x.com", "تهران", group_ids=[g1.id, g2.id],
                           companies=[ps.CompanyLinkIn(co.id, "خریدار")], vip=True, job_title="طراح")
        ref, _, _ = await mk(s, "رضا", "امینی", "09124445566", referrer_person_id=b.id)
        await ps.set_followup(s, "person", b.id, "monthly")
        s.add_all([DemoPersonChild(person_id=b.id, title="معامله ۱"), DemoPersonChild(person_id=b.id, title="معامله ۲"),
                   DemoClubAccount(person_id=a.id, points=300), DemoClubAccount(person_id=b.id, points=450)])
        await s.commit()
        ids = (a.id, b.id, ref.id, co.id)
    h = await login(client, "o@x.com")
    r = await client.get(f"/api/v1/merge/preview?entity=person&a={ids[0]}&b={ids[1]}", headers=h)
    assert r.status_code == 200
    assert r.json()["moves_from_b"]["demo_children"]["count"] == 2
    r = await client.post("/api/v1/merge", headers=h, json={
        "entity": "person", "survivor_id": str(ids[0]), "loser_id": str(ids[1]), "choices": {"job_title": "loser"}})
    assert r.status_code == 200, r.text
    moved = r.json()["moved"]
    assert moved["phones"] == 1 and moved["emails"] == 0 and moved["groups"] == 1 and moved["links"] == 1
    assert moved["demo_children"] == 2
    async with sm() as s:
        a = await s.get(Person, ids[0])
        b = await s.get(Person, ids[1])
        assert b.deleted_at is not None and b.merged_into_id == a.id
        assert a.job_title == "طراح" and a.vip is True
        nums = (await s.execute(select(ContactPhone.number_norm).where(ContactPhone.owner_id == a.id))).scalars().all()
        assert sorted(nums) == ["09121234567", "09901234567"]
        assert (await s.execute(select(func.count()).select_from(ContactEmail).where(
            ContactEmail.owner_id == a.id))).scalar_one() == 1
        assert (await s.execute(select(func.count()).select_from(Address).where(
            Address.owner_id == a.id))).scalar_one() == 1                      # same address deduped
        assert (await s.execute(select(func.count()).select_from(ContactGroupMember).where(
            ContactGroupMember.member_id == a.id))).scalar_one() == 2
        assert (await s.execute(select(PersonCompany.person_id).where(
            PersonCompany.company_id == ids[3]))).scalar_one() == a.id
        assert (await s.get(Person, ids[2])).referrer_person_id == a.id
        assert (await s.execute(select(FollowupRule.entity_id))).scalar_one() == a.id
        assert set((await s.execute(select(DemoPersonChild.person_id))).scalars()) == {a.id}
        club = (await s.execute(select(DemoClubAccount))).scalars().all()
        assert len(club) == 1 and club[0].person_id == a.id and club[0].points == 750
        logs = (await s.execute(select(AuditLog).where(AuditLog.action == "merge"))).scalars().all()
        assert {l.entity_id for l in logs} == {a.id, b.id}
    r = await client.get(f"/api/v1/people/{ids[1]}", headers=h)
    assert r.json() == {"merged_into_id": str(ids[0])}


async def test_system_placeholder_cannot_be_deleted_or_merged_away(sm):
    async with sm() as s:
        fbd = await ps.get_system_person(s)
        again = await ps.get_system_person(s)
        assert fbd.id == again.id and fbd.display_name == "سفارشات انبار دیجی‌کالا"
        other, _, _ = await mk(s, "علی", "رضایی", "09131112233")
        with pytest.raises(ps.Conflict):
            await ps.soft_delete(s, fbd)
        with pytest.raises(ps.Conflict):
            await ps.merge(s, "person", other.id, fbd.id)


async def test_nightly_scan_finds_candidates(sm):
    async with sm() as s:
        await mk(s, "نرگس", "طاهری", "09127778899", city="اصفهان")
        s.info["skip_audit"] = True
        await s.commit()
    async with sm() as s:
        # inserted directly (e.g. by an old import) without the create-time check
        p = Person(auto_code=1, first_name="نرگس", last_name="طاهري", display_name="نرگس طاهري")
        s.add(p)
        await s.flush()
        s.add(Address(owner_type="person", owner_id=p.id, city="اصفهان"))
        await ps.refresh_search(s, p)
        await s.commit()
    async with sm() as s:
        assert await ps.scan_duplicates(s) == 1
        assert await ps.scan_duplicates(s) == 0          # idempotent
        await s.commit()


# ---------------- follow-up, names, opt-out ----------------

async def test_periodic_followup_schedule_reschedule_cancel(sm):
    async with sm() as s:
        p, _, _ = await mk(s, "زهرا", "موسوی", "09139876543")
        from datetime import date
        r = await ps.set_followup(s, "person", p.id, "monthly", today=date(2026, 12, 11))   # 20 آذر 1405
        assert r.next_due_at.date().isoformat() == "2027-01-10"                            # 20 دی 1405
        done = datetime(2027, 1, 5, 9, 0, tzinfo=timezone.utc)
        r = await ps.contact_activity_done(s, "person", p.id, done, "call")
        assert r.next_due_at.date().isoformat() == "2027-02-04"                            # +1 Jalali month
        assert await ps.contact_activity_done(s, "person", p.id, done, "send_catalog") is None
        await ps.set_followup(s, "person", p.id, None)
        await s.commit()
        assert r.active is False and r.next_due_at is None
        types = (await s.execute(select(OutboxEvent.type).order_by(OutboxEvent.seq))).scalars().all()
        assert types.count("followup.scheduled") == 2 and types[-1] == "followup.cancelled"


async def test_finglish_name_converted_raw_kept_and_correction_locks(sm):
    async with sm() as s:
        p, _, _ = await mk(s, "Mohammad", "Rezaei", "09351234567", source="sync")
        assert p.display_name == "محمد رضایی" and p.name_raw == "Mohammad Rezaei"
        await ps.update_person(s, p, {"display_name": "محمدحسین رضائی"})
        await ps.update_person(s, p, {"first_name": "Mohammad Hossein"})
        assert p.display_name == "محمدحسین رضائی" and p.display_name_locked


async def test_sms_opt_out_is_per_number(sm):
    async with sm() as s:
        await mk(s, "علی", "رضایی", "09131112233")
        assert await ps.sms_allowed(s, "+98 913 111 2233")
        assert await ps.set_sms_opt_out(s, "09131112233") == 1
        assert not await ps.sms_allowed(s, "۰۹۱۳۱۱۱۲۲۳۳")


async def test_child_changes_written_to_person_history(sm, make_user, client):
    await make_user("o@x.com", role="owner")
    h = await login(client, "o@x.com")
    r = await client.post("/api/v1/people", headers=h, json={"first_name": "سارا", "last_name": "کاظمی",
                                                             "phones": [{"number": "09125556677"}]})
    pid = r.json()["id"]
    r = await client.patch(f"/api/v1/people/{pid}", headers=h, json={"phones": [
        {"number": "09125556677"}, {"number": "03132220001", "kind": "phone"}], "job_title": "معاون"})
    assert r.status_code == 200
    hist = (await client.get(f"/api/v1/people/{pid}/history", headers=h)).json()["changes"]
    text = " | ".join(x["sentence"] for x in hist)
    assert "شماره‌ها" in text and "03132220001" in text and "سمت" in text
    prof = (await client.get(f"/api/v1/people/{pid}", headers=h)).json()
    assert prof["phones"][0]["is_primary"] and len(prof["phones"]) == 2
    assert prof["followup"]["label"] == "غیرفعال"


# ---------------- list, filters, visibility, search ----------------

async def test_filters_and_visibility_on_list(sm, make_user, client):
    from app.modules.identity.models import VisibilityGroup
    async with sm() as s:
        vg = VisibilityGroup(name="فقط خودم", rules={"person": "owner_only", "company": "owner_only",
                                                       "deal": "owner_only", "case": "owner_only"})
        s.add(vg)
        await s.commit()
    u1 = await make_user("u1@x.com", group=vg)
    u2 = await make_user("u2@x.com", group=vg)
    async with sm() as s:
        g = ContactGroup(entity="person", name="دانشگاه")
        s.add(g)
        await s.flush()
        await mk(s, "سارا", "کاظمی", "09125556677", city="اصفهان", owner_id=u1.id, group_ids=[g.id])
        await mk(s, "رضا", "امینی", "09124445566", city="تهران", owner_id=u1.id)
        await mk(s, "امیر", "حسینی", "09102223344", city="اصفهان", owner_id=u2.id)
        await s.commit()
        gid = str(g.id)
    h = await login(client, "u1@x.com")
    r = await client.post("/api/v1/people/query", headers=h, json={})
    assert r.json()["total"] == 2
    flt = {"op": "and", "items": [{"field": "person.city", "cmp": "contains", "value": "اصفهان"}]}
    r = await client.post("/api/v1/people/query", headers=h, json={"filter": flt})
    assert [x["title"] for x in r.json()["items"]] == ["سارا کاظمی"]
    flt = {"op": "and", "items": [{"field": "person.groups", "cmp": "in", "value": [gid]}]}
    assert (await client.post("/api/v1/people/query", headers=h, json={"filter": flt})).json()["total"] == 1
    flt = {"op": "and", "items": [{"field": "person.mobile", "cmp": "starts_with", "value": "0912444"}]}
    assert (await client.post("/api/v1/people/query", headers=h, json={"filter": flt})).json()["total"] == 1
    r = await client.post("/api/v1/people/query", headers=h, json={"q": "۰۹۱۰۲۲۲۳۳۴۴"})
    assert r.json()["total"] == 0                                  # u2's person is invisible
    r = await client.get("/api/v1/search?q=09125556677", headers=h)
    assert r.json()["person"][0]["title"] == "سارا کاظمی"


async def test_deactivation_wizard_counts_people(sm, make_user):
    from app.modules.identity import service as isvc
    u = await make_user("u@x.com")
    async with sm() as s:
        await mk(s, "علی", "رضایی", "09131112233", owner_id=u.id)
        await ps.get_system_person(s)
        await s.commit()
        prev = await isvc.deactivation_preview(s, await load_user(s, u.id))
        assert prev["people"]["count"] == 1
