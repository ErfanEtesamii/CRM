"""SPEC 4.8: stage moves (history, probability), won / lost / reopen and permissions, lost
reason, forecast sums, kanban «امروز و تاریخ گذشته», stage deletion, idempotent external_ref,
optimistic locking, case -> deal, deal lines, planned-activity confirmation, merge, API."""
from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.main import app
from app.modules.identity.models import VisibilityGroup
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import (ItemLink, LostReason, Pipeline, PipelineItem, Stage, StageHistory)
from app.shared import jalali
from app.shared.models import OutboxEvent
from tests.conftest import PASSWORD


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def mk_pipeline(s, kind="deal", name="سفارشات", stages=None, **kw):
    stages = stages or [("مشتری جدید", 10), ("ارسال", 60), ("تحویل", 100)]
    p = await pv.save_pipeline(s, kind=kind, name=name, stages_in=[
        pv.StageIn(name=n, default_probability=pr, is_final=(i == len(stages) - 1)) for i, (n, pr) in enumerate(stages)],
        **kw)
    return p, await pv.stages(s, p.id)


async def events(s, type_):
    return (await s.execute(select(OutboxEvent).where(OutboxEvent.type == type_))).scalars().all()


# ---------------- stage moves ----------------

async def test_move_stage_writes_history_and_resets_probability(sm):
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        it, _ = await pv.create_item(s, kind="deal", title="سفارش ۱", pipeline_id=p.id)
        assert it.stage_id == a.id and it.probability == 10 and it.number == 7465
        await pv.move_stage(s, it, b.id)
        assert it.probability == 60 and it.probability_manual is False
        # a manual probability survives the next move once, then the stage default applies again
        await pv.update_item(s, it, {"probability": 35})
        await pv.move_stage(s, it, c.id)
        assert it.probability == 35 and it.probability_manual is False
        await pv.move_stage(s, it, b.id)
        assert it.probability == 60
        await pv.move_stage(s, it, b.id)                    # same stage: no-op, no history
        await s.commit()
        hist = (await s.execute(select(StageHistory).where(StageHistory.item_id == it.id)
                                .order_by(StageHistory.moved_at))).scalars().all()
        assert [(h.from_stage_id, h.to_stage_id) for h in hist] == [
            (None, a.id), (a.id, b.id), (b.id, c.id), (c.id, b.id)]
        assert len(await events(s, "item.stage_changed")) == 3


async def test_move_across_pipelines_and_kind_guard(sm):
    async with sm() as s:
        p1, st1 = await mk_pipeline(s)
        p2, st2 = await mk_pipeline(s, name="تیم فروش", stages=[("سرنخ", 20), ("مذاکره", 50)], use_probability=False)
        pc, stc = await mk_pipeline(s, kind="case", name="سرنخ تازه", stages=[("سرنخ اولیه", 0)])
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p1.id)
        await pv.move_stage(s, it, st2[1].id)
        assert it.pipeline_id == p2.id and it.probability is None      # pipeline without probability
        with pytest.raises(Conflict):
            await pv.move_stage(s, it, stc[0].id)                     # deal into a case pipeline
        h = (await s.execute(select(StageHistory).where(StageHistory.item_id == it.id,
                                                        StageHistory.from_stage_id.is_not(None)))).scalar_one()
        assert h.from_pipeline_id == p1.id and h.to_pipeline_id == p2.id


# ---------------- won / lost / reopen ----------------

async def test_won_lost_reopen_and_permissions(sm, make_user):
    seller = await make_user("seller@x.com", perms=["deals.manage"])       # no mark_won / mark_lost
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        await pv.ensure_lookups(s)
        reason = (await s.execute(select(LostReason).limit(1))).scalar_one()
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, amount=1000)
        with pytest.raises(pv.Forbidden):
            await pv.mark_won(s, it, user=seller)
        await pv.mark_won(s, it)
        assert it.status == "won" and it.won_at is not None
        with pytest.raises(Conflict):
            await pv.move_stage(s, it, b.id)                  # only open items move
        with pytest.raises(Conflict):
            await pv.mark_lost(s, it, reason.id)
        await pv.reopen(s, it)
        assert it.status == "open" and it.won_at is None
        with pytest.raises(Conflict, match="دلیل شکست"):
            await pv.mark_lost(s, it, None)                   # lost requires a reason
        with pytest.raises(pv.Forbidden):
            await pv.mark_lost(s, it, reason.id, user=seller)
        await pv.mark_lost(s, it, reason.id, "گران بود")
        assert it.status == "lost" and it.lost_reason_id == reason.id and it.lost_note == "گران بود"
        with pytest.raises(pv.Forbidden):
            await pv.reopen(s, it, user=seller)               # reopening a lost deal needs mark_lost
        await pv.reopen(s, it)
        assert it.lost_reason_id is None and it.lost_at is None
        await s.commit()
        assert [len(await events(s, t)) for t in ("deal.won", "deal.lost", "deal.reopened")] == [1, 1, 2]
        # cases close instead of won/lost
        pc, stc = await mk_pipeline(s, kind="case", name="تسویه", stages=[("فاکتور صادر شد", 0)])
        cs, _ = await pv.create_item(s, kind="case", title="ک", pipeline_id=pc.id)
        assert cs.probability is None
        with pytest.raises(Conflict):
            await pv.mark_won(s, cs)
        await pv.close_case(s, cs)
        assert cs.status == "closed" and cs.closed_at


async def test_won_with_planned_activities_asks_first(sm):
    calls = []

    async def planned(session, item):
        return [{"id": "a1", "title": "تماس پیگیری", "due_at": "2026-12-20"}]

    async def close(session, item, action):
        calls.append(action)

    pv.OPEN_ACTIVITIES.append(planned)
    pv.CLOSE_ACTIVITIES.append(close)
    try:
        async with sm() as s:
            p, _ = await mk_pipeline(s)
            it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id)
            with pytest.raises(pv.NeedsConfirmation) as e:
                await pv.mark_won(s, it)                      # never silently cancels planned activities
            assert e.value.planned[0]["title"] == "تماس پیگیری" and it.status == "open"
            await pv.mark_won(s, it, planned_action="keep")
            assert it.status == "won" and calls == ["keep"]
    finally:
        pv.OPEN_ACTIVITIES.remove(planned)
        pv.CLOSE_ACTIVITIES.remove(close)


# ---------------- forecast ----------------

async def test_forecast_sums_and_weighted(sm):
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        today = jalali.tehran_today()
        m0_end = jalali.month_bounds(today)[1]
        m1 = m0_end + timedelta(days=3)
        spec = [(a, 1_000_000, today), (b, 3_000_000, m0_end), (b, 2_000_000, m1), (c, 5_000_000, None)]
        for st, amount, d in spec:
            it, _ = await pv.create_item(s, kind="deal", title="د", stage_id=st.id, amount=amount,
                                         expected_close_date=d)
        won, _ = await pv.create_item(s, kind="deal", title="بسته", stage_id=b.id, amount=9_000_000,
                                      expected_close_date=today)
        await pv.mark_won(s, won)                                       # closed deals are not forecast
        await s.flush()
        base = select(PipelineItem).where(PipelineItem.pipeline_id == p.id, PipelineItem.status == "open")
        f = await pv.forecast(s, base, today, 3)
        c0, c1, c2 = f["columns"]
        assert (c0["count"], c0["raw"], c0["weighted"]) == (2, 4_000_000, 100_000 + 1_800_000)
        assert (c1["count"], c1["raw"], c1["weighted"]) == (1, 2_000_000, 1_200_000)
        assert c2["count"] == 0 and f["no_date"]["count"] == 1 and f["no_date"]["raw"] == 5_000_000
        assert c0["label"] == jalali.month_name(today)


# ---------------- stage deletion, pipeline deletion ----------------

async def test_stage_deletion_migrates_items(sm):
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        i1, _ = await pv.create_item(s, kind="deal", title="۱", stage_id=b.id)
        i2, _ = await pv.create_item(s, kind="deal", title="۲", stage_id=b.id)
        await pv.mark_won(s, i2)
        keep = [pv.StageIn(id=a.id, name=a.name), pv.StageIn(id=c.id, name=c.name, is_final=True)]
        with pytest.raises(Conflict, match="مرحله مقصد"):
            await pv.save_pipeline(s, kind="deal", name=p.name, pipeline_id=p.id, stages_in=keep)
        await pv.save_pipeline(s, kind="deal", name=p.name, pipeline_id=p.id, stages_in=keep,
                               removed={str(b.id): str(c.id)})
        await s.commit()
        assert i1.stage_id == c.id and i2.stage_id == c.id
        assert b.deleted_at is not None and [x.id for x in await pv.stages(s, p.id)] == [a.id, c.id]
        moves = (await s.execute(select(StageHistory).where(StageHistory.from_stage_id == b.id))).scalars().all()
        assert [m.item_id for m in moves] == [i1.id]            # only open items get a history row
        assert len(await events(s, "stage.deleted")) == 1


async def test_pipeline_delete_moves_or_archives_and_is_security_event(sm):
    async with sm() as s:
        p1, st1 = await mk_pipeline(s)
        p2, st2 = await mk_pipeline(s, name="تیم فروش")
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p1.id)
        with pytest.raises(Conflict):
            await pv.delete_pipeline(s, p1)
        assert await pv.delete_pipeline(s, p1, target_stage_id=st2[1].id) == 1
        assert it.pipeline_id == p2.id and p1.archived
        with pytest.raises(Conflict, match="آخرین کاریز"):
            await pv.delete_pipeline(s, p2, archive_items=True)
        await s.commit()
        assert len(await events(s, "pipeline.deleted")) == 1


# ---------------- idempotency, locking, lines, conversion ----------------

async def test_idempotent_create_by_external_ref(sm):
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        a, created = await pv.create_item(s, kind="deal", title="سفارش ووکامرس", pipeline_id=p.id, external_ref="woo-1")
        b, created2 = await pv.create_item(s, kind="deal", title="تکراری", pipeline_id=p.id, external_ref="woo-1")
        await s.commit()
        assert created and not created2 and a.id == b.id
        assert (await s.execute(select(func.count()).select_from(PipelineItem))).scalar_one() == 1


async def test_optimistic_locking(sm):
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id)
        v = it.version
        await pv.update_item(s, it, {"title": "ویرایش اول"}, version=v)
        with pytest.raises(pv.StaleVersion):
            await pv.update_item(s, it, {"title": "ویرایش دوم"}, version=v)
        with pytest.raises(pv.StaleVersion):
            await pv.move_stage(s, it, b.id, version=v)


async def test_lines_set_amount_unless_overridden(sm):
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, lines=[
            {"title": "تابلو", "qty": 2, "unit_price": 1_000_000},
            {"title": "بشقاب", "qty": 1, "unit_price": 500_000, "discount_type": "percent", "discount_value": 10,
             "tax_percent": 10}])
        assert it.amount == 2_000_000 + 495_000 and not it.amount_manual
        await pv.update_item(s, it, {"amount": 2_400_000})
        assert it.amount_manual                                    # UI shows the "differs" warning
        await pv.set_lines(s, it, [{"title": "تابلو", "qty": 3, "unit_price": 1_000_000}], keep_manual_amount=True)
        assert it.amount == 2_400_000
        await pv.set_lines(s, it, [{"title": "تابلو", "qty": 3, "unit_price": 1_000_000}])
        assert it.amount == 3_000_000 and not it.amount_manual


async def test_convert_case_to_deal(sm):
    async with sm() as s:
        pd, std = await mk_pipeline(s)
        pc, stc = await mk_pipeline(s, kind="case", name="سرنخ تازه",
                                    stages=[("سرنخ اولیه", 0), ("معامله ایجاد شد", 0)])
        person, _, _ = await ps.create_person(s, first_name="رضا", last_name="امینی", phones=[ps.PhoneIn("09124445566")])
        cs, _ = await pv.create_item(s, kind="case", title="سرنخ نمایشگاه", pipeline_id=pc.id, person_id=person.id,
                                     tags=[])
        deal = await pv.convert_case_to_deal(s, cs, pd.id)
        await s.commit()
        assert deal.kind == "deal" and deal.stage_id == std[0].id and deal.person_id == person.id
        assert cs.status == "closed" and cs.stage_id == stc[1].id
        links = (await s.execute(select(ItemLink))).scalars().all()
        assert {(l.item_id, l.linked_item_id) for l in links} == {(cs.id, deal.id), (deal.id, cs.id)}


async def test_merge_moves_deals_to_survivor(sm):
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        a, _, _ = await ps.create_person(s, first_name="مریم", last_name="احمدی", phones=[ps.PhoneIn("09121234567")])
        b, _, _ = await ps.create_person(s, first_name="مريم", last_name="احمدي", phones=[ps.PhoneIn("09901234567")])
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, person_id=b.id)
        await ps.merge(s, "person", a.id, b.id, {})
        await s.commit()
        await s.refresh(it)
        assert it.person_id == a.id


async def test_health_flags_stagnant_and_rotten(sm):
    async with sm() as s:
        p = await pv.save_pipeline(s, kind="deal", name="فروش", global_rotten_days=10, stages_in=[
            pv.StageIn(name="مذاکره", stagnant_days=3)])
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id)
        assert not it.is_stagnant and not it.is_rotten and not it.has_next_activity
        it.created_at = it.stage_entered_at = utcnow() - timedelta(days=11)
        await s.flush()
        assert await pv.recompute_all_health(s) == 1
        assert it.is_stagnant and it.is_rotten


# ---------------- API ----------------

async def test_api_kanban_quick_add_drag_won_and_today_filter(sm, make_user, client):
    owner = await make_user("owner@x.com", role="owner")
    async with sm() as s:
        p, (a, b, c) = await mk_pipeline(s)
        await s.commit()
    h = await login(client, "owner@x.com")
    r = await client.post("/api/v1/items", headers=h, json={
        "kind": "deal", "title": "سفارش سریع", "pipeline_id": str(p.id), "amount": 5_000_000,
        "new_person": {"name": "نرگس طاهری", "mobile": "09127778899"}})
    assert r.status_code == 201, r.text
    iid, v = r.json()["id"], r.json()["version"]
    assert r.json()["person"] == "نرگس طاهری"
    # the same mobile in a second quick-add attaches the existing person
    r2 = await client.post("/api/v1/items", headers=h, json={
        "kind": "deal", "title": "دوم", "pipeline_id": str(p.id), "new_person": {"name": "ن ط", "mobile": "09127778899"}})
    assert r2.json()["person_id"] == r.json()["person_id"]
    board = (await client.post("/api/v1/items/board", headers=h, json={"pipeline_id": str(p.id)})).json()
    col = board["columns"][0]
    assert col["count"] == 2 and col["sum"] == 5_000_000 and col["items"][0]["health"]["no_next"]
    for st in (b, c):
        r = await client.post(f"/api/v1/items/{iid}/move", headers=h, json={"stage_id": str(st.id), "version": v})
        assert r.status_code == 200, r.text
        v = r.json()["version"]
    assert r.json()["offer_won"] is True                        # final stage offers «موفق شد»
    stale = await client.post(f"/api/v1/items/{iid}/move", headers=h, json={"stage_id": str(a.id), "version": 1})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale"
    r = await client.post(f"/api/v1/items/{iid}/won", headers=h, json={})
    assert r.status_code == 200 and r.json()["status"] == "won"
    board = (await client.post("/api/v1/items/board", headers=h, json={"pipeline_id": str(p.id)})).json()
    assert sum(c["count"] for c in board["columns"]) == 1          # won items leave the kanban
    # «امروز و تاریخ گذشته»: only items with an activity due today or overdue
    async with sm() as s:
        other = (await s.execute(select(PipelineItem).where(PipelineItem.title == "دوم"))).scalar_one()
        other.next_activity_at = utcnow() + timedelta(days=5)
        x, _ = await pv.create_item(s, kind="deal", title="امروز", pipeline_id=p.id)
        x.next_activity_at = utcnow()
        y, _ = await pv.create_item(s, kind="deal", title="عقب‌افتاده", pipeline_id=p.id)
        y.has_overdue = True
        await s.commit()
    board = (await client.post("/api/v1/items/board", headers=h, json={
        "pipeline_id": str(p.id), "today_and_past": True})).json()
    assert sorted(i["title"] for c in board["columns"] for i in c["items"]) == ["امروز", "عقب‌افتاده"]
    # list view summary bar and history
    lst = (await client.post("/api/v1/items/query", headers=h, json={"kind": "deal"})).json()
    assert lst["summary"]["won"] == {"count": 1, "sum": 5_000_000} and lst["summary"]["open"]["count"] == 3
    hist = (await client.get(f"/api/v1/items/{iid}/history", headers=h)).json()
    assert any(e["type"] == "stage" and "تغییر داد" in e["text"] for e in hist)
    times = (await client.get(f"/api/v1/items/{iid}/stage-times", headers=h)).json()
    assert len(times) == 3


async def test_api_lost_needs_reason_and_permission(sm, make_user, client):
    await make_user("seller@x.com", perms=["deals.manage"])
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        await pv.ensure_lookups(s)
        await s.commit()
    h = await login(client, "seller@x.com")
    r = await client.post("/api/v1/items", headers=h, json={"kind": "deal", "title": "د", "pipeline_id": str(p.id)})
    iid = r.json()["id"]
    r = await client.post(f"/api/v1/items/{iid}/lost", headers=h, json={})
    assert r.status_code == 403 and r.json()["detail"]["permission"] == "deals.mark_lost"
    r = await client.post(f"/api/v1/items/{iid}/won", headers=h, json={})
    assert r.status_code == 403


async def test_api_visibility_and_amount_masking(sm, make_user, client):
    g = None
    async with sm() as s:
        g = VisibilityGroup(name="فقط خودم", rules={"deal": "owner_only"})
        s.add(g)
        await s.commit()
    owner = await make_user("owner@x.com", role="owner")
    ali = await make_user("ali@x.com", perms=["deals.manage", "hidden.see_titles"], group=g)
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        mine, _ = await pv.create_item(s, kind="deal", title="مال علی", pipeline_id=p.id, owner_id=ali.id, amount=10)
        theirs, _ = await pv.create_item(s, kind="deal", title="مال مالک", pipeline_id=p.id, owner_id=owner.id,
                                         amount=99)
        await s.commit()
    h = await login(client, "ali@x.com")
    board = (await client.post("/api/v1/items/board", headers=h, json={"pipeline_id": str(p.id)})).json()
    items = board["columns"][0]["items"]
    assert {i["title"]: i.get("masked", False) for i in items} == {"مال علی": False, "مال مالک": True}
    assert board["columns"][0]["sum"] == 10                      # others' amounts never leak into sums
    assert (await client.get(f"/api/v1/items/{theirs.id}", headers=h)).status_code == 404


async def test_api_pipeline_editor_and_quick_filter(sm, make_user, client):
    await make_user("owner@x.com", role="owner")
    await make_user("u@x.com")
    h = await login(client, "owner@x.com")
    r = await client.post("/api/v1/pipelines", headers=h, json={
        "kind": "case", "name": "سرنخ تازه", "stages": [{"name": "سرنخ اولیه", "stagnant_days": 2},
                                                         {"name": "معامله ایجاد شد", "is_final": True}]})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert [s["name"] for s in r.json()["stages"]] == ["سرنخ اولیه", "معامله ایجاد شد"]
    hu = await login(client, "u@x.com")
    r = await client.put(f"/api/v1/pipelines/{pid}", headers=hu, json={"kind": "case", "name": "x", "stages": [
        {"name": "y"}]})
    assert r.status_code == 403
    tag = (await client.post("/api/v1/lookups/tags", headers=h, json={"name": "فوری", "color": "#f00"})).json()
    await client.post("/api/v1/items", headers=h, json={"kind": "case", "title": "با برچسب", "pipeline_id": pid,
                                                        "tags": [tag["id"]]})
    await client.post("/api/v1/items", headers=h, json={"kind": "case", "title": "بی‌برچسب", "pipeline_id": pid})
    for quick, expect in (({"tag_ids": [tag["id"]]}, ["با برچسب"]), ({"no_tag": True}, ["بی‌برچسب"]),
                          ({"no_activity": True}, ["با برچسب", "بی‌برچسب"]), ({"rotten": True}, [])):
        board = (await client.post("/api/v1/items/board", headers=h, json={
            "kind": "case", "pipeline_id": pid, "quick": quick})).json()
        assert sorted(i["title"] for c in board["columns"] for i in c["items"]) == sorted(expect), quick
    r = await client.post(f"/api/v1/pipelines/{pid}/use", headers=h)
    assert (await client.get("/api/v1/pipelines?kind=case", headers=h)).json()["last_used"] == pid


async def test_shipment_and_printable_label(sm, make_user, client):
    await make_user("owner@x.com", role="owner")
    await make_user("viewer@x.com", role="user")
    async with sm() as s:
        p, _ = await mk_pipeline(s)
        await s.commit()
    h = await login(client, "owner@x.com")
    r = await client.post("/api/v1/items", headers=h, json={
        "kind": "deal", "title": "ارسال پک", "pipeline_id": str(p.id), "new_person": {"name": "سارا نیکو", "mobile": "09121112233"}})
    iid = r.json()["id"]
    assert (await client.get(f"/api/v1/items/{iid}/shipment", headers=h)).json() is None
    r = await client.put(f"/api/v1/items/{iid}/shipment", headers=h, json={"carrier": "پست پیشتاز", "tracking_code": "TR-1", "express": True, "status": "shipped"})
    assert r.status_code == 200, r.text
    sh = r.json()
    assert sh["daily_seq"] == 1 and sh["shipped_at"] and sh["delivered_at"] is None
    lab = (await client.get(f"/api/v1/items/{iid}/label", headers=h)).json()
    assert lab["recipient"]["name"] == "سارا نیکو" and lab["recipient"]["phone"] == "09121112233"
    assert lab["shipment"]["tracking_code"] == "TR-1"
    first = (await client.get(f"/api/v1/items/{iid}/shipment", headers=h)).json()["label_printed_at"]
    await client.get(f"/api/v1/items/{iid}/label", headers=h)
    assert (await client.get(f"/api/v1/items/{iid}/shipment", headers=h)).json()["label_printed_at"] == first
    # the second save keeps the express number
    r = await client.put(f"/api/v1/items/{iid}/shipment", headers=h, json={"tracking_code": "TR-2", "express": True, "status": "delivered"})
    assert r.json()["daily_seq"] == 1 and r.json()["delivered_at"]
