import os
import subprocess
import sys

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://postgres@/crm_test?host=/tmp")
os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret!")
os.environ["JOBS_INLINE"] = "true"
os.environ.setdefault("STORAGE_DIR", "/tmp/faraz-crm-test-files")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.base import Base  # noqa: E402
from app.core.context import Actor, set_actor  # noqa: E402
from app.core import db as dbmod  # noqa: E402
from app.models import load_all  # noqa: E402,F401
from app.modules.identity import service as svc  # noqa: E402
from app.modules.identity.models import Tenant, VisibilityGroup  # noqa: E402
from app.shared import filter_engine as fe  # noqa: E402
from app.shared.sequences import ensure_sequences  # noqa: E402
from tests.demo_models import DemoClubAccount, DemoItem, DemoPersonChild, DemoStage, DemoTag  # noqa: E402

PASSWORD = "Passw0rd!x"


def _register_demo_entity():
    ent = fe.register_entity("demo", DemoItem, "نمونه", visibility_entity="deal")
    G = "نمونه:"
    for f in (
        fe.FieldDef("demo.title", "عنوان", "text", lambda: DemoItem.title, group=G),
        fe.FieldDef("demo.amount", "مبلغ", "money", lambda: DemoItem.amount, group=G),
        fe.FieldDef("demo.happened_at", "زمان", "datetime", lambda: DemoItem.happened_at, group=G),
        fe.FieldDef("demo.due_on", "سررسید", "date", lambda: DemoItem.due_on, group=G),
        fe.FieldDef("demo.status", "وضعیت", "enum", lambda: DemoItem.status, group=G,
                    options=[{"value": "open", "label": "باز"}, {"value": "won", "label": "موفق"},
                             {"value": "lost", "label": "ناموفق"}]),
        fe.FieldDef("demo.owner_id", "مسئول", "user", lambda: DemoItem.owner_id, group=G),
        fe.FieldDef("demo.tags", "برچسب", "tags", lambda: DemoItem.tags, group=G),
        fe.FieldDef("demo.vip", "ویژه", "bool", lambda: DemoItem.vip, group=G),
        fe.FieldDef("demo.stage_id", "مرحله", "relation", lambda: DemoItem.stage_id, group=G),
        fe.FieldDef("demo.stage_name", "نام مرحله", "text", lambda: DemoStage.name, group=G,
                    joins=(fe.Join("stage", DemoStage, lambda: DemoStage.id == DemoItem.stage_id),)),
        fe.FieldDef("person.city", "شهر", "text", lambda: DemoItem.city, group="شخص:"),
    ):
        fe.register_field("demo", f)
    return ent


_register_demo_entity()
from app.shared.entities import register_entity_name  # noqa: E402
register_entity_name("test_demo_items", "معامله")

# Module 3 merge registries: a child table and a club-points hook standing in for later modules.
from sqlalchemy import select as _select  # noqa: E402
from app.modules.people import service as people_svc  # noqa: E402
people_svc.register_child(people_svc.ChildRef("demo_children", "موارد نمونه", DemoPersonChild, "person_id"))


@people_svc.register_merge_hook
async def _demo_club_merge(session, entity, survivor, loser):
    if entity != "person":
        return None
    acc = {a.person_id: a for a in (await session.execute(_select(DemoClubAccount).where(
        DemoClubAccount.person_id.in_([survivor.id, loser.id])))).scalars()}
    if loser.id not in acc:
        return None
    if survivor.id in acc:
        acc[survivor.id].points += acc[loser.id].points
        await session.delete(acc[loser.id])
    else:
        acc[loser.id].person_id = survivor.id
    return {"club_points": acc[loser.id].points}


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    env = {**os.environ, "DATABASE_URL": TEST_DB}
    root = os.path.dirname(os.path.dirname(__file__))
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine

    async def drop_demo():               # test-only tables reference migrated ones
        eng = create_async_engine(TEST_DB)
        async with eng.begin() as c:
            for t in ("test_demo_person_children", "test_demo_club_accounts", "test_demo_items",
                      "test_demo_tags", "test_demo_stages"):
                await c.execute(text(f"DROP TABLE IF EXISTS {t} CASCADE"))
        await eng.dispose()
    asyncio.run(drop_demo())
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=root, env=env,
                   capture_output=True)
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    yield


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def sm(migrated_db):
    dbmod.reset_engine(TEST_DB)
    engine = dbmod.get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(
            c, tables=[DemoStage.__table__, DemoTag.__table__, DemoItem.__table__,
                    DemoPersonChild.__table__, DemoClubAccount.__table__]))
    yield dbmod.sessionmaker()
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session", autouse=True)
async def clean(sm):
    async with sm() as s:
        tables = [t for t in reversed(Base.metadata.sorted_tables)]
        names = ", ".join(t.name for t in tables)
        await s.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        await s.commit()
        set_actor(Actor(type="system", name="سیستم"))
        from app.core.context import current_tenant_id
        s.add(Tenant(id=current_tenant_id(), name="فرازهنر"))
        await s.flush()
        await ensure_sequences(s)
        await svc.seed_roles(s)
        await svc.get_security(s)
        await s.commit()
    yield


@pytest.fixture
def make_user(sm):
    async def _make(email, name=None, role="user", group: VisibilityGroup | None = None, perms=None):
        from sqlalchemy import select
        from app.modules.identity.models import Role
        async with sm() as s:
            if perms is not None:
                r = Role(name=f"r-{email}", permissions=perms)
                s.add(r)
                await s.flush()
            else:
                r = (await s.execute(select(Role).where(Role.key == role))).scalar_one()
            u = await svc.create_user(s, email, name or email.split("@")[0], PASSWORD, r,
                                      visibility_group_id=group.id if group else None)
            await s.commit()
            return await load_user(s, u.id)
    return _make


async def load_user(s, uid):
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload
    from app.modules.identity.models import User
    return (await s.execute(select(User).options(joinedload(User.role), joinedload(User.visibility_group))
                            .where(User.id == uid).execution_options(populate_existing=True))).scalar_one()
