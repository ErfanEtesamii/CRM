"""Demo/seed data for Part 1 (owner demo rule, SPEC 13.1).

Run: python -m app.seed   (idempotent)
Creates: tenant, system roles, sequences, owner + 5 demo users, visibility groups, teams,
Iranian fixed-date holidays for 1405-1406, a few notifications and audit entries.
"""
import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.db import sessionmaker
from app.models import load_all  # noqa: F401
from app.modules.identity import service as svc
from app.modules.identity.models import Team, TeamMember, Tenant, User, VisibilityGroup
from app.shared.jalali import from_jalali
from app.shared.models import Holiday
from app.shared.notifications import notify
from app.shared.sequences import ensure_sequences

DEMO_PASSWORD = "Demo!2026pass"
FIXED_HOLIDAYS = [(1, 1, "نوروز"), (1, 2, "نوروز"), (1, 3, "نوروز"), (1, 4, "نوروز"),
                  (1, 12, "روز جمهوری اسلامی"), (1, 13, "روز طبیعت"), (3, 14, "رحلت امام خمینی"),
                  (3, 15, "قیام ۱۵ خرداد"), (11, 22, "پیروزی انقلاب"), (12, 29, "ملی شدن صنعت نفت")]


async def seed():
    set_actor(Actor(type="system", name="راه‌اندازی اولیه"))
    s = get_settings()
    async with sessionmaker()() as session:
        if await session.get(Tenant, current_tenant_id()) is None:
            session.add(Tenant(id=current_tenant_id(), name="فرازهنر"))
            await session.flush()
        await ensure_sequences(session)
        roles = await svc.seed_roles(session)
        await svc.get_security(session)

        groups = {}
        for name, rules in [
            ("فروش اینترنتی", {"deal": "owner_and_group", "case": "owner_and_group", "person": "everyone", "company": "everyone"}),
            ("فروش سازمانی", {"deal": "owner_and_team", "case": "owner_and_team", "person": "owner_and_team", "company": "everyone"}),
            ("فقط موارد خودم", {"deal": "owner_only", "case": "owner_only", "person": "owner_only", "company": "owner_only"}),
        ]:
            g = (await session.execute(select(VisibilityGroup).where(VisibilityGroup.name == name))).scalar_one_or_none()
            if g is None:
                g = VisibilityGroup(name=name, rules=rules)
                session.add(g)
                await session.flush()
            groups[name] = g

        async def user(email, name, role, group=None, mobile=None, password=DEMO_PASSWORD):
            u = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if u is None:
                u = await svc.create_user(session, email, name, password, roles[role], mobile,
                                          groups[group].id if group else None)
            return u

        owner = await user(s.seed_owner_email, "عرفان اعتصامی", "owner", password=s.seed_owner_password)
        javad = await user("javad@farazhonar.com", "جواد ترک ترابی", "manager", "فروش سازمانی", "09120000001")
        sara = await user("sara@farazhonar.com", "سارا محمدی", "user", "فروش اینترنتی", "09120000002")
        reza = await user("reza@farazhonar.com", "رضا کریمی", "user", "فروش اینترنتی", "09120000003")
        maryam = await user("maryam@farazhonar.com", "مریم احمدی", "user", "فروش سازمانی", "09120000004")
        ali = await user("ali@farazhonar.com", "علی رضایی", "user", "فقط موارد خودم", "09120000005")

        for tname, mgr, members, desc in [
            ("تیم فروش اینترنتی", sara, [(sara, 2), (reza, 1)], "پیگیری سفارش‌های سایت و بازارها"),
            ("تیم فروش سازمانی", javad, [(javad, 1), (maryam, 1)], "هدایای سازمانی و مشتریان B2B"),
        ]:
            t = (await session.execute(select(Team).where(Team.name == tname))).scalar_one_or_none()
            if t is None:
                t = Team(name=tname, manager_user_id=mgr.id, description=desc)
                session.add(t)
                await session.flush()
                for u, w in members:
                    session.add(TeamMember(team_id=t.id, user_id=u.id, weight=w))

        for jy in (1405, 1406):
            for m, d, title in FIXED_HOLIDAYS:
                day = from_jalali(jy, m, d)
                if (await session.execute(select(Holiday).where(Holiday.day == day))).first() is None:
                    session.add(Holiday(day=day, title=title))

        if not owner.settings.get("demo_seeded"):
            await notify(session, owner, "system", "به Faraz CRM خوش آمدید", "بخش ۱ (کاربران، دسترسی‌ها و موتورهای مشترک) آماده است.")
            await notify(session, owner, "security", "سه بار ورود ناموفق برای ali@farazhonar.com",
                         "نمونه اعلان امنیتی", link="/settings/audit")
            await notify(session, owner, "mention", "جواد ترک ترابی از شما نام برد", "نمونه اعلان مهم", important=True)
            owner.settings = {**owner.settings, "demo_seeded": True}
        await session.commit()
    print("seed done — owner:", s.seed_owner_email, "| demo users password:", "(see docs/demo.md)")


if __name__ == "__main__":
    asyncio.run(seed())
