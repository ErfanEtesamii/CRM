"""Production first-run (idempotent): tenant, sequences, roles, security defaults, public holidays, activity types and the owner account.
NO demo data and NO demo users (those exist only in app.seed, which refuses to run in production)."""
import asyncio
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.db import sessionmaker
from app.core.hardening import check_production
from app.models import load_all  # noqa: F401
from app.modules.identity import service as svc
from app.modules.identity.models import Tenant, User
from app.seed import FIXED_HOLIDAYS, ensure_activity_types
from app.shared.jalali import from_jalali
from app.shared.models import Holiday
from app.shared.sequences import ensure_sequences

log = logging.getLogger("bootstrap")


async def bootstrap():
    s = get_settings()
    check_production(s)
    set_actor(Actor(type="system", name="راه‌اندازی اولیه"))
    async with sessionmaker()() as session:
        if await session.get(Tenant, current_tenant_id()) is None:
            session.add(Tenant(id=current_tenant_id(), name="فرازهنر"))
            await session.flush()
        await ensure_sequences(session)
        roles = await svc.seed_roles(session)
        await svc.get_security(session)
        if (await session.execute(select(User).where(User.email == s.seed_owner_email, User.tenant_id == current_tenant_id()))).scalar_one_or_none() is None:
            await svc.create_user(session, s.seed_owner_email, "مالک سیستم", s.seed_owner_password, roles["owner"])
            log.warning("owner account created: %s — change the password after the first login", s.seed_owner_email)
        for jy in (1405, 1406, 1407):
            for m, d, title in FIXED_HOLIDAYS:
                day = from_jalali(jy, m, d)
                if (await session.execute(select(Holiday).where(Holiday.day == day))).first() is None:
                    session.add(Holiday(day=day, title=title))
        await ensure_activity_types(session)
        await session.commit()
    print("bootstrap done")


if __name__ == "__main__":
    asyncio.run(bootstrap())
