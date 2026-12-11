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

        await seed_people(session, owner, javad, sara, reza, maryam)

        if not owner.settings.get("demo_seeded"):
            await notify(session, owner, "system", "به Faraz CRM خوش آمدید", "بخش ۱ (کاربران، دسترسی‌ها و موتورهای مشترک) آماده است.")
            await notify(session, owner, "security", "سه بار ورود ناموفق برای ali@farazhonar.com",
                         "نمونه اعلان امنیتی", link="/settings/audit")
            await notify(session, owner, "mention", "جواد ترک ترابی از شما نام برد", "نمونه اعلان مهم", important=True)
            owner.settings = {**owner.settings, "demo_seeded": True}
        await session.commit()
    print("seed done — owner:", s.seed_owner_email, "| demo users password:", "(see docs/demo.md)")


PERSON_GROUPS = ["سفارشات اینترنتی", "باشگاه مشتریان", "بانک‌ها", "پرسنل فرازهنر", "دانشگاه", "سفارشات حضوری",
                 "سفارشات سازمانی", "صنعت فولاد", "فرهنگ و هنر", "گفتینو", "نمایشگاه الکامپ"]
COMPANY_GROUPS = ["مشتریان سازمانی", "بانک‌ها", "دانشگاه", "صنعت فولاد"]


async def seed_people(session, owner, javad, sara, reza, maryam):
    """Module 3 demo data (idempotent): groups, the Digikala placeholder person, companies,
    people (incl. a Finglish marketplace name, a shared family phone and two near-duplicates)."""
    from app.modules.people import service as ps
    from app.modules.people.models import ContactGroup, Person
    groups = {}
    for entity, names in (("person", PERSON_GROUPS), ("company", COMPANY_GROUPS)):
        for i, n in enumerate(names):
            g = (await session.execute(select(ContactGroup).where(ContactGroup.entity == entity,
                                                                  ContactGroup.name == n))).scalar_one_or_none()
            if g is None:
                g = ContactGroup(entity=entity, name=n, sort=i)
                session.add(g)
                await session.flush()
            groups[(entity, n)] = g.id
    await ps.get_system_person(session, "digikala_fbd")
    if owner.settings.get("people_seeded"):
        return
    P, A, L = ps.PhoneIn, ps.AddressIn, ps.CompanyLinkIn
    comp = {}
    for name, ind, city, owner_u, nid, grp, tel in [
        ("بانک ملت - اداره کل اصفهان", "بانکداری", "اصفهان", javad, "10100834460", "بانک‌ها", "03132220001"),
        ("فولاد مبارکه", "فولاد", "مبارکه", javad, "10260289498", "صنعت فولاد", "03152730002"),
        ("دانشگاه اصفهان", "آموزش عالی", "اصفهان", maryam, "14000190351", "دانشگاه", "03137930003"),
        ("گالری نقش جهان", "صنایع دستی", "اصفهان", sara, None, "مشتریان سازمانی", "03132210004"),
    ]:
        c, _, _ = await ps.create_company(session, name=name, industry=ind, owner_id=owner_u.id,
                                          created_by=owner.id, national_id=nid, source="seed",
                                          addresses=[A(province="اصفهان", city=city)],
                                          phones=[P(tel, "phone")],
                                          group_ids=[groups[("company", grp)]])
        comp[name] = c
    people = [
        ("مریم", "احمدی", "09121234567", "maryam.ahmadi@example.com", sara, ["سفارشات اینترنتی", "باشگاه مشتریان"],
         "تهران", None, True),
        ("علی", "رضایی", "09131112233", None, reza, ["سفارشات اینترنتی"], "اصفهان", None, False),
        ("Mohammad", "Karimi", "09351234567", None, reza, ["سفارشات اینترنتی"], "شیراز", None, False),
        ("زهرا", "موسوی", "09139876543", "z.mousavi@example.com", javad, ["سفارشات سازمانی"], "اصفهان",
         ("بانک ملت - اداره کل اصفهان", "مدیر روابط عمومی"), True),
        ("حسین", "نجفی", "09133334444", None, javad, ["صنعت فولاد", "سفارشات سازمانی"], "مبارکه",
         ("فولاد مبارکه", "کارشناس خرید"), False),
        ("سارا", "کاظمی", "09125556677", None, maryam, ["دانشگاه"], "اصفهان", ("دانشگاه اصفهان", "معاون اداری"), False),
        ("نرگس", "طاهری", "09127778899", None, sara, ["سفارشات حضوری", "باشگاه مشتریان"], "اصفهان", None, False),
        ("رضا", "امینی", "09124445566", None, sara, ["نمایشگاه الکامپ"], "تهران", None, False),
        ("فاطمه", "صادقی", "09361239876", "f.sadeghi@example.com", reza, ["فرهنگ و هنر"], "کاشان",
         ("گالری نقش جهان", "مدیر گالری"), True),
        ("امیر", "حسینی", "09102223344", None, sara, ["گفتینو"], "تهران", None, False),
    ]
    made = {}
    for first, last, mob, email, own, grps, city, link, vip in people:
        p, _, _ = await ps.create_person(
            session, first_name=first, last_name=last, phones=[P(mob)], emails=[email] if email else [],
            addresses=[A(city=city, province="اصفهان" if city in ("اصفهان", "کاشان", "مبارکه") else None)],
            group_ids=[groups[("person", g)] for g in grps], owner_id=own.id, created_by=owner.id, source="seed",
            vip=vip, companies=[L(comp[link[0]].id, link[1], True)] if link else [])
        made[(first, last)] = p
    # family phone shared by mother and son (confirmed on create => flagged shared)
    await ps.create_person(session, first_name="محسن", last_name="رضایی", phones=[P("09131112233")],
                           addresses=[A(city="اصفهان")], owner_id=reza.id, created_by=owner.id, force=True)
    # near-duplicate of «مریم احمدی» typed differently by a marketplace => merge candidate
    await ps.create_person(session, first_name="مريم", last_name="احمدي", phones=[P("09901234567")],
                           addresses=[A(city="تهران")], owner_id=sara.id, created_by=owner.id, source="seed")
    await ps.set_followup(session, "person", made[("زهرا", "موسوی")].id, "monthly", javad.id)
    await ps.set_followup(session, "company", comp["فولاد مبارکه"].id, "quarterly", javad.id)
    await ps.refresh_stats(session)
    owner.settings = {**owner.settings, "people_seeded": True}


if __name__ == "__main__":
    asyncio.run(seed())
