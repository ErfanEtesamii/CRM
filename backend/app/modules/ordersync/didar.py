"""The Didar API as the embedded Order Sync engine calls it, answered from this CRM.

The engine (backend/ordersync) is unchanged in logic: its DIDAR_BASE_URL simply points here, so every order is
stored the way it was stored in Didar: person, products, deal in «سفارشات» with its source label and
description, the six checklist activities, notes and product photos."""
import hmac
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_, select

from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.config import get_settings
from app.core.db import sessionmaker
from app.core.secrets import decrypt_json
from app.modules.activities import service as activity_svc
from app.modules.activities.models import Activity, ActivityType, Attachment, Note
from app.modules.billing import service as billing_svc
from app.modules.billing.models import Product, ProductGroup
from app.modules.identity.models import User
from app.modules.ordersync import bootstrap, service
from app.modules.ordersync.models import ContactCode
from app.modules.people import service as people_svc
from app.modules.people.models import Address, ContactPhone, Person
from app.modules.pipelines import service as pipeline_svc
from app.modules.pipelines.models import Pipeline, PipelineItem, Stage, Tag
from app.shared.search import normalize_fa, normalize_phone
from app.shared.storage import storage

log = logging.getLogger("ordersync.api")
router = APIRouter(prefix="/ordersync/didar", tags=["ordersync-engine"])

TEHRAN = ZoneInfo("Asia/Tehran")
NOTE_TYPE = "00000000-0000-0000-0000-000000000000"
REFERENCE_PREFIX = "شناسه یکتای هماهنگ‌سازی:"
REFERENCE = re.compile(re.escape(REFERENCE_PREFIX) + r"\s*(\S+)")
PHONE_LIKE = re.compile(r"^[+\d\s\-۰-۹٠-٩]{10,20}$")
STATUS_OUT = {"open": "Pending", "won": "Won", "lost": "Lost", "closed": "Won"}
STATUS_IN = {"pending": ("open",), "won": ("won", "closed"), "lost": ("lost",)}
MAX_UPLOAD = 10 * 1024 * 1024


class ApiError(ValueError):
    pass


def _envelope(response, message=None, status=200):
    body = {"Response": response, "ErrorCode": 0 if status == 200 else status, "Message": message,
            "IsSuccess": status == 200}
    return body if status == 200 else JSONResponse(body, status_code=status)


def _uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z" if dt else None


def _parse_dt(value) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _int(value) -> int:
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        raise ApiError(f"عدد نامعتبر: {value!r}") from None


async def _serve(request: Request, fn, *, body=None):
    """One authenticated call = one transaction. Bad input -> 400 (the engine does not retry it);
    anything unexpected -> 500, which the engine retries."""
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="sync", name="اتوماسیون سفارشات"))
    async with sessionmaker()() as session:
        state = await bootstrap.state_row(session)
        await session.commit()
        expected = decrypt_json(state.token_enc).get("t", "")
        given = request.query_params.get("apikey") or ""
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            return _envelope(None, "کلید نامعتبر است", 401)
        if body is None:
            try:
                body = await request.json()
            except ValueError:
                body = {}
        try:
            out = await fn(session, body if isinstance(body, dict) else {})
            await session.commit()
        except (ApiError, ValueError, pipeline_svc.Conflict) as e:
            await session.rollback()
            log.warning("ordersync api %s rejected: %s", request.url.path, e)
            return _envelope(None, str(e)[:300], 400)
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            log.exception("ordersync api %s failed", request.url.path)
            return _envelope(None, type(e).__name__, 500)
        return _envelope(out)


# ---------------- people ----------------

async def _primary_mobile(session, person_id) -> str | None:
    return (await session.execute(select(ContactPhone.number_norm).where(
        ContactPhone.owner_type == "person", ContactPhone.owner_id == person_id)
        .order_by(ContactPhone.is_primary.desc()).limit(1))).scalar_one_or_none()


async def _search_contacts(session, keyword: str) -> list[dict]:
    out, seen = [], set()
    row = (await session.execute(select(ContactCode, Person).join(Person, Person.id == ContactCode.person_id).where(
        ContactCode.tenant_id == current_tenant_id(), ContactCode.code == keyword,
        Person.deleted_at.is_(None)))).first()
    if row:
        _, p = row
        seen.add(p.id)
        out.append({"_tp": "contact", "Id": str(p.id), "CustomerCode": keyword, "DisplayName": p.display_name,
                    "MobilePhone": await _primary_mobile(session, p.id)})
    if PHONE_LIKE.match(keyword) and len(normalize_phone(keyword)) >= 10:
        rows = await session.execute(select(Person).join(ContactPhone, ContactPhone.owner_id == Person.id).where(
            Person.tenant_id == current_tenant_id(), ContactPhone.owner_type == "person",
            ContactPhone.number_norm == normalize_phone(keyword), ContactPhone.is_shared.is_(False),
            Person.deleted_at.is_(None)).order_by(Person.created_at).limit(5))
        for p in rows.scalars():
            if p.id not in seen:
                seen.add(p.id)
                # MobilePhone echoes the searched text: the engine compares the two strings
                out.append({"_tp": "contact", "Id": str(p.id), "CustomerCode": None,
                            "DisplayName": p.display_name, "MobilePhone": keyword})
    return out


async def upsert_person(session, c: dict, owner_id=None) -> Person:
    """Contact body (Didar field names) -> person. Existing data is added to, never blanked."""
    code = str(c.get("CustomerCode") or "").strip()
    first = str(c.get("FirstName") or "").strip() or None
    last = str(c.get("LastName") or "").strip() or None
    mobile = str(c.get("MobilePhone") or "").strip()
    landline = str(c.get("Phone") or "").strip()
    email = str(c.get("Email") or "").strip()
    values = ((c.get("Addresses") or {}).get("KeyValues") or [])
    line = str(values[0].get("Value") or "").strip() if values else ""
    province = str(c.get("ProvinceName") or "").strip() or None
    city = str(c.get("CityName") or "").strip() or None
    postal = str(c.get("ZipCode") or "").strip() or None
    address = people_svc.AddressIn(province=province, city=city, address_line=line or None, postal_code=postal) \
        if (line or province or city or postal) else None
    phones = [people_svc.PhoneIn(number=mobile)] if mobile else []
    if landline:
        phones.append(people_svc.PhoneIn(number=landline, kind="home"))

    person = None
    if _uuid(c.get("Id")):
        person = await session.get(Person, _uuid(c["Id"]))
        if person is None or person.deleted_at is not None or person.tenant_id != current_tenant_id():
            person = None
    created = False
    if person is None:
        person, created, _ = await people_svc.create_person(
            session, first_name=first, last_name=last, phones=phones, emails=[email] if email else [],
            addresses=[address] if address else [], owner_id=owner_id, source="api")
    if not created:
        # «مشتری <code>» is the engine's placeholder for a nameless order: never replaces a real name
        placeholder = first == "مشتری" and last == code
        if not placeholder and (person.display_name in ("", "بدون نام") or person.display_name.startswith("مشتری ")):
            people_svc.apply_names(person, first, last)
        have = (await session.execute(select(ContactPhone.number_norm).where(
            ContactPhone.owner_type == "person", ContactPhone.owner_id == person.id))).scalars().all()
        for p in phones:
            n = normalize_phone(p.number)
            if n and n not in have:
                session.add(ContactPhone(owner_type="person", owner_id=person.id, kind=p.kind, number_raw=p.number,
                                         number_norm=n, is_primary=not have))
                have = [*have, n]
        if address and address.address_line:
            known = (await session.execute(select(Address.address_line).where(
                Address.owner_type == "person", Address.owner_id == person.id))).scalars().all()
            if normalize_fa(address.address_line) not in {normalize_fa(a) for a in known}:
                session.add(Address(owner_type="person", owner_id=person.id, province=province, city=city,
                                    address_line=address.address_line, postal_code=postal))
        await session.flush()
        await people_svc.refresh_search(session, person)

    if code:
        link = (await session.execute(select(ContactCode).where(
            ContactCode.tenant_id == current_tenant_id(), ContactCode.code == code))).scalar_one_or_none()
        if link is None:
            session.add(ContactCode(code=code, person_id=person.id))
        else:
            link.person_id = person.id
    await session.flush()
    return person


# ---------------- products ----------------

async def upsert_product(session, data: dict) -> Product:
    code = str(data.get("Code") or "").strip()
    title = str(data.get("Title") or "").strip()[:300]
    if not code or not title:
        raise ApiError("کد و عنوان محصول لازم است")
    if len(code) > 300:
        raise ApiError("کد محصول بیش از حد بلند است")
    existing = await _product_by_code(session, code)
    if existing is not None:
        return existing
    group = _uuid(data.get("ProductCategoryId"))
    if group and await session.get(ProductGroup, group) is None:
        group = None
    return await billing_svc.create_product(session, {
        "code": code, "title": title, "unit": str(data.get("Unit") or "عدد")[:30],
        "price": _int(data.get("UnitPrice")), "group_id": group})


async def _product_by_code(session, code: str) -> Product | None:
    return (await session.execute(select(Product).where(
        Product.tenant_id == current_tenant_id(), Product.code == code))).scalar_one_or_none()


# ---------------- deals ----------------

async def find_item(session, external_ref: str) -> PipelineItem | None:
    return (await session.execute(select(PipelineItem).where(
        PipelineItem.tenant_id == current_tenant_id(), PipelineItem.external_ref == external_ref))).scalar_one_or_none()


async def save_deal(session, deal: dict, items: list[dict]) -> PipelineItem:
    description = str(deal.get("Description") or "")
    match = REFERENCE.search(description)
    person = await session.get(Person, _uuid(deal.get("PersonId"))) if _uuid(deal.get("PersonId")) else None
    if person is None:
        raise ApiError("شخص معامله پیدا نشد (PersonId)")

    lines, details = [], []
    for it in items or []:
        product = await session.get(Product, _uuid(it.get("ProductId"))) if _uuid(it.get("ProductId")) else None
        qty = float(it.get("Quantity") or 1) or 1
        lines.append({"product_id": product.id if product else None,
                      "title": product.title if product else str(deal.get("Title") or "کالا"),
                      "qty": qty, "unit_price": _int(it.get("UnitPrice")),
                      # Didar's Discount is per unit, the CRM's amount discount is per line
                      "discount_type": "amount", "discount_value": _int(it.get("Discount")) * qty,
                      "tax_percent": float(it.get("TaxPercent") or 0)})
        # DealLine has no free text: order number / tracking / shipping cost go to the deal description
        for text in str(it.get("Description") or "").splitlines():
            if text.strip() and text not in description and text not in details:
                details.append(text)
    if details:
        description = "\n".join([description, "", *details]).strip()

    owner = await bootstrap.default_owner(session, _uuid(deal.get("OwnerId")))
    stage = await session.get(Stage, _uuid(deal.get("PipelineStageId"))) if _uuid(deal.get("PipelineStageId")) else None
    tags = []
    for label in deal.get("LabelIds") or []:
        tag = await session.get(Tag, _uuid(label)) if _uuid(label) else None
        if tag is not None:
            tags.append(tag.id)
    item, created = await pipeline_svc.create_item(
        session, kind="deal", title=str(deal.get("Title") or "معامله")[:300],
        pipeline_id=_uuid(deal.get("PipelineId")), stage_id=stage.id if stage else None,
        owner_id=owner.id if owner else None, person_id=person.id,
        external_ref=match.group(1)[:150] if match else None, tags=tags, lines=lines,
        description=description or None)
    if item.external_ref:
        await add_custom_followups(session, item)
    return item


# returned for a follow-up that was switched off; attaching files to it is silently skipped
SKIPPED_ACTIVITY = uuid.UUID("00000000-0000-4000-8000-0000000051cd")


async def _followup_rule(session, type_id) -> dict:
    ids = await bootstrap.ensure(session)
    builtin = (await service.settings_of(session))["checklist"]["builtin"]
    for key, rule in builtin.items():
        if ids.get(f"DIDAR_ACTIVITY_TYPE_{key}_ID") == str(type_id):
            return rule
    return {}


async def add_custom_followups(session, item: PipelineItem):
    """The follow-ups an admin added to the checklist, relative to the order's registration."""
    rules = [r for r in (await service.settings_of(session))["checklist"]["custom"] if r["enabled"]]
    if not rules:
        return
    ids = await bootstrap.ensure(session)
    owner = await bootstrap.default_owner(session, item.owner_id)
    for rule in rules if owner else []:
        due = (datetime.now(timezone.utc) + timedelta(hours=rule["after_hours"])).astimezone(TEHRAN)
        await activity_svc.create_activity(
            session, type_id=uuid.UUID(ids[f"DIDAR_ACTIVITY_TYPE_{rule['type']}_ID"]), title=rule["title"],
            due_date=due.date(), due_time=due.time().replace(second=0, microsecond=0), owner_id=owner.id,
            item_id=item.id, person_id=item.person_id, source="sync")


async def add_activity(session, activity: dict, set_done: bool = False) -> uuid.UUID:
    item = await session.get(PipelineItem, _uuid(activity.get("DealId"))) if _uuid(activity.get("DealId")) else None
    if item is None:
        raise ApiError("معامله فعالیت پیدا نشد (DealId)")
    if str(activity.get("ActivityTypeId")) == NOTE_TYPE:
        note: Note = await activity_svc.add_note(session, None, str(activity.get("ResultNote") or ""),
                                                 item_id=item.id, person_id=item.person_id)
        return note.id
    kind = await session.get(ActivityType, _uuid(activity.get("ActivityTypeId"))) \
        if _uuid(activity.get("ActivityTypeId")) else None
    if kind is None:
        raise ApiError("نوع فعالیت پیدا نشد (ActivityTypeId)")
    owner = await bootstrap.default_owner(session, _uuid(activity.get("OwnerId")) or item.owner_id)
    if owner is None:
        raise ApiError("هیچ کاربر فعالی برای مسئولیت فعالیت وجود ندارد")
    rule = await _followup_rule(session, kind.id)
    if not rule.get("enabled", True):
        return SKIPPED_ACTIVITY
    due = (_parse_dt(activity.get("DueDate")) or datetime.now(timezone.utc)) + timedelta(hours=rule.get("shift_hours", 0))
    due = due.astimezone(TEHRAN)
    a: Activity = await activity_svc.create_activity(
        session, type_id=kind.id, title=str(rule.get("title") or activity.get("Title") or kind.name)[:300], due_date=due.date(),
        due_time=due.time().replace(second=0, microsecond=0), owner_id=owner.id, item_id=item.id,
        person_id=item.person_id, source="sync")
    if set_done or activity.get("IsDone"):
        await activity_svc.complete(session, a, result="انجام شد")
    return a.id


# ---------------- routes (paths are Didar's) ----------------

@router.post("/search/search")
async def search(request: Request):
    async def fn(s, body):
        keyword = str(body.get("Keyword") or "").strip()
        types = body.get("Types") or []
        out = []
        if keyword and "contact" in types:
            out += await _search_contacts(s, keyword)
        if keyword and "deal" in types:
            item = await find_item(s, keyword)
            if item is not None:
                text = item.description or ""
                if f"{REFERENCE_PREFIX} {keyword}" not in text.splitlines():
                    text = f"{text}\n{REFERENCE_PREFIX} {keyword}"
                out.append({"_tp": "deal", "Id": str(item.id), "Description": text})
        return {"List": out, "TotalCount": len(out)}
    return await _serve(request, fn)


@router.post("/contact/save")
async def contact_save(request: Request):
    async def fn(s, body):
        owner = await bootstrap.default_owner(s)
        p = await upsert_person(s, body.get("Contact") or {}, owner_id=owner.id if owner else None)
        return {"Id": str(p.id), "DisplayName": p.display_name}
    return await _serve(request, fn)


@router.post("/shared/GetLocations")
async def locations():
    return _envelope({"Countries": [], "Provinces": [], "Cities": []})


@router.post("/product/categories")
async def categories(request: Request):
    async def fn(s, body):
        rows = (await s.execute(select(ProductGroup).where(ProductGroup.tenant_id == current_tenant_id()))).scalars()
        return [{"Id": str(g.id), "Title": g.name} for g in rows]
    return await _serve(request, fn)


@router.post("/product/getproductbycodes")
async def products_by_codes(request: Request):
    async def fn(s, body):
        codes = [str(c).strip() for c in body.get("Code") or []]
        rows = (await s.execute(select(Product).where(
            Product.tenant_id == current_tenant_id(), Product.code.in_(codes)))).scalars().all()
        return {"Total": len(rows), "Products": [{"Id": str(p.id), "Code": p.code} for p in rows]}
    return await _serve(request, fn)


@router.post("/product/search")
async def product_search(request: Request):
    async def fn(s, body):
        word = str((body.get("Criteria") or {}).get("Keywords") or "").strip()
        if not word:
            return []
        rows = (await s.execute(select(Product).where(
            Product.tenant_id == current_tenant_id(), or_(Product.code == word, Product.title == word))
            .limit(min(_int(body.get("Limit")) or 20, 100)))).scalars()
        return [{"Id": str(p.id), "Code": p.code, "Title": p.title} for p in rows]
    return await _serve(request, fn)


@router.post("/product/save")
async def product_save(request: Request):
    async def fn(s, body):
        p = await upsert_product(s, body.get("Product") or {})
        return {"Id": str(p.id)}
    return await _serve(request, fn)


@router.post("/pipeline/list/0")
async def pipelines(request: Request):
    async def fn(s, body):
        out = []
        for p in (await s.execute(select(Pipeline).where(
                Pipeline.tenant_id == current_tenant_id(), Pipeline.kind == "deal"))).scalars():
            stages = (await s.execute(select(Stage).where(Stage.pipeline_id == p.id, Stage.deleted_at.is_(None))
                                      .order_by(Stage.order))).scalars()
            out.append({"Id": str(p.id), "Title": p.name,
                        "Stages": [{"Id": str(st.id), "Title": st.name} for st in stages]})
        return out
    return await _serve(request, fn)


@router.get("/Label/GetDealLabels")
async def labels(request: Request):
    async def fn(s, body):
        rows = (await s.execute(select(Tag).where(Tag.tenant_id == current_tenant_id()))).scalars()
        return [{"Id": str(t.id), "Title": t.name, "Type": "Deal"} for t in rows]
    return await _serve(request, fn, body={})


@router.post("/deal/save_v2")
async def deal_save(request: Request):
    async def fn(s, body):
        item = await save_deal(s, body.get("Deal") or {}, body.get("DealItems") or [])
        return {"Id": str(item.id), "Code": item.number}
    return await _serve(request, fn)


@router.post("/deal/search_v2")
async def deal_search(request: Request):
    async def fn(s, body):
        c = body.get("Criteria") or {}
        where = [PipelineItem.tenant_id == current_tenant_id(), PipelineItem.kind == "deal",
                 PipelineItem.deleted_at.is_(None)]
        if since := _parse_dt(c.get("SearchFromTime")):
            where.append(PipelineItem.created_at >= since)
        if until := _parse_dt(c.get("SearchToTime")):
            where.append(PipelineItem.created_at <= until)
        for key, column in (("PipelineId", PipelineItem.pipeline_id), ("PipelineStageId", PipelineItem.stage_id)):
            if _uuid(c.get(key)):
                where.append(column == _uuid(c[key]))
        if wanted := STATUS_IN.get(str(c.get("Status") or "").lower()):
            where.append(PipelineItem.status.in_(wanted))
        if labels_ := [_uuid(x) for x in c.get("LabelIds") or [] if _uuid(x)]:
            where.append(PipelineItem.tags.overlap(labels_))
        total, price = (await s.execute(select(func.count(), func.coalesce(func.sum(PipelineItem.amount), 0))
                                        .where(*where))).one()
        rows = (await s.execute(select(PipelineItem).where(*where)
                                .order_by(PipelineItem.created_at.desc(), PipelineItem.id)
                                .offset(max(_int(body.get("From")), 0))
                                .limit(min(max(_int(body.get("Limit")) or 30, 1), 200)))).scalars()
        return {"List": [_deal_row(i) for i in rows], "TotalCount": total, "TotalPrice": int(price)}
    return await _serve(request, fn)


def _deal_row(i: PipelineItem) -> dict:
    return {"Id": str(i.id), "Code": i.number, "Title": i.title, "Price": i.amount,
            "Status": STATUS_OUT.get(i.status, "Pending"), "RegisterTime": _iso(i.created_at),
            "LabelIds": [str(t) for t in i.tags or []], "PipelineStageId": str(i.stage_id),
            "PersonId": str(i.person_id) if i.person_id else None}


@router.post("/deal/getdealdetail")
async def deal_detail(request: Request):
    async def fn(s, body):
        i = await s.get(PipelineItem, _uuid(body.get("Id"))) if _uuid(body.get("Id")) else None
        if i is None or i.tenant_id != current_tenant_id():
            raise ApiError("معامله پیدا نشد")
        person = await s.get(Person, i.person_id) if i.person_id else None
        owner = await s.get(User, i.owner_id) if i.owner_id else None
        return {**_deal_row(i), "Person": {"DisplayName": person.display_name} if person else None, "Company": None,
                "Owner": {"DisplayName": owner.full_name} if owner else None}
    return await _serve(request, fn)


@router.post("/activity/save")
async def activity_save(request: Request):
    async def fn(s, body):
        new_id = await add_activity(s, body.get("Activity") or {}, bool(body.get("SetDone")))
        return {"Id": str(new_id)}
    return await _serve(request, fn)


@router.post("/activity/AttachFilesToActivity")
async def attach(request: Request):
    form = await request.form()
    files = []
    for upload in form.getlist("uploads"):
        data = await upload.read()
        files.append((upload.filename or "photo", upload.content_type, data))

    async def fn(s, body):
        if _uuid(body.get("activityId")) == SKIPPED_ACTIVITY:
            return []
        a = await s.get(Activity, _uuid(body.get("activityId"))) if _uuid(body.get("activityId")) else None
        if a is None:
            raise ApiError("فعالیت پیدا نشد")
        out = []
        for name, mime, data in files:
            if len(data) > MAX_UPLOAD:
                raise ApiError("فایل بزرگ‌تر از ۱۰ مگابایت است")
            att = Attachment(target_type="activity", target_id=a.id, name=name[:300], size=len(data), mime=mime,
                             file_key=f"attachments/{current_tenant_id()}/{uuid.uuid4()}")
            storage().put(att.file_key, data)
            s.add(att)
            out.append({"Name": att.name, "Size": att.size, "Type": mime, "Key": att.file_key})
        return out
    return await _serve(request, fn, body={"activityId": form.get("activityId")})
