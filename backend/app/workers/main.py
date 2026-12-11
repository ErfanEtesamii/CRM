"""arq worker: outbox dispatcher + cron jobs (SPEC 2.6).

Run: arq app.workers.main.WorkerSettings
Later modules append their cron jobs (health flags, RFM, club expiry, birthday SMS...).
"""
from datetime import timedelta
import logging

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import delete, text

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.db import sessionmaker
from app.core.events import dispatch_once
from app.core.logging import setup_logging
from app.models import load_all  # noqa: F401

log = logging.getLogger("worker")


async def dispatch_outbox(ctx):
    total = 0
    while True:
        n = await dispatch_once(sessionmaker(), redis=ctx.get("redis"))
        total += n
        if n == 0:
            break
    return total


async def ensure_audit_partitions(ctx):
    """Create next month's audit_logs partition ahead of time."""
    async with sessionmaker()() as s:
        await s.execute(text("SELECT ensure_audit_partition((now() + interval '1 month')::date)"))
        await s.execute(text("SELECT ensure_audit_partition(now()::date)"))
        await s.commit()


async def cleanup_auth(ctx):
    from app.modules.identity.models import LoginFailure, UserSession
    async with sessionmaker()() as s:
        await s.execute(delete(LoginFailure).where(LoginFailure.at < utcnow() - timedelta(days=1)))
        await s.execute(delete(UserSession).where(UserSession.expires_at < utcnow() - timedelta(days=30)))
        await s.commit()


async def startup(ctx):
    setup_logging()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    functions = [dispatch_outbox]
    cron_jobs = [
        cron(dispatch_outbox, second={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}, run_at_startup=True),
        cron(ensure_audit_partitions, hour={1}, minute={10}, run_at_startup=True),
        cron(cleanup_auth, hour={3}, minute={30}),
    ]
