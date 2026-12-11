import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.base import Base
from app.core.config import get_settings
from app.models import load_all  # noqa: F401

target_metadata = Base.metadata


def run_offline():
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def include_object(obj, name, type_, reflected, compare_to):
    # audit_logs partitions and test-only tables are created outside the ORM metadata;
    # autogenerate must never propose dropping them.
    if type_ in ("table", "index") and reflected and compare_to is None:
        table = name if type_ == "table" else getattr(getattr(obj, "table", None), "name", "")
        if table.startswith(("audit_logs_", "test_demo_")):
            return False
    return True


def _run(conn):
    context.configure(connection=conn, target_metadata=target_metadata, compare_type=True,
                      include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()


async def run_online():
    engine = create_async_engine(get_settings().database_url)
    async with engine.connect() as conn:
        await conn.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    asyncio.run(run_online())
