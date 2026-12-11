"""Import/export definitions for people and companies (SPEC 3.4)."""
from datetime import date

from sqlalchemy import delete, func, or_, select

from app.core.visibility import visible
from app.modules.identity.models import User
from app.modules.people import service as svc
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroup, ContactGroupMember,
                                       ContactPhone, CustomerStats, Person, PersonCompany)
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.custom_fields import defs_for
from app.shared.io import (ExportSpec, ImportField, ImportSpec, RowError, register_exporter, register_importer)
from app.shared.search import normalize_fa, normalize_phone

TRUE_WORDS = {"1", "true", "yes", "بله", "بلی", "آری", "ویژه", "vip", "دارد", "✓"}


def _bool(v) -> bool:
    return normalize_fa(v) in TRUE_WORDS


def _date(v) -> date:
    try:
        return fe.parse_date(normalize_fa(v).replace(" ", ""))
    except Exception as e:  # noqa: BLE001
        raise RowError(f"تاریخ «{v}» معتبر نیست") from e


def _split_name(full: str) -> tuple[str, str]:
    parts = full.split()
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


async def _custom_fields(session, entity):
    return [ImportField(f"custom.{d.id}", d.label, (d.key,)) for d in await defs_for(session, entity)]


def _custom_values(vals: dict) -> dict:
    return {k.split(".", 1)[1]: v for k, v in vals.items() if k.startswith("custom.")}


async def _owner_id(session, vals, opts):
    if vals.get("owner"):
        o = normalize_fa(vals["owner"])
        u = (await session.execute(select(User.id).where(User.is_active.is_(True), or_(
            func.lower(User.email) == o, User.full_name == vals["owner"].strip())))).scalar()
        if u is None:
            raise RowError(f"کاربر «{vals['owner']}» پیدا نشد")
        return u
    return opts.get("default_owner_id")


async def _match(session, entity, key, vals):
    M = svc.MODELS[entity]
    alive = M.deleted_at.is_(None)
    if key == "mobile":
        nums = [normalize_phone(vals.get(k)) for k in ("mobile", "phone") if vals.get(k)]
        nums = [n for n in nums if n]
        if not nums:
            return None
        return (await session.execute(select(M).join(ContactPhone, ContactPhone.owner_id == M.id).where(
            ContactPhone.owner_type == entity, ContactPhone.number_norm.in_(nums), alive).limit(1))).scalar()
    if key == "email":
        if not vals.get("email"):
            return None
        return (await session.execute(select(M).join(ContactEmail, ContactEmail.owner_id == M.id).where(
            ContactEmail.owner_type == entity, ContactEmail.email == vals["email"].strip().lower(),
            alive).limit(1))).scalar()
    if key == "code":
        conds = []
        if vals.get("manual_code"):
            conds.append(M.manual_code == vals["manual_code"].strip())
        if vals.get("auto_code") and normalize_fa(vals["auto_code"]).isdigit():
            conds.append(M.auto_code == int(normalize_fa(vals["auto_code"])))
        if entity == "company" and vals.get("national_id"):
            conds.append(Company.national_id == vals["national_id"].strip())
        if not conds:
            return None
        return (await session.execute(select(M).where(or_(*conds), alive).limit(1))).scalar()
    return None


async def _apply_update(session, obj, entity, fields: dict, on_match: str) -> bool:
    """update_empty fills only empty values; overwrite replaces. Returns True if changed."""
    phones, emails, addrs = await svc._children(session, entity, obj.id)
    data = {}
    for k, v in fields.items():
        if v in (None, "", [], {}):
            continue
        if k == "phones":
            have = {p.number_norm for p in phones}
            new = [p for p in v if normalize_phone(p.number) not in have]
            if new:
                data["phones"] = [svc.PhoneIn(p.number_raw, p.kind, p.is_primary, p.sms_opt_out) for p in phones] + new
            continue
        if k == "emails":
            have = [e.email for e in emails]
            new = [e for e in v if e.lower() not in have]
            if new:
                data["emails"] = have + new
            continue
        if k == "addresses":
            if not addrs or on_match == "overwrite":
                data["addresses"] = v
            continue
        if k == "custom":
            cur = obj.custom or {}
            c = {ck: cv for ck, cv in v.items() if on_match == "overwrite" or cur.get(ck) in (None, "")}
            if c:
                data["custom"] = c
            continue
        if on_match == "overwrite" or getattr(obj, k, None) in (None, "", False):
            if getattr(obj, k, None) != v:
                data[k] = v
    if not data:
        return False
    if entity == "person":
        await svc.update_person(session, obj, data)
    else:
        await svc.update_company(session, obj, data)
    return True


async def _add_group(session, obj_id, group_id):
    if group_id:
        exists = (await session.execute(select(ContactGroupMember).where(
            ContactGroupMember.group_id == group_id, ContactGroupMember.member_id == obj_id))).first()
        if not exists:
            session.add(ContactGroupMember(group_id=group_id, member_id=obj_id))


# ---------------- people ----------------

PERSON_FIELDS = [
    ImportField("full_name", "نام و نام خانوادگی", ("نام کامل", "full name", "name", "نام مشتری", "مشتری")),
    ImportField("first_name", "نام", ("first name", "firstname", "نام کوچک")),
    ImportField("last_name", "نام خانوادگی", ("last name", "lastname", "family", "نام‌خانوادگی", "فامیلی")),
    ImportField("mobile", "موبایل", ("mobile", "cell", "شماره موبایل", "تلفن همراه", "همراه", "شماره همراه")),
    ImportField("phone", "تلفن", ("phone", "tel", "تلفن ثابت", "شماره تلفن")),
    ImportField("fax", "فکس", ("fax", "نمابر")),
    ImportField("email", "ایمیل", ("email", "e-mail", "پست الکترونیک", "رایانامه")),
    ImportField("job_title", "سمت", ("job title", "title", "position", "عنوان شغلی")),
    ImportField("manual_code", "کد دستی", ("code", "کد", "کد مشتری")),
    ImportField("auto_code", "کد اتوماتیک", ("auto code", "شماره")),
    ImportField("company", "شرکت", ("company", "سازمان", "نام شرکت")),
    ImportField("province", "استان", ("province", "state")),
    ImportField("city", "شهر", ("city",)),
    ImportField("address", "آدرس", ("address", "نشانی")),
    ImportField("postal_code", "کد پستی", ("postal code", "zip", "postcode")),
    ImportField("birthday", "تاریخ تولد", ("birthday", "birth date", "تولد")),
    ImportField("gender", "جنسیت", ("gender", "sex")),
    ImportField("vip", "VIP", ("ویژه", "مشتری ویژه")),
    ImportField("owner", "مسئول", ("owner", "کارشناس")),
    ImportField("notes", "توضیحات", ("notes", "description", "یادداشت")),
]
GENDERS = {"آقا": "male", "مرد": "male", "male": "male", "m": "male", "خانم": "female", "زن": "female",
           "female": "female", "f": "female"}


async def _person_row(session, vals: dict, opts: dict, job) -> str:
    first, last = vals.get("first_name"), vals.get("last_name")
    if not (first or last) and vals.get("full_name"):
        first, last = _split_name(vals["full_name"])
    if not (first or last or vals.get("mobile") or vals.get("email")):
        raise RowError("نام یا موبایل یا ایمیل لازم است")
    phones = []
    for key, kind in (("mobile", "mobile"), ("phone", "phone"), ("fax", "fax")):
        if vals.get(key):
            n = normalize_phone(vals[key])
            if key == "mobile" and not (len(n) == 11 and n.startswith("09")):
                raise RowError(f"شماره موبایل «{vals[key]}» معتبر نیست")
            phones.append(svc.PhoneIn(vals[key], kind))
    emails = [vals["email"].strip().lower()] if vals.get("email") else []
    if emails and "@" not in emails[0]:
        raise RowError(f"ایمیل «{vals['email']}» معتبر نیست")
    addresses = []
    if any(vals.get(k) for k in ("city", "address", "province", "postal_code")):
        addresses.append(svc.AddressIn(province=vals.get("province"), city=vals.get("city"),
                                       address_line=vals.get("address"), postal_code=vals.get("postal_code")))
    fields = {
        "job_title": vals.get("job_title"), "manual_code": vals.get("manual_code"),
        "notes_summary": vals.get("notes"),
        "birthday": _date(vals["birthday"]) if vals.get("birthday") else None,
        "gender": GENDERS.get(normalize_fa(vals["gender"])) if vals.get("gender") else None,
        "vip": _bool(vals["vip"]) if vals.get("vip") else None,
    }
    custom = _custom_values(vals)
    owner_id = await _owner_id(session, vals, opts)
    existing = await _match(session, "person", opts["dedupe_key"], vals)
    if existing is not None:
        if opts["on_match"] == "skip":
            return "skipped"
        upd = {k: v for k, v in fields.items() if v is not None}
        if first or last:
            upd.update(first_name=first, last_name=last) if opts["on_match"] == "overwrite" else None
        upd.update(phones=phones, emails=emails, addresses=addresses, custom=custom)
        if opts["on_match"] == "overwrite" and owner_id:
            upd["owner_id"] = owner_id
        changed = await _apply_update(session, existing, "person", upd, opts["on_match"])
        await _add_group(session, existing.id, opts.get("group_id"))
        return "updated" if changed else "skipped"
    companies = []
    if vals.get("company"):
        cname = vals["company"].strip()
        c = (await session.execute(select(Company).where(Company.search_name == normalize_fa(cname),
                                                         Company.deleted_at.is_(None)).limit(1))).scalar()
        if c is None:
            c, _, _ = await svc.create_company(session, name=cname, owner_id=owner_id, created_by=job.created_by,
                                               source="import", import_job_id=job.id)
        companies.append(svc.CompanyLinkIn(c.id, vals.get("job_title"), True))
    p, created, _ = await svc.create_person(
        session, first_name=first, last_name=last, phones=phones, emails=emails, addresses=addresses,
        companies=companies, owner_id=owner_id, created_by=job.created_by, source="import",
        import_job_id=job.id, custom=custom or None,
        **{k: v for k, v in fields.items() if v is not None})
    await _add_group(session, p.id, opts.get("group_id"))
    if not created:          # matched another person by a strong signal outside the chosen key
        if opts["on_match"] == "skip":
            return "skipped"
        changed = await _apply_update(session, p, "person", {**{k: v for k, v in fields.items() if v is not None},
                                                             "phones": phones, "emails": emails}, opts["on_match"])
        return "updated" if changed else "skipped"
    return "new"


async def _undo(session, job, M, entity) -> int:
    ids = (await session.execute(select(M.id).where(M.import_job_id == job.id))).scalars().all()
    if not ids:
        return 0
    for T in (ContactPhone, ContactEmail, Address):
        await session.execute(delete(T).where(T.owner_type == entity, T.owner_id.in_(ids)))
    await session.execute(delete(ContactGroupMember).where(ContactGroupMember.member_id.in_(ids)))
    await session.execute(delete(M).where(M.id.in_(ids)))
    return len(ids)


async def _undo_people(session, job) -> int:
    n = await _undo(session, job, Person, "person")
    n += await _undo(session, job, Company, "company")       # companies created on the way
    return n


async def _undo_companies(session, job) -> int:
    return await _undo(session, job, Company, "company")


register_importer(ImportSpec("person", "اشخاص", "people.import", PERSON_FIELDS, _person_row, _undo_people,
                             lambda s: _custom_fields(s, "person")))

COMPANY_FIELDS = [
    ImportField("name", "نام شرکت", ("نام", "company", "name", "شرکت", "سازمان"), required=True),
    ImportField("phone", "تلفن", ("phone", "tel", "شماره تلفن")),
    ImportField("mobile", "موبایل", ("mobile",)),
    ImportField("email", "ایمیل", ("email",)),
    ImportField("economic_code", "کد اقتصادی", ("economic code",)),
    ImportField("national_id", "شناسه ملی", ("national id",)),
    ImportField("registration_no", "شماره ثبت", ("registration",)),
    ImportField("industry", "صنعت", ("industry", "حوزه فعالیت")),
    ImportField("manual_code", "کد دستی", ("code", "کد")),
    ImportField("province", "استان", ("province",)),
    ImportField("city", "شهر", ("city",)),
    ImportField("address", "آدرس", ("address", "نشانی")),
    ImportField("postal_code", "کد پستی", ("postal code",)),
    ImportField("vip", "VIP", ("ویژه",)),
    ImportField("owner", "مسئول", ("owner",)),
]


async def _company_row(session, vals, opts, job) -> str:
    phones = [svc.PhoneIn(vals[k], k) for k in ("phone", "mobile") if vals.get(k)]
    emails = [vals["email"].strip().lower()] if vals.get("email") else []
    addresses = []
    if any(vals.get(k) for k in ("city", "address", "province")):
        addresses.append(svc.AddressIn(province=vals.get("province"), city=vals.get("city"),
                                       address_line=vals.get("address"), postal_code=vals.get("postal_code")))
    fields = {k: vals.get(k) for k in ("economic_code", "national_id", "registration_no", "industry", "manual_code")
              if vals.get(k)}
    if vals.get("vip"):
        fields["vip"] = _bool(vals["vip"])
    owner_id = await _owner_id(session, vals, opts)
    existing = await _match(session, "company", opts["dedupe_key"], vals)
    if existing is None:
        existing = (await session.execute(select(Company).where(
            Company.search_name == normalize_fa(vals["name"]), Company.deleted_at.is_(None)).limit(1))).scalar()
    if existing is not None:
        if opts["on_match"] == "skip":
            return "skipped"
        changed = await _apply_update(session, existing, "company",
                                      {**fields, "phones": phones, "emails": emails, "addresses": addresses,
                                       "custom": _custom_values(vals)}, opts["on_match"])
        await _add_group(session, existing.id, opts.get("group_id"))
        return "updated" if changed else "skipped"
    c, created, _ = await svc.create_company(session, name=vals["name"], phones=phones, emails=emails,
                                             addresses=addresses, owner_id=owner_id, created_by=job.created_by,
                                             source="import", import_job_id=job.id,
                                             custom=_custom_values(vals) or None, **fields)
    await _add_group(session, c.id, opts.get("group_id"))
    return "new" if created else "skipped"


register_importer(ImportSpec("company", "شرکت‌ها", "people.import", COMPANY_FIELDS, _company_row, _undo_companies,
                             lambda s: _custom_fields(s, "company")))


# ---------------- export ----------------

PERSON_COLUMNS = {
    "auto_code": "کد اتوماتیک", "manual_code": "کد دستی", "display_name": "نام کامل", "first_name": "نام",
    "last_name": "نام خانوادگی", "mobile": "موبایل", "phones": "همه شماره‌ها", "email": "ایمیل",
    "job_title": "سمت", "companies": "شرکت", "owner": "مسئول", "groups": "گروه‌ها", "province": "استان",
    "city": "شهر", "address": "آدرس", "postal_code": "کد پستی", "vip": "VIP", "birthday": "تاریخ تولد",
    "ltv": "ارزش طول عمر", "orders_count": "تعداد خرید", "created_at": "تاریخ ثبت",
}
COMPANY_COLUMNS = {
    "auto_code": "کد اتوماتیک", "manual_code": "کد دستی", "name": "نام", "phones": "تلفن‌ها", "email": "ایمیل",
    "economic_code": "کد اقتصادی", "national_id": "شناسه ملی", "registration_no": "شماره ثبت",
    "industry": "صنعت", "owner": "مسئول", "groups": "گروه‌ها", "province": "استان", "city": "شهر",
    "address": "آدرس", "vip": "VIP", "created_at": "تاریخ ثبت",
}


async def _custom_columns(session, entity):
    return {f"custom.{d.id}": d.label for d in await defs_for(session, entity)}


async def _fetch(session, user, filter_, columns, entity):
    from app.modules.people.router import sync_custom_filters
    M = svc.MODELS[entity]
    await sync_custom_filters(session, entity)
    stmt = select(M).where(M.deleted_at.is_(None)).order_by(M.auto_code)
    stmt = fe.apply_filter(stmt, filter_, entity, user, fe.Ctx(user_id=user.id))
    stmt = visible(stmt, user, entity, M)
    rows = (await session.execute(stmt)).scalars().unique().all()
    ids = [r.id for r in rows]
    if not ids:
        return []
    phones, emails, addrs, groups, comps = {}, {}, {}, {}, {}
    for p in (await session.execute(select(ContactPhone).where(ContactPhone.owner_type == entity,
              ContactPhone.owner_id.in_(ids)).order_by(ContactPhone.is_primary.desc()))).scalars():
        phones.setdefault(p.owner_id, []).append(p)
    for e in (await session.execute(select(ContactEmail).where(ContactEmail.owner_type == entity,
              ContactEmail.owner_id.in_(ids)))).scalars():
        emails.setdefault(e.owner_id, []).append(e.email)
    for a in (await session.execute(select(Address).where(Address.owner_type == entity,
              Address.owner_id.in_(ids)).order_by(Address.is_default.desc()))).scalars():
        addrs.setdefault(a.owner_id, a)
    for mid, name in (await session.execute(select(ContactGroupMember.member_id, ContactGroup.name).join(
            ContactGroup, ContactGroup.id == ContactGroupMember.group_id).where(
            ContactGroupMember.member_id.in_(ids)))).all():
        groups.setdefault(mid, []).append(name)
    if entity == "person":
        for pid, name in (await session.execute(select(PersonCompany.person_id, Company.name).join(
                Company, Company.id == PersonCompany.company_id).where(PersonCompany.person_id.in_(ids)))).all():
            comps.setdefault(pid, []).append(name)
        stats = {s.person_id: s for s in (await session.execute(
            select(CustomerStats).where(CustomerStats.person_id.in_(ids)))).scalars()}
    owners = dict((await session.execute(select(User.id, User.full_name))).all())
    defs = {str(d.id): d for d in await defs_for(session, entity)}
    out = []
    for r in rows:
        a = addrs.get(r.id)
        ph = phones.get(r.id, [])
        d = {
            "auto_code": r.auto_code, "manual_code": r.manual_code, "owner": owners.get(r.owner_id, ""),
            "phones": [p.number_raw for p in ph], "email": "، ".join(emails.get(r.id, [])),
            "groups": groups.get(r.id, []), "province": a.province if a else "", "city": a.city if a else "",
            "address": a.address_line if a else "", "postal_code": a.postal_code if a else "", "vip": r.vip,
            "created_at": jalali.format_jalali_datetime(r.created_at, persian_digits=False),
        }
        if entity == "person":
            mob = next((p.number_raw for p in ph if p.kind == "mobile"), "")
            st = stats.get(r.id)
            d.update(display_name=r.display_name, first_name=r.first_name, last_name=r.last_name, mobile=mob,
                     job_title=r.job_title, companies=comps.get(r.id, []),
                     birthday=jalali.format_jalali_date(r.birthday, persian_digits=False) if r.birthday else "",
                     ltv=st.ltv if st else 0, orders_count=st.orders_count if st else 0)
        else:
            d.update(name=r.name, economic_code=r.economic_code, national_id=r.national_id,
                     registration_no=r.registration_no, industry=r.industry)
        for k in defs:
            d[f"custom.{k}"] = (r.custom or {}).get(k)
        out.append(d)
    return out


register_exporter(ExportSpec("person", "اشخاص", "people.export", PERSON_COLUMNS,
                             lambda s, u, f, c: _fetch(s, u, f, c, "person"),
                             lambda s: _custom_columns(s, "person")))
register_exporter(ExportSpec("company", "شرکت‌ها", "people.export", COMPANY_COLUMNS,
                             lambda s, u, f, c: _fetch(s, u, f, c, "company"),
                             lambda s: _custom_columns(s, "company")))
