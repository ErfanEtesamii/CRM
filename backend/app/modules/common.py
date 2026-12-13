"""Shared helpers for the 12.x routers (public endpoints without a staff login)."""
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.modules.identity.service import Conflict


def nf(m="یافت نشد"):
    return HTTPException(404, detail={"code": "not_found", "message": m})


def bad(e: Exception, status: int = 409):
    return HTTPException(status, detail={"code": "conflict", "message": str(e)})


async def public_call(fn, actor_name: str = "فرم عمومی"):
    """Runs fn(session) in the default tenant with a system actor and commits. Conflict -> 409 (after committing what was recorded)."""
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="system", name=actor_name))
    async with sessionmaker()() as session:
        try:
            out = await fn(session)
        except Conflict as e:
            await session.commit()
            raise bad(e)
        await session.commit()
        return out
