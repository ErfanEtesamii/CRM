"""مرحله ۳: ایمپورت خروجی export.py در Faraz CRM (داخل کانتینر backend).

    python -m tools.didar.import_didar /app/didar_export            # آزمایشی: همه‌چیز rollback می‌شود
    python -m tools.didar.import_didar /app/didar_export --apply    # واقعی

ردیف‌ها مستقیم در دیتابیس نوشته می‌شوند تا هیچ رویداد، اتوماسیون یا پیامکی اجرا نشود.
اجرای دوباره تکراری نمی‌سازد (legacy_didar_id و شناسه‌های ثابت).
"""
import argparse
import asyncio
import json
import re
import secrets
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.core.context import Actor, current_tenant_id, set_actor
from app.core.db import sessionmaker
from app.core.security import hash_password
from app.models import load_all  # noqa: F401
from app.modules.activities.models import Activity, ActivityType, Note
from app.modules.activities.service import due_at_of
from app.modules.billing.models import Product, ProductGroup
from app.modules.billing.service import product_search_text
from app.modules.identity.models import Role, User
from app.modules.migration.service import REF_RE
from app.modules.people import service as ps
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroup, ContactGroupMember, ContactPhone,
                                       Person, PersonCompany)
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import DealLine, LostReason, Pipeline, PipelineItem, Source, Stage, StageHistory, Tag
from app.shared import jalali
from app.shared.models import CustomFieldDef
from app.shared.search import normalize_fa, normalize_fa_display, normalize_phone
from app.shared.sequences import next_number, set_floor

ZERO = "00000000-0000-0000-0000-000000000000"
NS = uuid.UUID("6f3c1f0a-9d1e-4c55-9a55-1d1dadadada1")
stats, problems = Counter(), []
MONEY = 1.0
CREATE_PRODUCTS = False


# ---------------------------------------------------------------- خواندن فایل‌ها

def load(folder: Path, name: str) -> list[dict]:
    f = folder / f"{name}.jsonl"
    if not f.exists():
        return []
    return [json.loads(x) for x in f.read_text(encoding="utf-8").split("\n") if x.strip()]


def merged(folder: Path, name: str) -> list[dict]:
    """ردیف فهرست + جزئیات (جزئیات اولویت دارد، مقدار خالی روی مقدار پر نمی‌نشیند)."""
    details = {d["_id"]: d["detail"] for d in load(folder, f"{name}_detail")}
    out = []
    for r in load(folder, name):
        d = details.get(r.get("Id")) or {}
        if isinstance(d, dict) and not d.get("Id"):
            inner = next((d[k] for k in ("Deal", "Case", "Contact") if isinstance(d.get(k), dict)), None)
            if inner:
                d = {**d, **inner}
            r = {**r, **{k: v for k, v in d.items() if v not in (None, "", [], ZERO)}}
        out.append(r)
    return out


def get(row: dict, *keys):
    for key in keys:
        v = row
        for part in key.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v not in (None, "", ZERO, []):
            return v
    return None


def when(v) -> datetime | None:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.year < 1900 or dt.year > 2200:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=jalali.TEHRAN)


def money(v) -> int:
    try:
        return int(round(float(str(v or 0).replace(",", "")) * MONEY))
    except (TypeError, ValueError):
        return 0


def cut(v, n):
    return str(v)[:n] if v not in (None, "") else None


def text_of(row, *keys, n=300) -> str:
    return (normalize_fa_display(get(row, *keys)) or "")[:n]


def problem(entity, rid, msg):
    stats[f"{entity}: رد شده"] += 1
    problems.append({"entity": entity, "id": rid, "problem": msg})


# ---------------------------------------------------------------- تنظیمات

async def by_name(s, model, name, *where, **defaults):
    """پیدا کردن با نام نرمال‌شده، وگرنه ساختن."""
    key = normalize_fa(name)
    for o in (await s.execute(select(model).where(*where))).scalars():
        if normalize_fa(o.name) == key:
            return o
    o = model(name=name, **defaults)
    s.add(o)
    await s.flush()
    stats[f"{model.__tablename__}: ساخته شد"] += 1
    return o


class Ctx:
    def __init__(self):
        self.users, self.sources, self.reasons, self.tags, self.types = {}, {}, {}, {}, {}
        self.pipes, self.stages, self.groups, self.fields = {}, {}, {}, {}
        self.companies, self.people, self.products, self.items = {}, {}, {}, {}
        self.fallback = None
        self.contact_groups, self.product_codes = {}, {}


async def config(s, folder, c: Ctx):
    role = (await s.execute(select(Role).where(Role.key == "user"))).scalars().first()
    existing = list((await s.execute(select(User))).scalars())
    owner = (await s.execute(select(User).join(Role, Role.id == User.role_id).where(Role.key == "owner"))).scalars().first()
    c.fallback = (owner or existing[0]).id
    for u in load(folder, "users"):
        uid = get(u, "UserId", "Id")
        email = str(get(u, "Email", "UserName") or "").lower()
        name = text_of(u, "DisplayName", "FullName", n=200) or email
        if not uid or not name:
            continue
        found = next((x for x in existing if email and x.email.lower() == email), None) \
            or next((x for x in existing if normalize_fa(x.full_name) == normalize_fa(name)), None)
        if found is None:
            found = User(email=email if "@" in email else f"didar-{uid}@import.invalid", full_name=name,
                         role_id=role.id, is_active=False, password_hash=hash_password(secrets.token_urlsafe(32)))
            s.add(found)
            await s.flush()
            existing.append(found)
            stats["users: ساخته شد (غیرفعال)"] += 1
        c.users[uid] = found.id

    for i, r in enumerate(load(folder, "sources")):
        if get(r, "Id"):
            c.sources[r["Id"]] = (await by_name(s, Source, text_of(r, "Title", "Name", n=200), order=i)).id
    for i, r in enumerate(load(folder, "lost_reasons")):
        if get(r, "Id"):
            c.reasons[r["Id"]] = (await by_name(s, LostReason, text_of(r, "Title", "Name", n=200), order=i)).id
    for name in ("deal_labels", "case_labels", "tags"):
        for r in load(folder, name):
            if get(r, "Id") and text_of(r, "Title", "Name", n=100):
                c.tags[r["Id"]] = (await by_name(s, Tag, text_of(r, "Title", "Name", n=100))).id
    for i, r in enumerate(load(folder, "activity_types")):
        if get(r, "Id"):
            c.types[r["Id"]] = (await by_name(s, ActivityType, text_of(r, "Title", "Name", n=100), order=100 + i)).id
    for r in load(folder, "product_categories"):
        if get(r, "Id"):
            c.groups[r["Id"]] = (await by_name(s, ProductGroup, text_of(r, "Title", "Name", n=200))).id

    for kind, name in (("deal", "deal_pipelines"), ("case", "case_pipelines")):
        for i, p in enumerate(load(folder, name)):
            title = text_of(p, "Title", "Name", n=150)
            pl = await by_name(s, Pipeline, title, Pipeline.kind == kind, kind=kind, order=i)
            c.pipes[p["Id"]] = pl
            for j, st in enumerate(p.get("Stages") or []):
                o = await by_name(s, Stage, text_of(st, "Title", "Name", n=150), Stage.pipeline_id == pl.id,
                                  pipeline_id=pl.id, order=int(st.get("Index") or j),
                                  default_probability=int(st.get("Probability") or 0),
                                  stagnant_days=int(st.get("IdleDay") or 0) or None if st.get("IdleIsActive") else None)
                c.stages[st["Id"]] = o

    # فیلدهای سفارشی: کلید Field_<key> در رکوردها
    for r in load(folder, "custom_fields"):
        key = str(get(r, "Key", "Id") or "").removeprefix("Field_")
        if key:
            c.fields[key] = text_of(r, "Title", n=200) or key


async def custom_of(s, c: Ctx, entity: str, row: dict) -> dict:
    out = {}
    for k, v in (row.get("Fields") or {}).items():
        if v in (None, "", [], {}):
            continue
        short = k.removeprefix("Field_")
        key = f"didar_{short}"[:60]
        if (entity, key) not in c.fields:
            d = (await s.execute(select(CustomFieldDef).where(CustomFieldDef.entity == entity, CustomFieldDef.key == key))).scalars().first()
            if d is None:
                s.add(CustomFieldDef(entity=entity, key=key, label=c.fields.get(short, short), type="text"))
                await s.flush()
            c.fields[(entity, key)] = True
        out[key] = "، ".join(map(str, v)) if isinstance(v, list) else str(v)
    return out


def stamp(o, row):
    created = when(get(row, "RegisterDate", "RegisterTime", "CreateDate"))
    if created:
        o.created_at = created
        o.updated_at = when(get(row, "LastUpdateTime", "UpdateDate", "ModifiedDate")) or created


# ---------------------------------------------------------------- مخاطبین

def pairs(row, key) -> list[tuple[str, str]]:
    kv = get(row, f"{key}.KeyValues") or []
    return [(str(x.get("Key") or ""), str(x.get("Value"))) for x in kv if isinstance(x, dict) and x.get("Value")]


async def contact_children(s, row, kind: str, obj_id):
    has = lambda m: s.execute(select(m.id).where(m.owner_type == kind, m.owner_id == obj_id).limit(1))  # noqa: E731
    if not (await has(ContactPhone)).first():
        phones = [("mobile", get(row, "MobilePhone")), ("phone", get(row, "WorkPhone", "Phone")), ("fax", get(row, "Fax"))]
        phones += [("phone", v) for _, v in pairs(row, "OtherPhones")]
        seen = set()
        for k, raw in phones:
            norm = normalize_phone(str(raw)) if raw else ""
            if not norm or norm in seen:
                continue
            k = "mobile" if norm.startswith("09") else k
            s.add(ContactPhone(owner_type=kind, owner_id=obj_id, kind=k, number_raw=cut(raw, 50), number_norm=norm[:30],
                               is_primary=not seen))
            seen.add(norm)
    if not (await has(ContactEmail)).first():
        emails = [get(row, "Email")] + [v for _, v in pairs(row, "OtherEmails")]
        for i, e in enumerate(dict.fromkeys(str(e).strip().lower() for e in emails if e)):
            s.add(ContactEmail(owner_type=kind, owner_id=obj_id, email=e[:200], is_primary=i == 0))
    if not (await has(Address)).first():
        addrs = pairs(row, "Addresses") or ([("", str(get(row, "Address")))] if get(row, "Address") else [])
        if not addrs and get(row, "CityTitle", "ProvinceTitle"):
            addrs = [("", "")]
        for i, (title, line) in enumerate(addrs):
            s.add(Address(owner_type=kind, owner_id=obj_id, title=cut(title, 100), address_line=line or None,
                          province=cut(get(row, "ProvinceTitle"), 100),
                          city=cut(get(row, "CityTitle"), 100),
                          postal_code=cut(get(row, "ZipCode"), 20), is_default=i == 0))
    await s.flush()


async def segments(s, c: Ctx, row, entity: str, member_id):
    """دسته‌بندی‌های دیدار -> گروه‌های مخاطب."""
    for g in row.get("Segments") or []:
        name = text_of(g, "FullTitle", "Title", n=150)
        if not name:
            continue
        gid = c.contact_groups.get((entity, name))
        if gid is None:
            gid = (await by_name(s, ContactGroup, name, ContactGroup.entity == entity, entity=entity)).id
            c.contact_groups[(entity, name)] = gid
        if not await s.get(ContactGroupMember, (gid, member_id)):
            s.add(ContactGroupMember(group_id=gid, member_id=member_id))
            await s.flush()
            stats["group_members: اضافه شد"] += 1


async def companies(s, folder, c: Ctx):
    for r in merged(folder, "companies"):
        rid = r.get("Id")
        name = text_of(r, "DisplayName", "FirstName", "Name", "CompanyName")
        if not rid or not name:
            problem("companies", rid, "بدون نام")
            continue
        o = (await s.execute(select(Company).where(Company.legacy_didar_id == rid))).scalars().first()
        if o is None:
            o = Company(auto_code=await next_number(s, "company"), name=name, legacy_didar_id=rid,
                        owner_id=c.users.get(get(r, "OwnerId", "Owner.Id")), vip=bool(get(r, "IsVIP")),
                        economic_code=cut(get(r, "EconomicIssue"), 30), national_id=cut(get(r, "NationalID"), 30),
                        registration_no=cut(get(r, "RegistrationNumber"), 30), manual_code=cut(get(r, "CustomerCode"), 50),
                        notes_summary=get(r, "BackgroundInfo"), custom=await custom_of(s, c, "company", r))
            stamp(o, r)
            s.add(o)
            await s.flush()
            stats["companies: ساخته شد"] += 1
        else:
            stats["companies: از قبل بود"] += 1
        await contact_children(s, r, "company", o.id)
        await segments(s, c, r, "company", o.id)
        await ps.refresh_search(s, o)
        c.companies[rid] = o.id


async def people(s, folder, c: Ctx):
    # موبایل -> شخصی که هنوز به دیدار وصل نیست (مثلاً ساخته‌شده توسط همگام‌سازی سفارش‌ها)
    unlinked = {n: pid for n, pid in (await s.execute(
        select(ContactPhone.number_norm, Person.id).join(Person, Person.id == ContactPhone.owner_id)
        .where(ContactPhone.owner_type == "person", ContactPhone.is_shared.is_(False),
               Person.legacy_didar_id.is_(None), Person.deleted_at.is_(None), Person.system_key.is_(None)))).all()}
    rows = merged(folder, "persons")
    for n, r in enumerate(rows, 1):
        rid = r.get("Id")
        if not rid:
            continue
        o = (await s.execute(select(Person).where(Person.legacy_didar_id == rid))).scalars().first()
        if o is None:
            mobile = normalize_phone(str(get(r, "MobilePhone") or ""))
            if mobile in unlinked:
                o = await s.get(Person, unlinked.pop(mobile))
                o.legacy_didar_id = rid
                stats["persons: با شخص موجود یکی شد (موبایل)"] += 1
            else:
                first, last = get(r, "FirstName"), get(r, "LastName")
                o = Person(auto_code=await next_number(s, "person"), legacy_didar_id=rid,
                           owner_id=c.users.get(get(r, "OwnerId", "Owner.Id")), vip=bool(get(r, "IsVIP")),
                           job_title=cut(get(r, "Position"), 150), manual_code=cut(get(r, "CustomerCode"), 50),
                           notes_summary=get(r, "BackgroundInfo"), custom=await custom_of(s, c, "person", r))
                ps.apply_names(o, cut(first, 100), cut(last, 150))
                if not o.display_name:
                    o.display_name = text_of(r, "DisplayName") or str(get(r, "MobilePhone") or "بدون نام")
                born = when(get(r, "BirthDate")) if r.get("BirthDateisValid") else None
                o.birthday = born.date() if born else None
                stamp(o, r)
                s.add(o)
                await s.flush()
                stats["persons: ساخته شد"] += 1
        else:
            stats["persons: از قبل بود"] += 1
        await contact_children(s, r, "person", o.id)
        await segments(s, c, r, "person", o.id)
        company = c.companies.get(get(r, "CompanyId", "Company.Id"))
        if company and not (await s.execute(select(PersonCompany.id).where(
                PersonCompany.person_id == o.id, PersonCompany.company_id == company))).first():
            s.add(PersonCompany(person_id=o.id, company_id=company, role=cut(get(r, "Position"), 150), is_primary=True))
            await s.flush()
        await ps.refresh_search(s, o)
        c.people[rid] = o.id
        if n % 500 == 0:
            print(f"persons {n}/{len(rows)}", flush=True)


def title_key(v) -> str:
    """نام بدون ارتفاع «(h=13)» و نیم‌فاصله."""
    t = " ".join(normalize_fa(str(v or "")).replace("\u200c", " ").split())
    return " ".join(re.sub(r"\(\s*h\s*=\s*[\d.]+\s*\)", "", t, flags=re.I).split()).lower()


async def products(s, folder, c: Ctx):
    existing = list((await s.execute(select(Product))).scalars())
    by_legacy = {p.legacy_didar_id: p.id for p in existing if p.legacy_didar_id}
    titles = {}
    for p in existing:
        titles.setdefault(title_key(p.title), p.id)
    c.product_codes = {p.code: p.id for p in existing}
    for r in load(folder, "products"):
        rid = r.get("Id")
        title = text_of(r, "Title", "TitleForInvoice", "Name")
        code = cut(get(r, "Code"), 300)
        if not rid or not title:
            problem("products", rid, "بدون عنوان")
            continue
        pid = by_legacy.get(rid) or titles.get(title_key(title)) or c.product_codes.get(code)
        if pid:
            o = await s.get(Product, pid)
            if not o.legacy_didar_id:
                o.legacy_didar_id = rid
            stats["products: به محصول موجود وصل شد"] += 1
        elif CREATE_PRODUCTS:
            code = code or rid
            if code in c.product_codes:
                code = f"{code[:250]}-{rid[:8]}"
            o = Product(legacy_didar_id=rid, code=code, title=title, price=money(get(r, "UnitPrice")),
                        group_id=c.groups.get(get(r, "ProductCategoryId", "Category.Id")),
                        active=r.get("IsActive", True) is not False)
            o.search_text = product_search_text(o)
            s.add(o)
            await s.flush()
            c.product_codes[code] = o.id
            titles.setdefault(title_key(title), o.id)
            stats["products: ساخته شد"] += 1
        else:
            stats["products: در CRM نبود (ساخته نشد)"] += 1
            continue
        c.products[rid] = o.id
    await s.flush()


# ---------------------------------------------------------------- معامله و کارت

async def items(s, folder, c: Ctx, kind: str):
    name = "deals" if kind == "deal" else "cases"
    used = set((await s.execute(select(PipelineItem.number).where(PipelineItem.kind == kind))).scalars())
    rows = merged(folder, name)
    codes = [int(get(r, "Code", "Number")) for r in rows if str(get(r, "Code", "Number") or "").isdigit()]
    if codes:
        await set_floor(s, kind, max(codes) + 1)
    for n, r in enumerate(rows, 1):
        rid = r.get("Id")
        if not rid or r.get("IsDeleted"):
            continue
        o = (await s.execute(select(PipelineItem).where(PipelineItem.legacy_didar_id == rid))).scalars().first()
        if o:
            c.items[rid] = o
            stats[f"{name}: از قبل بود"] += 1
            continue
        desc = get(r, "Description")
        ref = m.group(1) if (m := REF_RE.search(desc or "")) else None
        if ref:
            o = (await s.execute(select(PipelineItem).where(PipelineItem.external_ref == ref))).scalars().first()
            if o:
                if not o.legacy_didar_id:
                    o.legacy_didar_id = rid
                    stats[f"{name}: با سفارش همگام‌شده یکی شد"] += 1
                    c.items[rid] = o
                    continue
                ref = None
        stage = c.stages.get(get(r, "PipelineStageId", "PipelineStage.Id", "StageId"))
        if stage is None:
            problem(name, rid, f"مرحله ناشناخته: {get(r, 'PipelineStageId', 'PipelineStage.Title')}")
            continue
        number = int(get(r, "Code", "Number")) if str(get(r, "Code", "Number") or "").isdigit() else None
        if not number or number in used:
            number = await next_number(s, kind)
        used.add(number)
        raw = str(get(r, "Status") or "")
        stats[f"{name} وضعیت دیدار «{raw}»"] += 1
        if kind == "deal":
            status = {"won": "won", "lost": "lost"}.get(raw.lower(), "open")
        else:
            status = "open" if raw.lower() in ("", "pending", "inprogress", "open", "todo", "new") else "closed"
        created = when(get(r, "RegisterTime", "CreateTime")) or datetime.now(timezone.utc)
        closed = when(get(r, {"won": "ChangeToWonTime", "lost": "ChangeToLossTime"}.get(status, "DoneTime"))) or created
        expected = when(get(r, "ExpectedCloseDate", "DueDate" if kind == "case" else "ExpectedCloseDate"))
        o = PipelineItem(
            kind=kind, number=number, legacy_didar_id=rid, external_ref=cut(ref, 150),
            title=text_of(r, "Title") or f"بدون عنوان {number}", pipeline_id=stage.pipeline_id, stage_id=stage.id,
            status=status, owner_id=c.users.get(get(r, "OwnerId", "Owner.Id")),
            person_id=c.people.get(get(r, "PersonId", "Person.Id", "ContactId")),
            company_id=c.companies.get(get(r, "CompanyId", "Company.Id")) or c.companies.get(get(r, "ContactId")),
            source_id=c.sources.get(get(r, "SourceId", "Source.Id")),
            tags=[c.tags[x] for x in (get(r, "LabelIds") or []) if x in c.tags],
            description=desc, custom=await custom_of(s, c, kind, r),
            amount=money(get(r, "Price")) if kind == "deal" else 0,
            payment_status="paid" if get(r, "IsPaid") else "unpaid",
            expected_close_date=expected.date() if expected else None,
            stage_entered_at=when(get(r, "StageChangeTime")) or created,
            closed_at=closed if status != "open" else None,
            won_at=closed if status == "won" else None, lost_at=closed if status == "lost" else None,
            lost_reason_id=c.reasons.get(get(r, "LostReasonId", "LostReason.Id")), lost_note=get(r, "LostReasonNote", "LostReasonOther"),
            created_by=c.users.get(get(r, "CreatorId", "RegisterUserId")))
        stamp(o, r)
        pv.refresh_search(o)
        s.add(o)
        await s.flush()
        s.add(StageHistory(item_id=o.id, to_stage_id=stage.id, to_pipeline_id=stage.pipeline_id,
                           moved_at=o.stage_entered_at, actor_type="system"))
        lines = get(r, "Items") if kind == "deal" else None
        total = 0
        for i, x in enumerate(lines or []):
            qty = float(x.get("Quantity") or 1)
            unit = money(x.get("UnitPrice"))
            # تخفیف دیدار مبلغِ هر واحد است
            discount = min(int(money(x.get("Discount")) * qty), int(qty * unit))
            tax = float(x.get("TaxPercent") or 0)
            amount = pv.line_total(qty, unit, "amount", discount, tax)
            total += amount
            product = c.products.get(x.get("ProductId")) or c.product_codes.get(str(x.get("ProductCode") or ""))
            s.add(DealLine(item_id=o.id, product_id=product, title_snapshot=text_of(x, "Title", "TitleForInvoice") or "محصول",
                           qty=qty, unit_price=unit, discount_value=discount, tax_percent=tax, line_total=amount, order=i))
            stats["deal_lines: ساخته شد"] += 1
            if not product:
                stats["deal_lines: بدون اتصال به محصول (فقط عنوان)"] += 1
        if lines and o.amount and abs(total - o.amount) > 10:
            stats["deals: مبلغ با جمع اقلام فرق دارد (مبلغ دیدار حفظ شد)"] += 1
        c.items[rid] = o
        stats[f"{name}: ساخته شد"] += 1
        if n % 500 == 0:
            print(f"{name} {n}/{len(rows)}", flush=True)
    await s.flush()


# ---------------------------------------------------------------- فعالیت و یادداشت

async def activities(s, folder, c: Ctx):
    default_type = await by_name(s, ActivityType, "وارد‌شده از دیدار", order=999)
    rows = load(folder, "activities")
    for n, r in enumerate(rows, 1):
        rid = r.get("Id")
        if not rid or r.get("IsDeleted"):
            continue
        item = c.items.get(get(r, "DealId", "Deal.Id") or get(r, "CaseId", "Case.Id"))
        contacts = get(r, "ContactIds", "Contacts") or []
        contacts = [x.get("ContactId") or get(x, "Contact.Id") if isinstance(x, dict) else x for x in contacts]
        contacts.append(get(r, "ContactId", "Contact.Id", "PersonId"))
        person = next((c.people[x] for x in contacts if x in c.people), None) or (item.person_id if item else None)
        company = next((c.companies[x] for x in contacts if x in c.companies), None) or (item.company_id if item else None)
        owner = c.users.get(get(r, "OwnerId", "Owner.Id"))
        type_id = get(r, "ActivityTypeId", "ActivityType.Id")
        done = bool(r.get("IsDone"))
        due = when(get(r, "DueDate", "DoneDate", "RegisterDate", "RegisterTime"))

        stats[f"activities گروه دیدار «{r.get('ActivityGroupType')}»"] += 1
        if not type_id:  # در دیدار یادداشت = فعالیت بدون نوع
            body = get(r, "ResultNote", "Note", "Title")
            if not body:
                continue
            nid = uuid.uuid5(NS, f"note:{current_tenant_id()}:{rid}")
            if await s.get(Note, nid):
                stats["notes: از قبل بود"] += 1
                continue
            o = Note(id=nid, body=str(body), author_id=c.users.get(get(r, "CreatorId")) or owner, person_id=person,
                     company_id=company, item_id=item.id if item else None, pinned=bool(r.get("IsPinned")))
            stamp(o, r)
            s.add(o)
            stats["notes: ساخته شد"] += 1
        else:
            if (await s.execute(select(Activity.id).where(Activity.legacy_didar_id == rid))).first():
                stats["activities: از قبل بود"] += 1
                continue
            if due is None:
                problem("activities", rid, "بدون تاریخ")
                continue
            local = due.astimezone(jalali.TEHRAN)
            due_time = local.time().replace(second=0, microsecond=0) if "no" not in str(r.get("DueDateType") or "").lower() and (local.hour or local.minute) else None
            done_at = (when(get(r, "DoneDate")) or due) if done else None
            o = Activity(legacy_didar_id=rid, type_id=c.types.get(type_id, default_type.id),
                         title=text_of(r, "Title") or "فعالیت", description=get(r, "Note"), due_date=local.date(),
                         due_time=due_time, due_at=due_at_of(local.date(), due_time),
                         duration_min=int(r.get("Duration") or 0), owner_id=owner or c.fallback,
                         created_by=c.users.get(get(r, "CreatorId")), done=done, done_at=done_at,
                         done_by=owner if done else None, result=get(r, "ResultNote"), person_id=person,
                         company_id=company, item_id=item.id if item else None, source="user", series_date=local.date())
            stamp(o, r)
            s.add(o)
            stats["activities: ساخته شد"] += 1
        if n % 500 == 0:
            await s.flush()
            print(f"activities {n}/{len(rows)}", flush=True)
    await s.flush()


async def run(args):
    global MONEY, CREATE_PRODUCTS
    CREATE_PRODUCTS = args.create_products
    MONEY = args.money_multiplier
    folder = Path(args.folder)
    if not (folder / "manifest.json").exists():
        raise SystemExit("manifest.json نیست؛ اکسپورت کامل نشده یا مسیر اشتباه است")
    set_actor(Actor(type="system", name="مهاجرت از دیدار"))
    async with sessionmaker()() as s:
        s.info["skip_audit"] = True
        c = Ctx()
        await config(s, folder, c)
        for label, step in (("companies", companies), ("persons", people), ("products", products)):
            print("==", label, flush=True)
            await step(s, folder, c)
        for kind in ("deal", "case"):
            print("==", kind, flush=True)
            await items(s, folder, c, kind)
        print("== activities", flush=True)
        await activities(s, folder, c)
        print("== health + stats", flush=True)
        for item in c.items.values():
            await pv.recompute_health(s, item)
        await s.flush()
        await ps.refresh_stats(s, list(set(c.people.values())))
        if args.apply:
            await s.commit()
        else:
            await s.rollback()

    report = {"applied": args.apply, "stats": dict(sorted(stats.items())), "problems": problems}
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in sorted(stats.items()):
        print(f"{k}: {v}")
    print(f"\n{'ذخیره شد' if args.apply else 'اجرای آزمایشی؛ چیزی ذخیره نشد (برای اجرای واقعی --apply)'} — گزارش: {args.report}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--money-multiplier", type=float, default=1.0, help="دیدار ریال است؛ پیش‌فرض 1")
    ap.add_argument("--create-products", action="store_true", help="محصولاتی از دیدار که در CRM نیستند هم ساخته شوند")
    ap.add_argument("--report", default="didar_import_report.json")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
