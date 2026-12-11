"""SPEC 1.5: readable Persian diffs (no object reprs); deactivation wizard leaves nothing orphaned."""
from sqlalchemy import func, select

from app.core.audit import sentence
from app.core.context import Actor, set_actor
from app.modules.identity import service as svc
from app.modules.identity.models import AuditLog
from tests.conftest import load_user
from tests.demo_models import DemoItem, DemoStage, DemoTag


async def test_stage_tags_attachments_produce_readable_diffs(sm, make_user):
    u = await make_user("javad@x.com", name="جواد ترک ترابی")
    async with sm() as s:
        s1, s2 = DemoStage(name="مشتری جدید"), DemoStage(name="ارسال")
        t1, t2 = DemoTag(name="فوری"), DemoTag(name="هدیه سازمانی")
        s.add_all([s1, s2, t1, t2])
        await s.flush()
        it = DemoItem(title="سفارش خاتم", owner_id=u.id, stage_id=s1.id, tags=[t1.id],
                      attachments=[{"name": "factor.pdf", "key": "k1"}])
        s.add(it)
        await s.commit()
        set_actor(Actor(type="user", id=u.id, name="جواد ترک ترابی"))
        it.stage_id = s2.id
        await s.commit()
        it.tags = [t1.id, t2.id]
        it.attachments = [{"name": "factor.pdf", "key": "k1"}, {"name": "photo.jpg", "key": "k2"}]
        it.status = "won"
        await s.commit()
        logs = (await s.execute(select(AuditLog).where(AuditLog.entity_id == it.id).order_by(AuditLog.created_at))
                ).scalars().all()
    set_actor(Actor())
    assert [l.action for l in logs] == ["create", "update", "update"]
    stage_log = logs[1]
    assert sentence(stage_log) == "جواد ترک ترابی مرحله معامله «سفارش خاتم» را از «مشتری جدید» به «ارسال» تغییر داد"
    last = {c["field"]: c for c in logs[2].changes}
    assert last["tags"]["new_display"] == "فوری، هدیه سازمانی"
    assert last["attachments"]["new_display"] == "factor.pdf، photo.jpg"
    assert last["status"]["old_display"] == "باز" and last["status"]["new_display"] == "موفق"
    for l in logs:
        for c in l.changes:
            for v in (c["old_display"], c["new_display"]):
                assert "object at" not in v and "<" not in v and "UUID(" not in v
    assert logs[2].actor_type == "user" and logs[2].actor_name == "جواد ترک ترابی"


async def test_soft_delete_and_restore_audited(sm, make_user):
    u = await make_user("a@x.com")
    async with sm() as s:
        it = DemoItem(title="x", owner_id=u.id)
        s.add(it)
        await s.commit()
        from app.core.base import utcnow
        it.deleted_at = utcnow()
        await s.commit()
        it.deleted_at = None
        await s.commit()
        actions = (await s.execute(select(AuditLog.action).where(AuditLog.entity_id == it.id)
                                   .order_by(AuditLog.created_at))).scalars().all()
    assert actions == ["create", "delete", "restore"]


async def test_deactivation_transfers_every_open_item(sm, make_user):
    svc.register_owned(svc.Owned("test_demo_items", "موارد نمونه", DemoItem,
                                 open_clause=lambda m: m.status == "open"))
    try:
        leaving = await make_user("leave@x.com", name="کاربر رفتنی")
        target = await make_user("target@x.com", name="کاربر مقصد")
        await make_user("owner@x.com", role="owner")
        async with sm() as s:
            for i in range(5):
                s.add(DemoItem(title=f"o{i}", owner_id=leaving.id))
            s.add(DemoItem(title="closed", owner_id=leaving.id, status="won"))
            await s.commit()
        async with sm() as s:
            preview = await svc.deactivation_preview(s, await load_user(s, leaving.id))
            assert preview["test_demo_items"]["count"] == 5
            moved = await svc.deactivate(s, await load_user(s, leaving.id), target.id)
            await s.commit()
        assert moved == {"test_demo_items": 5}
        async with sm() as s:
            orphans = (await s.execute(select(func.count()).select_from(DemoItem).where(
                DemoItem.owner_id == leaving.id, DemoItem.status == "open"))).scalar_one()
            moved_n = (await s.execute(select(func.count()).select_from(DemoItem).where(
                DemoItem.owner_id == target.id))).scalar_one()
            u = await load_user(s, leaving.id)
            bulk = (await s.execute(select(AuditLog).where(AuditLog.entity_type == "test_demo_items",
                                                           AuditLog.meta["bulk"].astext == "true"))).scalars().all()
        assert orphans == 0 and moved_n == 5 and u.is_active is False
        assert bulk[0].meta["count"] == 5
    finally:
        svc.OWNED.pop("test_demo_items", None)


async def test_deactivation_requires_target(sm, make_user):
    import pytest
    svc.register_owned(svc.Owned("test_demo_items", "موارد نمونه", DemoItem))
    try:
        leaving = await make_user("leave@x.com")
        await make_user("owner@x.com", role="owner")
        async with sm() as s:
            s.add(DemoItem(title="o", owner_id=leaving.id))
            await s.commit()
        async with sm() as s:
            with pytest.raises(svc.Conflict):
                await svc.deactivate(s, await load_user(s, leaving.id), None)
    finally:
        svc.OWNED.pop("test_demo_items", None)
