"""Enqueue background jobs on the arq worker (SPEC 2.6). With JOBS_INLINE=true (tests,
single-process dev) the job runs inside the request instead."""
import logging

from app.core.config import get_settings
from app.core.context import current_tenant_id

log = logging.getLogger("jobs")
_pool = None


async def enqueue(name: str, *args):
    s = get_settings()
    if s.jobs_inline:
        from app.workers import main as w
        return await getattr(w, name)({}, *args, str(current_tenant_id()))
    global _pool
    from arq import create_pool
    from arq.connections import RedisSettings
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(s.redis_url))
    return await _pool.enqueue_job(name, *args, str(current_tenant_id()))
