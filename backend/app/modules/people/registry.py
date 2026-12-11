"""Module 3 registrations in the shared engines: filter entities (Didar's person and
company filter fields), global search providers, deactivation wizard, entity names."""
from sqlalchemy import String, cast, func, or_, select, type_coerce
from sqlalchemy.dialects.postgresql import ARRAY

from app.core.visibility import visible
from app.modules.identity.models import User
from app.modules.identity.service import Owned, register_owned
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroupMember, ContactPhone,
                                       CustomerStats, Person, PersonCompany)
from app.shared import filter_engine as fe
from app.shared.entities import register_entity_name
from app.shared.search import Hit, SearchProvider, rank, register_provider

register_entity_name("people", "شخص")
register_entity_name("companies", "شرکت")
register_entity_name("person_groups", "گروه")
register_entity_name("person", "شخص")
register_entity_name("company", "شرکت")


def _agg(M, col, owner_type, Owner, sep=" "):
    return (select(func.string_agg(col, sep)).where(M.owner_type == owner_type, M.owner_id == Owner.id)
            .correlate(Owner).scalar_subquery())


def _groups(Owner):
    """Group ids as text[] so the `tags` comparators accept ids sent as strings."""
    agg = func.array_agg(cast(ContactGroupMember.group_id, String))
    return type_coerce(select(agg).where(ContactGroupMember.member_id == Owner.id)
                       .correlate(Owner).scalar_subquery(), ARRAY(String))


def _register_person():
    fe.register_entity("person", Person, "شخص", visibility_entity="person")
    G = "شخص:"
    P = Person
    for f in (
        fe.FieldDef("person.first_name", "نام", "text", lambda: P.first_name, group=G),
        fe.FieldDef("person.last_name", "نام خانوادگی", "text", lambda: P.last_name, group=G),
        fe.FieldDef("person.display_name", "نام کامل", "text", lambda: P.display_name, group=G),
        fe.FieldDef("person.mobile", "موبایل", "text",
                    lambda: _agg(ContactPhone, ContactPhone.number_norm, "person", P), group=G),
        fe.FieldDef("person.phone", "تلفن", "text",
                    lambda: _agg(ContactPhone, ContactPhone.number_raw, "person", P), group=G),
        fe.FieldDef("person.email", "ایمیل", "text",
                    lambda: _agg(ContactEmail, ContactEmail.email, "person", P), group=G),
        fe.FieldDef("person.owner_id", "مسئول", "user", lambda: P.owner_id, group=G),
        fe.FieldDef("person.vip", "VIP", "bool", lambda: P.vip, group=G),
        fe.FieldDef("person.job_title", "سمت", "text", lambda: P.job_title, group=G),
        fe.FieldDef("person.city", "شهر", "text", lambda: _agg(Address, Address.city, "person", P), group=G),
        fe.FieldDef("person.province", "استان", "text",
                    lambda: _agg(Address, Address.province, "person", P), group=G),
        fe.FieldDef("person.address", "آدرس", "text",
                    lambda: _agg(Address, Address.address_line, "person", P), group=G),
        fe.FieldDef("person.birthday", "تاریخ تولد", "date", lambda: P.birthday, group=G),
        fe.FieldDef("person.created_at", "تاریخ ثبت", "datetime", lambda: P.created_at, group=G),
        fe.FieldDef("person.updated_at", "تاریخ آخرین ویرایش", "datetime", lambda: P.updated_at, group=G),
        fe.FieldDef("person.created_by", "ایجادکننده", "user", lambda: P.created_by, group=G),
        fe.FieldDef("person.manual_code", "کد دستی", "text", lambda: P.manual_code, group=G),
        fe.FieldDef("person.auto_code", "کد اتوماتیک", "number", lambda: P.auto_code, group=G),
        fe.FieldDef("person.gender", "جنسیت", "enum", lambda: P.gender, group=G,
                    options=[{"value": "male", "label": "آقا"}, {"value": "female", "label": "خانم"}]),
        fe.FieldDef("person.groups", "گروه", "tags", lambda: _groups(P), group=G),
        fe.FieldDef("person.company", "شرکت", "text", lambda: (
            select(func.string_agg(Company.name, " ")).join(PersonCompany, PersonCompany.company_id == Company.id)
            .where(PersonCompany.person_id == P.id).correlate(P).scalar_subquery()), group=G),
        fe.FieldDef("person.ltv", "ارزش طول عمر", "money", lambda: CustomerStats.ltv, group=G,
                    joins=(fe.Join("stats", CustomerStats, lambda: CustomerStats.person_id == P.id),)),
        fe.FieldDef("person.orders_count", "تعداد خرید", "number", lambda: CustomerStats.orders_count, group=G,
                    joins=(fe.Join("stats", CustomerStats, lambda: CustomerStats.person_id == P.id),)),
        fe.FieldDef("person.last_purchase_at", "آخرین خرید", "datetime", lambda: CustomerStats.last_purchase_at,
                    group=G, joins=(fe.Join("stats", CustomerStats, lambda: CustomerStats.person_id == P.id),)),
    ):
        fe.register_field("person", f)


def _register_company():
    fe.register_entity("company", Company, "شرکت", visibility_entity="company")
    G = "شرکت:"
    C = Company
    for f in (
        fe.FieldDef("company.name", "نام", "text", lambda: C.name, group=G),
        fe.FieldDef("company.owner_id", "مسئول", "user", lambda: C.owner_id, group=G),
        fe.FieldDef("company.phone", "تلفن", "text",
                    lambda: _agg(ContactPhone, ContactPhone.number_raw, "company", C), group=G),
        fe.FieldDef("company.mobile", "موبایل", "text",
                    lambda: _agg(ContactPhone, ContactPhone.number_norm, "company", C), group=G),
        fe.FieldDef("company.email", "ایمیل", "text",
                    lambda: _agg(ContactEmail, ContactEmail.email, "company", C), group=G),
        fe.FieldDef("company.vip", "VIP", "bool", lambda: C.vip, group=G),
        fe.FieldDef("company.city", "شهر", "text", lambda: _agg(Address, Address.city, "company", C), group=G),
        fe.FieldDef("company.province", "استان", "text",
                    lambda: _agg(Address, Address.province, "company", C), group=G),
        fe.FieldDef("company.address", "آدرس", "text",
                    lambda: _agg(Address, Address.address_line, "company", C), group=G),
        fe.FieldDef("company.created_at", "تاریخ ثبت", "datetime", lambda: C.created_at, group=G),
        fe.FieldDef("company.created_by", "ایجادکننده", "user", lambda: C.created_by, group=G),
        fe.FieldDef("company.industry", "صنعت", "text", lambda: C.industry, group=G),
        fe.FieldDef("company.national_id", "شناسه ملی", "text", lambda: C.national_id, group=G),
        fe.FieldDef("company.economic_code", "کد اقتصادی", "text", lambda: C.economic_code, group=G),
        fe.FieldDef("company.groups", "گروه", "tags", lambda: _groups(C), group=G),
    ):
        fe.register_field("company", f)


_register_person()
_register_company()

register_owned(Owned("people", "اشخاص", Person, open_clause=lambda m: m.system_key.is_(None)))
register_owned(Owned("companies", "شرکت‌ها", Company))


# ---------------- global search ----------------

async def _search_people(session, user, q):
    phones = select(ContactPhone.number_norm).where(ContactPhone.owner_type == "person",
                                                    ContactPhone.owner_id == Person.id).correlate(Person)
    stmt = (select(Person, func.similarity(Person.search_text, q).label("sim"),
                   select(func.min(ContactPhone.number_raw)).where(
                       ContactPhone.owner_type == "person", ContactPhone.owner_id == Person.id,
                       ContactPhone.is_primary.is_(True)).correlate(Person).scalar_subquery().label("mobile"))
            .where(Person.deleted_at.is_(None), or_(Person.search_text.contains(q),
                                                    Person.search_text.op("%")(q)))
            .order_by(func.similarity(Person.search_text, q).desc()).limit(20))
    stmt = visible(stmt, user, "person", Person)
    out = []
    for p, sim, mobile in (await session.execute(stmt)).all():
        keys = [str(p.auto_code), (p.manual_code or "").lower(), *(
            (await session.execute(phones.where(ContactPhone.owner_id == p.id))).scalars().all())]
        out.append(Hit("person", str(p.id), p.display_name, mobile or (p.job_title or ""), f"/people/{p.id}",
                       rank(q, keys, p.search_text, float(sim or 0))))
    return out


async def _search_companies(session, user, q):
    stmt = (select(Company, func.similarity(Company.search_text, q).label("sim"))
            .where(Company.deleted_at.is_(None), or_(Company.search_text.contains(q),
                                                     Company.search_text.op("%")(q)))
            .order_by(func.similarity(Company.search_text, q).desc()).limit(20))
    stmt = visible(stmt, user, "company", Company)
    return [Hit("company", str(c.id), c.name, c.industry or "", f"/companies/{c.id}",
                rank(q, [str(c.auto_code), c.national_id or ""], c.search_text, float(sim or 0)))
            for c, sim in (await session.execute(stmt)).all()]


register_provider(SearchProvider("person", "اشخاص", _search_people))
register_provider(SearchProvider("company", "شرکت‌ها", _search_companies))
