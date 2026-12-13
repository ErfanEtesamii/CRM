"""Module 3 services: create/update with duplicate check, merge, periodic follow-up,
customer-360 refresh, SMS opt-out lookups (SPEC 3.3, 3.5)."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import write_audit
from app.core.base import utcnow
from app.core.events import emit, subscribe
from app.modules.identity.service import Conflict
from app.modules.people import finglish
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroup, ContactGroupMember,
                                       ContactPhone, CustomerStats, FollowupRule, MergeCandidate, PERIODS,
                                       Person, PersonCompany)
from app.shared import jalali
from app.shared.custom_fields import defs_for, validate_custom
from app.shared.search import build_search_text, normalize_fa, normalize_fa_display, normalize_phone
from app.shared.sequences import next_number

NAME_SIMILARITY = 0.6
MODELS = {"person": Person, "company": Company}
SYSTEM_PEOPLE = {"digikala_fbd": "سفارشات انبار دیجی‌کالا"}


class DuplicateFound(Exception):
    """UI create blocked by a score-100 duplicate (SPEC 3.3 step 1)."""
    def __init__(self, hits: list["Dup"]):
        super().__init__("این شماره یا ایمیل قبلاً برای شخص دیگری ثبت شده است")
        self.hits = hits


# ---------------- registries for later modules ----------------

@dataclass
class ChildRef:
    """A table pointing at a person or company. Merge re-points it from loser to survivor."""
    key: str
    label: str
    model: object
    column: str
    entity: str = "person"


CHILDREN: dict[str, ChildRef] = {}
# async fn(session, entity, survivor, loser) -> dict summary; e.g. Module 8 merges club accounts.
MERGE_HOOKS: list[Callable[..., Awaitable[dict | None]]] = []
# async fn(session, person_ids) -> {person_id: {"ltv","orders_count","last_purchase_at","channels"}}
STATS_PROVIDERS: list[Callable[..., Awaitable[dict]]] = []


def register_child(c: ChildRef):
    CHILDREN[c.key] = c


def register_merge_hook(fn):
    if fn not in MERGE_HOOKS:
        MERGE_HOOKS.append(fn)
    return fn


def register_stats_provider(fn):
    if fn not in STATS_PROVIDERS:
        STATS_PROVIDERS.append(fn)
    return fn


# ---------------- input shapes ----------------

@dataclass
class PhoneIn:
    number: str
    kind: str = "mobile"
    is_primary: bool = False
    sms_opt_out: bool = False


@dataclass
class AddressIn:
    title: str | None = None
    province: str | None = None
    city: str | None = None
    county: str | None = None
    address_line: str | None = None
    postal_code: str | None = None
    is_default: bool = False


@dataclass
class CompanyLinkIn:
    company_id: uuid.UUID
    role: str | None = None
    is_primary: bool = False


@dataclass
class Dup:
    id: uuid.UUID
    score: int
    reasons: list[str] = field(default_factory=list)
    title: str = ""


# ---------------- helpers ----------------

def _norm_phones(phones: list[PhoneIn]) -> list[PhoneIn]:
    out, seen = [], set()
    for p in phones or []:
        n = normalize_phone(p.number)
        if not n or n in seen:
            continue
        seen.add(n)
        out.append(p)
    if out and not any(p.is_primary for p in out):
        out[0].is_primary = True
    return out


def _norm_emails(emails: list[str]) -> list[str]:
    out = []
    for e in emails or []:
        e = (e or "").strip().lower()
        if e and e not in out:
            out.append(e)
    return out


def apply_names(p: Person, first: str | None, last: str | None):
    """Finglish names from marketplaces: keep the raw text, store a Persian version."""
    raw = " ".join(x for x in (first, last) if x).strip()
    if finglish.is_finglish(raw):
        p.name_raw = raw
        first, last = finglish.to_persian(first), finglish.to_persian(last)
    first, last = normalize_fa_display(first) or None, normalize_fa_display(last) or None
    p.first_name, p.last_name = first, last
    if not p.display_name_locked:
        p.display_name = normalize_fa_display(" ".join(x for x in (p.first_name, p.last_name) if x)) or "بدون نام"


async def _children(session, owner_type, owner_id):
    phones = (await session.execute(select(ContactPhone).where(
        ContactPhone.owner_type == owner_type, ContactPhone.owner_id == owner_id))).scalars().all()
    emails = (await session.execute(select(ContactEmail).where(
        ContactEmail.owner_type == owner_type, ContactEmail.owner_id == owner_id))).scalars().all()
    addrs = (await session.execute(select(Address).where(
        Address.owner_type == owner_type, Address.owner_id == owner_id))).scalars().all()
    return phones, emails, addrs


async def refresh_search(session: AsyncSession, obj):
    owner_type = "person" if isinstance(obj, Person) else "company"
    phones, emails, addrs = await _children(session, owner_type, obj.id)
    if isinstance(obj, Person):
        companies = (await session.execute(select(Company.name).join(
            PersonCompany, PersonCompany.company_id == Company.id).where(PersonCompany.person_id == obj.id))
        ).scalars().all()
        obj.search_name = normalize_fa(obj.display_name)
        obj.search_text = build_search_text(obj.display_name, obj.name_raw, obj.manual_code, str(obj.auto_code),
                                            obj.job_title, [p.number_norm for p in phones],
                                            [e.email for e in emails], list(companies), [a.city for a in addrs])
    else:
        obj.search_name = normalize_fa(obj.name)
        obj.search_text = build_search_text(obj.name, obj.manual_code, str(obj.auto_code), obj.national_id,
                                            obj.economic_code, [p.number_norm for p in phones],
                                            [e.email for e in emails], [a.city for a in addrs])


def _display(items, attr) -> str:
    return "، ".join(str(getattr(i, attr)) for i in items) or "—"


async def _replace_phones(session, owner_type, owner_id, phones: list[PhoneIn], shared: set[str] = frozenset()):
    old = (await session.execute(select(ContactPhone).where(
        ContactPhone.owner_type == owner_type, ContactPhone.owner_id == owner_id))).scalars().all()
    old_by = {p.number_norm: p for p in old}
    keep = set()
    for p in _norm_phones(phones):
        n = normalize_phone(p.number)
        keep.add(n)
        row = old_by.get(n)
        if row is None:
            row = ContactPhone(owner_type=owner_type, owner_id=owner_id, number_norm=n)
            session.add(row)
        row.number_raw, row.kind, row.is_primary, row.sms_opt_out = p.number, p.kind, p.is_primary, p.sms_opt_out
        if n in shared:
            row.is_shared = True
    for n, row in old_by.items():
        if n not in keep:
            await session.delete(row)
    return sorted(old_by), sorted(keep)


async def _replace_emails(session, owner_type, owner_id, emails: list[str]):
    old = (await session.execute(select(ContactEmail).where(
        ContactEmail.owner_type == owner_type, ContactEmail.owner_id == owner_id))).scalars().all()
    new = _norm_emails(emails)
    for row in old:
        if row.email not in new:
            await session.delete(row)
    have = {r.email for r in old}
    for i, e in enumerate(new):
        if e not in have:
            session.add(ContactEmail(owner_type=owner_type, owner_id=owner_id, email=e, is_primary=(i == 0)))
    return sorted(have), sorted(new)


async def _replace_addresses(session, owner_type, owner_id, addresses: list[AddressIn]):
    old = (await session.execute(select(Address).where(
        Address.owner_type == owner_type, Address.owner_id == owner_id))).scalars().all()
    old_disp = [", ".join(x for x in (a.city, a.address_line) if x) for a in old]
    for row in old:
        await session.delete(row)
    new_disp = []
    for i, a in enumerate(addresses or []):
        session.add(Address(owner_type=owner_type, owner_id=owner_id, title=a.title, province=a.province,
                            city=a.city, county=a.county, address_line=a.address_line, postal_code=a.postal_code,
                            is_default=a.is_default or i == 0))
        new_disp.append(", ".join(x for x in (a.city, a.address_line) if x))
    return old_disp, new_disp


async def set_groups(session, entity: str, member_id, group_ids: list[uuid.UUID]):
    old = set((await session.execute(select(ContactGroupMember.group_id).where(
        ContactGroupMember.member_id == member_id))).scalars().all())
    new = set(group_ids or [])
    if new:
        valid = set((await session.execute(select(ContactGroup.id).where(
            ContactGroup.id.in_(new), ContactGroup.entity == entity))).scalars().all())
        if valid != new:
            raise Conflict("گروه انتخاب‌شده معتبر نیست")
    if old - new:
        await session.execute(delete(ContactGroupMember).where(
            ContactGroupMember.member_id == member_id, ContactGroupMember.group_id.in_(old - new)))
    for g in new - old:
        session.add(ContactGroupMember(group_id=g, member_id=member_id))
    return old, new


async def _group_names(session, ids) -> str:
    if not ids:
        return "—"
    names = (await session.execute(select(ContactGroup.name).where(ContactGroup.id.in_(ids))
                                   .order_by(ContactGroup.name))).scalars().all()
    return "، ".join(names)


def _child_change(label, field_, old, new, old_disp=None, new_disp=None):
    return {"field": field_, "label": label, "old": old, "new": new,
            "old_display": old_disp if old_disp is not None else ("، ".join(old) or "—"),
            "new_display": new_disp if new_disp is not None else ("، ".join(new) or "—")}


# ---------------- duplicate detection (SPEC 3.3 step 1) ----------------

async def find_duplicates(session: AsyncSession, entity: str, phones: list[str] = (), emails: list[str] = (),
                          name: str | None = None, cities: list[str] = (), company_ids: list = (),
                          national_id: str | None = None, exclude_ids: list = (),
                          ignore_shared: bool = False) -> list[Dup]:
    M = MODELS[entity]
    alive = and_(M.deleted_at.is_(None))
    hits: dict[uuid.UUID, Dup] = {}

    def add(pid, score, reason):
        if pid in exclude_ids:
            return
        d = hits.setdefault(pid, Dup(pid, 0))
        d.score = max(d.score, score)
        if reason not in d.reasons:
            d.reasons.append(reason)

    norm = [n for n in (normalize_phone(p) for p in phones or []) if n]
    if norm:
        q = (select(ContactPhone.owner_id, ContactPhone.number_norm, ContactPhone.is_shared)
             .join(M, M.id == ContactPhone.owner_id)
             .where(ContactPhone.owner_type == entity, ContactPhone.number_norm.in_(norm), alive))
        for oid, num, shared in (await session.execute(q)).all():
            if ignore_shared and shared:
                add(oid, 60, f"شماره مشترک {num}")
            else:
                add(oid, 100, f"شماره {num}")
    em = _norm_emails(list(emails or []))
    if em:
        q = (select(ContactEmail.owner_id, ContactEmail.email).join(M, M.id == ContactEmail.owner_id)
             .where(ContactEmail.owner_type == entity, func.lower(ContactEmail.email).in_(em), alive))
        for oid, e in (await session.execute(q)).all():
            add(oid, 90, f"ایمیل {e}")
    if entity == "company" and national_id:
        for (oid,) in (await session.execute(select(Company.id).where(
                Company.national_id == national_id.strip(), alive))).all():
            add(oid, 100, f"شناسه ملی {national_id}")
    nn = normalize_fa(name)
    if nn and len(nn) >= 3:
        sim = func.similarity(M.search_name, nn)
        same = []
        cities_n = [c.strip() for c in cities or [] if c and c.strip()]
        if cities_n:
            same.append(M.id.in_(select(Address.owner_id).where(Address.owner_type == entity,
                                                                 Address.city.in_(cities_n))))
        if entity == "person" and company_ids:
            same.append(M.id.in_(select(PersonCompany.person_id).where(PersonCompany.company_id.in_(company_ids))))
        if entity == "company":
            same.append(sim > 0.85)            # company names are distinctive enough on their own
        if same:
            q = select(M.id, sim).where(alive, M.search_name.op("%")(nn), sim > NAME_SIMILARITY, or_(*same))
            await session.execute(text("SET LOCAL pg_trgm.similarity_threshold = 0.3"))
            for oid, s in (await session.execute(q)).all():
                add(oid, 60, f"نام مشابه ({int(s * 100)}٪)")
    if hits:
        title = Person.display_name if entity == "person" else Company.name
        rows = dict((await session.execute(select(M.id, title).where(M.id.in_(list(hits))))).all())
        for d in hits.values():
            d.title = rows.get(d.id, "")
    return sorted(hits.values(), key=lambda d: -d.score)


async def record_candidates(session, entity: str, new_id, hits: list[Dup]):
    for h in hits:
        if h.score >= 100 or h.id == new_id:
            continue
        a, b = sorted([new_id, h.id], key=str)
        exists = (await session.execute(select(MergeCandidate.id).where(
            MergeCandidate.entity == entity, MergeCandidate.a_id == a, MergeCandidate.b_id == b))).first()
        if not exists:
            session.add(MergeCandidate(entity=entity, a_id=a, b_id=b, score=h.score, reasons=h.reasons))


# ---------------- people ----------------

async def _validated_custom(session, entity, values):
    return validate_custom(await defs_for(session, entity), values)


async def create_person(session: AsyncSession, *, first_name=None, last_name=None, phones: list[PhoneIn] = (),
                        emails: list[str] = (), addresses: list[AddressIn] = (), group_ids: list = (),
                        companies: list[CompanyLinkIn] = (), owner_id=None, created_by=None, source: str = "ui",
                        force: bool = False, import_job_id=None, **fields) -> tuple[Person, bool, list[Dup]]:
    """Returns (person, created, duplicate hits).

    UI: a score-100 hit raises DuplicateFound unless force (caller checked permission);
        forced creation flags the number as shared.
    API/sync/import upsert: a score-100 hit on a non-shared number/email returns that person.
    Lower scores create merge candidates."""
    phones = _norm_phones(list(phones))
    name = " ".join(x for x in (first_name, last_name) if x)
    if finglish.is_finglish(name):
        name = finglish.to_persian(name)
    hits = await find_duplicates(session, "person", [p.number for p in phones], list(emails), name,
                                 [a.city for a in addresses or []], [c.company_id for c in companies or []],
                                 ignore_shared=(source != "ui"))
    strong = [h for h in hits if h.score >= 100]
    if strong and source != "ui":
        return await session.get(Person, strong[0].id), False, hits
    shared = set()
    if strong:
        if not force:
            raise DuplicateFound(strong)
        shared = {normalize_phone(p.number) for p in phones}
        await session.execute(update(ContactPhone).where(ContactPhone.owner_type == "person",
                                                         ContactPhone.number_norm.in_(shared))
                              .values(is_shared=True))
    custom = await _validated_custom(session, "person", fields.pop("custom", None))
    p = Person(auto_code=await next_number(session, "person"), owner_id=owner_id, created_by=created_by,
               import_job_id=import_job_id, custom=custom, **fields)
    apply_names(p, first_name, last_name)
    session.add(p)
    await session.flush()
    await _replace_phones(session, "person", p.id, phones, shared)
    await _replace_emails(session, "person", p.id, list(emails))
    await _replace_addresses(session, "person", p.id, list(addresses or []))
    await set_groups(session, "person", p.id, list(group_ids or []))
    for c in companies or []:
        session.add(PersonCompany(person_id=p.id, company_id=c.company_id, role=c.role, is_primary=c.is_primary))
    await session.flush()
    await refresh_search(session, p)
    await record_candidates(session, "person", p.id, hits)
    emit(session, "person.created", "person", p.id, {"source": source})
    return p, True, hits


async def update_person(session: AsyncSession, p: Person, data: dict) -> Person:
    """Partial update. Child lists replace the current ones when present; their change is
    written to the person's history as one readable audit row."""
    if p.deleted_at is not None:
        raise Conflict("این شخص حذف شده است")
    changes = []
    if "first_name" in data or "last_name" in data:
        apply_names(p, data.pop("first_name", p.first_name), data.pop("last_name", p.last_name))
    if "display_name" in data:
        dn = (data.pop("display_name") or "").strip()
        if dn and dn != p.display_name:
            p.display_name, p.display_name_locked = dn, True
    if "custom" in data:
        merged = {**(p.custom or {}), **(data.pop("custom") or {})}
        p.custom = await _validated_custom(session, "person", merged)
    if "phones" in data:
        old, new = await _replace_phones(session, "person", p.id, data.pop("phones"))
        if old != new:
            changes.append(_child_change("شماره‌ها", "phones", old, new))
    if "emails" in data:
        old, new = await _replace_emails(session, "person", p.id, data.pop("emails"))
        if old != new:
            changes.append(_child_change("ایمیل‌ها", "emails", old, new))
    if "addresses" in data:
        old, new = await _replace_addresses(session, "person", p.id, data.pop("addresses"))
        if old != new:
            changes.append(_child_change("آدرس‌ها", "addresses", old, new))
    if "group_ids" in data:
        old, new = await set_groups(session, "person", p.id, data.pop("group_ids"))
        if old != new:
            changes.append(_child_change("گروه‌ها", "groups", [str(x) for x in old], [str(x) for x in new],
                                         await _group_names(session, old), await _group_names(session, new)))
    if "companies" in data:
        links = data.pop("companies")
        await session.execute(delete(PersonCompany).where(PersonCompany.person_id == p.id))
        for c in links:
            session.add(PersonCompany(person_id=p.id, company_id=c.company_id, role=c.role, is_primary=c.is_primary))
    for k, v in data.items():
        setattr(p, k, v)
    await session.flush()
    await refresh_search(session, p)
    if changes:
        write_audit(session, "update", entity_type="people", entity_id=p.id, entity_label_=p.display_name,
                    changes=changes)
    emit(session, "person.updated", "person", p.id, {})
    return p


async def soft_delete(session: AsyncSession, obj, user_id=None):
    if getattr(obj, "system_key", None):
        raise Conflict("این رکورد سیستمی است و حذف نمی‌شود")
    obj.deleted_at, obj.deleted_by = utcnow(), user_id
    if isinstance(obj, Person):
        await session.execute(update(FollowupRule).where(FollowupRule.entity == "person",
                                                         FollowupRule.entity_id == obj.id).values(active=False))
    emit(session, f"{'person' if isinstance(obj, Person) else 'company'}.deleted", None, obj.id, {})


async def get_system_person(session: AsyncSession, key: str = "digikala_fbd") -> Person:
    """Placeholder person for marketplace orders without a phone (SPEC 3.5)."""
    p = (await session.execute(select(Person).where(Person.system_key == key))).scalar_one_or_none()
    if p is None:
        p = Person(auto_code=await next_number(session, "person"), system_key=key, display_name_locked=True,
                   display_name=SYSTEM_PEOPLE[key], first_name=SYSTEM_PEOPLE[key])
        session.add(p)
        await session.flush()
        await refresh_search(session, p)
    return p


async def sms_allowed(session: AsyncSession, number: str) -> bool:
    """Every SMS path (Module 7, club campaigns) asks this before sending."""
    n = normalize_phone(number)
    row = (await session.execute(select(func.bool_or(ContactPhone.sms_opt_out)).where(
        ContactPhone.number_norm == n))).scalar()
    return not bool(row)


async def set_sms_opt_out(session: AsyncSession, number: str, opt_out: bool = True) -> int:
    n = normalize_phone(number)
    res = await session.execute(update(ContactPhone).where(ContactPhone.number_norm == n)
                                .values(sms_opt_out=opt_out))
    return res.rowcount


# ---------------- companies ----------------

async def create_company(session: AsyncSession, *, name: str, phones: list[PhoneIn] = (), emails: list[str] = (),
                         addresses: list[AddressIn] = (), group_ids: list = (), owner_id=None, created_by=None,
                         source: str = "ui", force: bool = False, import_job_id=None,
                         **fields) -> tuple[Company, bool, list[Dup]]:
    name = normalize_fa_display(name)
    if not name:
        raise Conflict("نام شرکت الزامی است")
    phones = _norm_phones(list(phones))
    hits = await find_duplicates(session, "company", [p.number for p in phones], list(emails), name,
                                 [a.city for a in addresses or []], national_id=fields.get("national_id"),
                                 ignore_shared=(source != "ui"))
    strong = [h for h in hits if h.score >= 100]
    if strong and source != "ui":
        return await session.get(Company, strong[0].id), False, hits
    if strong and not force:
        raise DuplicateFound(strong)
    custom = await _validated_custom(session, "company", fields.pop("custom", None))
    c = Company(auto_code=await next_number(session, "company"), name=name, owner_id=owner_id,
                created_by=created_by, import_job_id=import_job_id, custom=custom, **fields)
    session.add(c)
    await session.flush()
    await _replace_phones(session, "company", c.id, phones)
    await _replace_emails(session, "company", c.id, list(emails))
    await _replace_addresses(session, "company", c.id, list(addresses or []))
    await set_groups(session, "company", c.id, list(group_ids or []))
    await session.flush()
    await refresh_search(session, c)
    await record_candidates(session, "company", c.id, hits)
    emit(session, "company.created", "company", c.id, {"source": source})
    return c, True, hits


async def update_company(session: AsyncSession, c: Company, data: dict) -> Company:
    if c.deleted_at is not None:
        raise Conflict("این شرکت حذف شده است")
    changes = []
    if "custom" in data:
        c.custom = await _validated_custom(session, "company", {**(c.custom or {}), **(data.pop("custom") or {})})
    for key, label, fn in (("phones", "شماره‌ها", _replace_phones), ("emails", "ایمیل‌ها", _replace_emails),
                           ("addresses", "آدرس‌ها", _replace_addresses)):
        if key in data:
            old, new = await fn(session, "company", c.id, data.pop(key))
            if old != new:
                changes.append(_child_change(label, key, old, new))
    if "group_ids" in data:
        old, new = await set_groups(session, "company", c.id, data.pop("group_ids"))
        if old != new:
            changes.append(_child_change("گروه‌ها", "groups", [str(x) for x in old], [str(x) for x in new],
                                         await _group_names(session, old), await _group_names(session, new)))
    if "name" in data:
        data["name"] = normalize_fa_display(data["name"])
    for k, v in data.items():
        setattr(c, k, v)
    await session.flush()
    await refresh_search(session, c)
    if changes:
        write_audit(session, "update", entity_type="companies", entity_id=c.id, entity_label_=c.name,
                    changes=changes)
    return c


# ---------------- merge (SPEC 3.3 step 3) ----------------

PERSON_MERGE_FIELDS = {
    "first_name": "نام", "last_name": "نام خانوادگی", "display_name": "نام نمایشی", "manual_code": "کد دستی",
    "job_title": "سمت", "owner_id": "مسئول", "vip": "VIP", "birthday": "تاریخ تولد", "gender": "جنسیت",
    "source_id": "شیوه آشنایی", "referrer_person_id": "معرف", "avatar": "عکس", "notes_summary": "توضیحات",
}
COMPANY_MERGE_FIELDS = {
    "name": "نام", "manual_code": "کد دستی", "economic_code": "کد اقتصادی", "national_id": "شناسه ملی",
    "registration_no": "شماره ثبت", "industry": "صنعت", "owner_id": "مسئول", "vip": "VIP",
    "notes_summary": "توضیحات",
}


def merge_fields(entity):
    return PERSON_MERGE_FIELDS if entity == "person" else COMPANY_MERGE_FIELDS


async def merge_preview(session: AsyncSession, entity: str, a, b) -> dict:
    """Counts of what moves from b (loser) to a (survivor)."""
    counts = {}
    for key, label, n in await _child_counts(session, entity, b.id):
        counts[key] = {"label": label, "count": n}
    return counts


async def _child_counts(session, entity, oid):
    out = []
    for M, label, key in ((ContactPhone, "شماره‌ها", "phones"), (ContactEmail, "ایمیل‌ها", "emails"),
                          (Address, "آدرس‌ها", "addresses")):
        n = (await session.execute(select(func.count()).select_from(M).where(
            M.owner_type == entity, M.owner_id == oid))).scalar_one()
        out.append((key, label, n))
    n = (await session.execute(select(func.count()).select_from(ContactGroupMember).where(
        ContactGroupMember.member_id == oid))).scalar_one()
    out.append(("groups", "گروه‌ها", n))
    col = PersonCompany.person_id if entity == "person" else PersonCompany.company_id
    n = (await session.execute(select(func.count()).select_from(PersonCompany).where(col == oid))).scalar_one()
    out.append(("links", "شرکت‌ها" if entity == "person" else "اشخاص", n))
    for c in CHILDREN.values():
        if c.entity != entity:
            continue
        n = (await session.execute(select(func.count()).select_from(c.model).where(
            getattr(c.model, c.column) == oid))).scalar_one()
        out.append((c.key, c.label, n))
    return out


async def merge(session: AsyncSession, entity: str, survivor_id, loser_id, choices: dict[str, str] | None = None,
                user_id=None) -> dict:
    """One transaction. `choices[field] = "loser"` copies the loser's value to the survivor."""
    M = MODELS[entity]
    if survivor_id == loser_id:
        raise Conflict("یک رکورد را نمی‌شود با خودش ادغام کرد")
    s = (await session.execute(select(M).where(M.id == survivor_id).with_for_update())).scalar_one_or_none()
    lo = (await session.execute(select(M).where(M.id == loser_id).with_for_update())).scalar_one_or_none()
    if not s or not lo or s.deleted_at or lo.deleted_at:
        raise Conflict("یکی از دو رکورد پیدا نشد یا حذف شده است")
    if getattr(lo, "system_key", None):
        raise Conflict("رکورد سیستمی را نمی‌شود ادغام و حذف کرد؛ آن را به‌عنوان رکورد اصلی انتخاب کنید")
    fields_ = merge_fields(entity)
    for f, side in (choices or {}).items():
        if f in fields_ and side == "loser":
            setattr(s, f, getattr(lo, f))
            if f == "display_name" and entity == "person":
                s.display_name_locked = True
    for f in fields_:                                  # fill empty survivor fields from loser
        if getattr(s, f) in (None, "") and getattr(lo, f) not in (None, ""):
            setattr(s, f, getattr(lo, f))
    if entity == "person":
        s.vip = bool(s.vip or lo.vip)
    s.custom = {**(lo.custom or {}), **(s.custom or {})}
    s.related_user_ids = sorted(set(s.related_user_ids or []) | set(lo.related_user_ids or []), key=str)
    moved = {}
    # phones / emails: union by normalised value
    sp = {r.number_norm: r for r in (await session.execute(select(ContactPhone).where(
        ContactPhone.owner_type == entity, ContactPhone.owner_id == s.id))).scalars()}
    n = 0
    for r in (await session.execute(select(ContactPhone).where(
            ContactPhone.owner_type == entity, ContactPhone.owner_id == lo.id))).scalars():
        if r.number_norm in sp:
            sp[r.number_norm].sms_opt_out = sp[r.number_norm].sms_opt_out or r.sms_opt_out
            await session.delete(r)
        else:
            r.owner_id, r.is_primary = s.id, False
            n += 1
    moved["phones"] = n
    se = set((await session.execute(select(ContactEmail.email).where(
        ContactEmail.owner_type == entity, ContactEmail.owner_id == s.id))).scalars())
    n = 0
    for r in (await session.execute(select(ContactEmail).where(
            ContactEmail.owner_type == entity, ContactEmail.owner_id == lo.id))).scalars():
        if r.email in se:
            await session.delete(r)
        else:
            r.owner_id, r.is_primary = s.id, False
            n += 1
    moved["emails"] = n
    sa = {(a.city, normalize_fa(a.address_line), a.postal_code) for a in (await session.execute(select(Address).where(
        Address.owner_type == entity, Address.owner_id == s.id))).scalars()}
    n = 0
    for r in (await session.execute(select(Address).where(
            Address.owner_type == entity, Address.owner_id == lo.id))).scalars():
        if (r.city, normalize_fa(r.address_line), r.postal_code) in sa:
            await session.delete(r)
        else:
            r.owner_id, r.is_default = s.id, False
            n += 1
    moved["addresses"] = n
    sg = set((await session.execute(select(ContactGroupMember.group_id).where(
        ContactGroupMember.member_id == s.id))).scalars())
    lg = set((await session.execute(select(ContactGroupMember.group_id).where(
        ContactGroupMember.member_id == lo.id))).scalars())
    await session.execute(delete(ContactGroupMember).where(ContactGroupMember.member_id == lo.id))
    for g in lg - sg:
        session.add(ContactGroupMember(group_id=g, member_id=s.id))
    moved["groups"] = len(lg - sg)
    col, other = ("person_id", "company_id") if entity == "person" else ("company_id", "person_id")
    have = set((await session.execute(select(getattr(PersonCompany, other)).where(
        getattr(PersonCompany, col) == s.id))).scalars())
    n = 0
    for r in (await session.execute(select(PersonCompany).where(getattr(PersonCompany, col) == lo.id))).scalars():
        if getattr(r, other) in have:
            await session.delete(r)
        else:
            setattr(r, col, s.id)
            n += 1
    moved["links"] = n
    if entity == "person":
        await session.execute(update(Person).where(Person.referrer_person_id == lo.id)
                              .values(referrer_person_id=s.id))
        await session.execute(delete(CustomerStats).where(CustomerStats.person_id == lo.id))
    # follow-up: survivor keeps its own rule, otherwise inherits the loser's
    has_rule = (await session.execute(select(FollowupRule.id).where(
        FollowupRule.entity == entity, FollowupRule.entity_id == s.id))).first()
    if has_rule:
        await session.execute(delete(FollowupRule).where(FollowupRule.entity == entity,
                                                         FollowupRule.entity_id == lo.id))
    else:
        await session.execute(update(FollowupRule).where(FollowupRule.entity == entity,
                                                         FollowupRule.entity_id == lo.id).values(entity_id=s.id))
    for c in CHILDREN.values():                         # deals, cases, activities, notes, SMS, invoices...
        if c.entity != entity:
            continue
        res = await session.execute(update(c.model).where(getattr(c.model, c.column) == lo.id)
                                    .values({c.column: s.id}).execution_options(synchronize_session=False))
        moved[c.key] = res.rowcount
    for hook in MERGE_HOOKS:                            # e.g. Module 8 sums club points
        extra = await hook(session, entity, s, lo)
        if extra:
            moved.update(extra)
    # candidates
    a, b = sorted([s.id, lo.id], key=str)
    await session.execute(update(MergeCandidate).where(
        MergeCandidate.entity == entity, MergeCandidate.a_id == a, MergeCandidate.b_id == b)
        .values(status="merged", resolved_by=user_id, resolved_at=utcnow()))
    await session.execute(delete(MergeCandidate).where(
        MergeCandidate.entity == entity, MergeCandidate.status == "open",
        or_(MergeCandidate.a_id == lo.id, MergeCandidate.b_id == lo.id)))
    lo.merged_into_id, lo.deleted_at, lo.deleted_by = s.id, utcnow(), user_id
    await session.flush()
    await refresh_search(session, s)
    label_s = s.display_name if entity == "person" else s.name
    label_l = lo.display_name if entity == "person" else lo.name
    table = "people" if entity == "person" else "companies"
    summary = {k: v for k, v in moved.items() if v}
    write_audit(session, "merge", entity_type=table, entity_id=s.id, entity_label_=label_s,
                meta={"merged_from": str(lo.id), "merged_label": label_l, "moved": summary})
    write_audit(session, "merge", entity_type=table, entity_id=lo.id, entity_label_=label_l,
                meta={"merged_into": str(s.id), "merged_label": label_s})
    emit(session, f"{entity}.merged", entity, s.id, {"loser_id": str(lo.id), "moved": summary})
    if entity == "person":
        await refresh_stats(session, [s.id])
    return moved


async def scan_duplicates(session: AsyncSession, since: datetime | None = None, entity: str = "person") -> int:
    """Nightly job (SPEC 3.3 step 2): recent records vs everyone, by phone, email and
    trigram name within the same city."""
    M = MODELS[entity]
    since = since or (utcnow() - timedelta(days=2))
    recent = (await session.execute(select(M).where(M.deleted_at.is_(None), M.created_at >= since))).scalars().all()
    before = (await session.execute(select(func.count()).select_from(MergeCandidate).where(
        MergeCandidate.entity == entity))).scalar_one()
    for r in recent:
        phones, emails, addrs = await _children(session, entity, r.id)
        comp_ids = []
        if entity == "person":
            comp_ids = (await session.execute(select(PersonCompany.company_id).where(
                PersonCompany.person_id == r.id))).scalars().all()
        hits = await find_duplicates(session, entity, [p.number_norm for p in phones if not p.is_shared],
                                     [e.email for e in emails], r.display_name if entity == "person" else r.name,
                                     [a.city for a in addrs], comp_ids, exclude_ids=[r.id],
                                     national_id=getattr(r, "national_id", None))
        for h in hits:
            a, b = sorted([r.id, h.id], key=str)
            exists = (await session.execute(select(MergeCandidate.id).where(
                MergeCandidate.entity == entity, MergeCandidate.a_id == a, MergeCandidate.b_id == b))).first()
            if not exists:
                session.add(MergeCandidate(entity=entity, a_id=a, b_id=b, score=h.score, reasons=h.reasons))
        await session.flush()
    after = (await session.execute(select(func.count()).select_from(MergeCandidate).where(
        MergeCandidate.entity == entity))).scalar_one()
    return after - before


# ---------------- periodic follow-up (SPEC 3.3 step 4) ----------------

CONTACT_ACTIVITY_KINDS = {"call", "meeting", "message"}


def add_period(d: date, period: str) -> date:
    if period == "weekly":
        return d + timedelta(days=7)
    if period == "biweekly":
        return d + timedelta(days=14)
    months = {"monthly": 1, "quarterly": 3, "semiannual": 6, "yearly": 12}[period]
    return jalali.add_jalali_months(d, months)


def _due_at(d: date) -> datetime:
    """Follow-ups are due at 10:00 Tehran time on their day."""
    return jalali.local_day_start_utc(d) + timedelta(hours=10)


async def set_followup(session: AsyncSession, entity: str, entity_id, period: str | None, owner_id=None,
                       activity_type_id=None, today: date | None = None) -> FollowupRule | None:
    """period=None means «غیرفعال»: cancels the planned follow-up."""
    if period is not None and period not in PERIODS:
        raise Conflict("بازه پیگیری معتبر نیست")
    rule = (await session.execute(select(FollowupRule).where(
        FollowupRule.entity == entity, FollowupRule.entity_id == entity_id))).scalar_one_or_none()
    if period is None:
        if rule and rule.active:
            rule.active, rule.next_due_at = False, None
            emit(session, "followup.cancelled", entity, entity_id, {"rule_id": str(rule.id)})
        return rule
    today = today or jalali.tehran_today()
    if rule is None:
        rule = FollowupRule(entity=entity, entity_id=entity_id, period=period)
        session.add(rule)
    elif rule.active:
        emit(session, "followup.cancelled", entity, entity_id, {"rule_id": str(rule.id), "replaced": True})
    rule.period, rule.active = period, True
    rule.owner_id = owner_id or rule.owner_id
    rule.activity_type_id = activity_type_id or rule.activity_type_id
    rule.next_due_at = _due_at(add_period(today, period))
    await session.flush()
    emit(session, "followup.scheduled", entity, entity_id,
         {"rule_id": str(rule.id), "due_at": rule.next_due_at.isoformat(), "owner_id": str(rule.owner_id or ""),
          "activity_type_id": str(rule.activity_type_id or ""), "period": period})
    return rule


async def contact_activity_done(session: AsyncSession, entity: str, entity_id, done_at: datetime,
                                kind: str = "call") -> FollowupRule | None:
    """Called by Module 5 when a contact-type activity for this person/company is completed."""
    if kind not in CONTACT_ACTIVITY_KINDS:
        return None
    rule = (await session.execute(select(FollowupRule).where(
        FollowupRule.entity == entity, FollowupRule.entity_id == entity_id,
        FollowupRule.active.is_(True)))).scalar_one_or_none()
    if rule is None:
        return None
    rule.next_due_at = _due_at(add_period(jalali.tehran_today(done_at), rule.period))
    emit(session, "followup.scheduled", entity, entity_id,
         {"rule_id": str(rule.id), "due_at": rule.next_due_at.isoformat(), "owner_id": str(rule.owner_id or ""),
          "activity_type_id": str(rule.activity_type_id or ""), "period": rule.period, "after_done": True})
    return rule


# ---------------- customer 360 (SPEC 3.3 step 5) ----------------

async def refresh_stats(session: AsyncSession, person_ids: list | None = None) -> int:
    """Recompute customer_stats rows from every registered provider (deals in Module 4,
    invoices in Module 6, orders in Module 10). Without providers everything is zero."""
    if person_ids is None:
        person_ids = (await session.execute(select(Person.id).where(Person.deleted_at.is_(None)))).scalars().all()
    if not person_ids:
        return 0
    agg = {pid: {"ltv": 0, "orders_count": 0, "last_purchase_at": None, "channels": set()} for pid in person_ids}
    for prov in STATS_PROVIDERS:
        data = await prov(session, person_ids)
        for pid, v in (data or {}).items():
            a = agg.setdefault(pid, {"ltv": 0, "orders_count": 0, "last_purchase_at": None, "channels": set()})
            a["ltv"] += int(v.get("ltv") or 0)
            a["orders_count"] += int(v.get("orders_count") or 0)
            lp = v.get("last_purchase_at")
            if lp and (a["last_purchase_at"] is None or lp > a["last_purchase_at"]):
                a["last_purchase_at"] = lp
            a["channels"] |= set(v.get("channels") or [])
    from sqlalchemy.dialects.postgresql import insert
    for pid, a in agg.items():
        avg = a["ltv"] // a["orders_count"] if a["orders_count"] else 0
        vals = dict(person_id=pid, ltv=a["ltv"], orders_count=a["orders_count"], avg_order=avg,
                    last_purchase_at=a["last_purchase_at"], channels=sorted(a["channels"]), refreshed_at=utcnow())
        stmt = insert(CustomerStats).values(tenant_id=_tenant(), **vals)
        await session.execute(stmt.on_conflict_do_update(index_elements=["person_id"],
                                                         set_={k: v for k, v in vals.items() if k != "person_id"}))
    return len(agg)


def _tenant():
    from app.core.context import current_tenant_id
    return current_tenant_id()


@subscribe("deal.won", "invoice.paid", "order.synced")
async def _stats_on_event(session: AsyncSession, evt):
    pid = (evt.payload or {}).get("person_id")
    if pid:
        await refresh_stats(session, [uuid.UUID(str(pid))])
