"""Didar-compatible facade (SPEC 10.5). The existing Order Sync service switches to the CRM by changing only base URL + key.

Response envelope mimics Didar: {"Response": ..., "ErrorCode": 0, "Message": null, "IsSuccess": true}.
The exact shapes MUST be confirmed with real request/response samples from the Order Sync service (contract tests replay them)."""
import hashlib
import re
import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.modules.sync.models import CompatLog, CompatToken
from app.shared.search import normalize_phone

router = APIRouter(prefix="/didar-compat", tags=["didar-compat"])
SYNC_KEY = re.compile(r"[a-z_]+:\d+")


def ok(resp):
    return {"Response": resp, "ErrorCode": 0, "Message": None, "IsSuccess": True}


def err(code: int, msg: str, status=400):
    return JSONResponse({"Response": None, "ErrorCode": code, "Message": msg, "IsSuccess": False}, status_code=status)


def _redact(v):
    if isinstance(v, dict):
        return {k: ("***" if k.lower() in ("apikey", "password", "token") else _redact(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_redact(x) for x in v[:50]]
    return v


def hash_token(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _get(d: dict, *keys, default=None):
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return default


def _person_out(p, phones):
    return {"Id": str(p.id), "FirstName": p.first_name, "LastName": p.last_name, "DisplayName": p.display_name,
            "MobilePhone": phones[0] if phones else None, "Code": p.auto_code, "Email": None}


def _item_out(it):
    return {"Id": str(it.id), "Code": it.number, "Title": it.title, "Description": it.description, "PersonId": str(it.person_id) if it.person_id else None,
            "Status": it.status.capitalize(), "Price": it.amount, "RegisterTime": it.created_at.isoformat() if it.created_at else None}


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


async def _run(request: Request, name: str, fn):
    """Auth with the compat token, run in one transaction, log the call (without secrets)."""
    set_tenant(get_settings().default_tenant_id)
    key = request.query_params.get("apikey") or request.headers.get("apikey") or (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    body = await _body(request)
    async with sessionmaker()() as s:
        status, out = 200, None
        tok = (await s.execute(select(CompatToken).where(CompatToken.token_hash == hash_token(key), CompatToken.active.is_(True)))).scalar_one_or_none() if key else None
        if tok is None:
            status, out = 401, {"Response": None, "ErrorCode": 401, "Message": "کلید نامعتبر است", "IsSuccess": False}
        else:
            tok.last_used_at = utcnow()
            set_actor(Actor(type="api", name=f"didar-compat:{tok.name}"))
            try:
                out = ok(await fn(s, body, dict(request.query_params)))
            except Exception as e:                       # noqa: BLE001
                await s.rollback()
                status, out = 400, {"Response": None, "ErrorCode": 400, "Message": str(e)[:300], "IsSuccess": False}
                set_tenant(get_settings().default_tenant_id)
        s.add(CompatLog(method=request.method, path=name, status=status, request=_redact(body), response=_redact(out) if out else None))
        await s.commit()
    return JSONResponse(out, status_code=status)


# ---------------------------------------------------------------- contact

async def _find_person_ids(s, *, mobile=None, name=None, code=None) -> list:
    from app.modules.people.models import ContactPhone, Person
    q = select(Person).where(Person.deleted_at.is_(None))
    if mobile:
        q = q.join(ContactPhone, (ContactPhone.owner_id == Person.id) & (ContactPhone.owner_type == "person")).where(ContactPhone.number_norm == normalize_phone(mobile))
    if name:
        q = q.where(Person.display_name.ilike(f"%{name}%"))
    if code:
        q = q.where(Person.auto_code == int(code))
    return list((await s.execute(q.limit(50))).scalars().unique())


async def _phones(s, pid) -> list[str]:
    from app.modules.people.models import ContactPhone
    return list((await s.execute(select(ContactPhone.number_norm).where(ContactPhone.owner_id == pid).order_by(ContactPhone.is_primary.desc()))).scalars())


@router.post("/api/contact/save")
async def contact_save(request: Request):
    async def fn(s, b, q):
        from app.modules.people import service as ps
        from app.modules.people.models import Person
        c = b.get("Contact") or b
        mobile = _get(c, "MobilePhone", "Mobile", "Phone")
        first, last = _get(c, "FirstName"), _get(c, "LastName")
        pid = _get(c, "Id")
        if pid:
            try:
                p = await s.get(Person, uuid.UUID(str(pid)))
            except ValueError:
                p = None
            if p is not None:
                for k, v in (("first_name", first), ("last_name", last)):
                    if v:
                        setattr(p, k, v)
                await s.flush()
                return {"Id": str(p.id)}
        p, created, _ = await ps.create_person(s, first_name=first, last_name=last, source="api",
                                               phones=[ps.PhoneIn(mobile, "mobile", True, False)] if mobile else [],
                                               emails=[c["Email"]] if c.get("Email") else [])
        return {"Id": str(p.id)}
    return await _run(request, "contact/save", fn)


@router.post("/api/contact/search")
async def contact_search(request: Request):
    async def fn(s, b, q):
        c = b.get("Criteria") or b
        ps_ = await _find_person_ids(s, mobile=_get(c, "MobilePhone", "Mobile", "Phone"), name=_get(c, "Name", "Keyword"), code=_get(c, "Code"))
        return {"List": [_person_out(p, await _phones(s, p.id)) for p in ps_], "TotalCount": len(ps_)}
    return await _run(request, "contact/search", fn)


# ---------------------------------------------------------------- deal

async def _default_stage(s):
    from app.modules.pipelines import service as pv
    from app.modules.pipelines.models import Pipeline
    pl = (await s.execute(select(Pipeline).where(Pipeline.name == "سفارشات", Pipeline.kind == "deal"))).scalars().first()
    if pl is None:
        raise ValueError("قیف «سفارشات» پیدا نشد")
    return pl, await pv.first_stage(s, pl.id)


async def _product_line(s, p: dict) -> dict:
    from app.modules.billing.models import Product
    prod = None
    code = _get(p, "ProductCode", "Code", "Sku")
    pid = _get(p, "ProductId")
    if pid:
        try:
            prod = await s.get(Product, uuid.UUID(str(pid)))
        except ValueError:
            prod = None
    if prod is None and code:
        prod = (await s.execute(select(Product).where(or_(Product.code == str(code), Product.sku == str(code))).limit(1))).scalar_one_or_none()
    title = _get(p, "Title", "ProductTitle", "Name") or (prod.title if prod else None)
    if not title:
        raise ValueError("عنوان محصول مشخص نیست")
    return {"product_id": prod.id if prod else None, "title": title, "qty": float(_get(p, "Quantity", "Count", default=1)),
            "unit_price": int(float(_get(p, "UnitPrice", "Price", default=0)))}


@router.post("/api/deal/saveV2")
async def deal_save(request: Request):
    async def fn(s, b, q):
        from app.modules.pipelines import service as pv
        from app.modules.pipelines.models import PipelineItem
        d = b.get("Deal") or b
        desc = _get(d, "Description", "Note", default="") or ""
        m = SYNC_KEY.search(desc)
        ext = m.group(0) if m else None
        lines = [await _product_line(s, p) for p in (_get(d, "Products", "Items", default=[]) or [])]
        person_id = None
        if _get(d, "PersonId", "ContactId"):
            person_id = uuid.UUID(str(_get(d, "PersonId", "ContactId")))
        did = _get(d, "Id")
        item = None
        if did:
            try:
                item = await s.get(PipelineItem, uuid.UUID(str(did)))
            except ValueError:
                item = None
        if item is None and ext:
            item = (await s.execute(select(PipelineItem).where(PipelineItem.external_ref == ext))).scalar_one_or_none()
        if item is not None:
            changes = {k: v for k, v in (("title", _get(d, "Title")), ("description", desc or None), ("person_id", person_id)) if v}
            if changes:
                await pv.update_item(s, item, changes, user=None)
            if lines:
                await pv.set_lines(s, item, lines)
            return {"Id": str(item.id), "Code": item.number, "Created": False}
        pl, st = await _default_stage(s)
        if _get(d, "StageId"):
            try:
                st = await pv.stage_of(s, uuid.UUID(str(d["StageId"])))
            except ValueError:
                pass
        item, created = await pv.create_item(s, kind="deal", title=_get(d, "Title", default="سفارش") , pipeline_id=st.pipeline_id, stage_id=st.id,
                                             user=None, external_ref=ext, person_id=person_id, lines=lines or None,
                                             amount=int(float(d["Price"])) if d.get("Price") else None, description=desc or None)
        return {"Id": str(item.id), "Code": item.number, "Created": created}
    return await _run(request, "deal/saveV2", fn)


@router.post("/api/deal/search")
async def deal_search(request: Request):
    async def fn(s, b, q):
        from app.modules.pipelines.models import PipelineItem
        c = b.get("Criteria") or b
        stmt = select(PipelineItem).where(PipelineItem.kind == "deal", PipelineItem.deleted_at.is_(None))
        desc = _get(c, "Description", "Keyword", "Search")
        if desc:
            stmt = stmt.where(or_(PipelineItem.description.ilike(f"%{desc}%"), PipelineItem.external_ref == desc))
        if _get(c, "PersonId", "ContactId"):
            stmt = stmt.where(PipelineItem.person_id == uuid.UUID(str(_get(c, "PersonId", "ContactId"))))
        rows = list((await s.execute(stmt.order_by(PipelineItem.created_at.desc()).limit(50))).scalars())
        return {"List": [_item_out(i) for i in rows], "TotalCount": len(rows)}
    return await _run(request, "deal/search", fn)


# ---------------------------------------------------------------- activity and product

@router.post("/api/activity/save")
async def activity_save(request: Request):
    async def fn(s, b, q):
        from app.modules.activities import service as av
        from app.modules.activities.models import ActivityType
        from app.modules.identity.models import User
        a = b.get("Activity") or b
        t = None
        if _get(a, "ActivityTypeName", "TypeName"):
            t = (await s.execute(select(ActivityType).where(ActivityType.name == _get(a, "ActivityTypeName", "TypeName")))).scalars().first()
        t = t or (await s.execute(select(ActivityType).order_by(ActivityType.order if hasattr(ActivityType, "order") else ActivityType.name))).scalars().first()
        owner = (await s.execute(select(User).where(User.is_active.is_(True)).order_by(User.created_at).limit(1))).scalar_one()
        due = _get(a, "DueDate", "Date")
        day = datetime.fromisoformat(str(due).replace("Z", "+00:00")).date() if due else date.today()
        item_id = None
        if _get(a, "DealId"):
            item_id = uuid.UUID(str(a["DealId"]))
        person_id = uuid.UUID(str(a["PersonId"])) if _get(a, "PersonId", "ContactId") else None
        act = await av.create_activity(s, user=None, type_id=t.id, due_date=day, title=_get(a, "Title", "Note"), owner_id=owner.id,
                                       item_id=item_id, person_id=person_id, source="api")
        return {"Id": str(act.id)}
    return await _run(request, "activity/save", fn)


@router.post("/api/product/search")
async def product_search(request: Request):
    async def fn(s, b, q):
        from app.modules.billing.models import Product
        c = b.get("Criteria") or b
        kw = _get(c, "Keyword", "Title", "Name", "Code")
        stmt = select(Product)
        if kw:
            stmt = stmt.where(or_(Product.title.ilike(f"%{kw}%"), Product.code == str(kw), Product.sku == str(kw)))
        rows = list((await s.execute(stmt.limit(50))).scalars())
        return {"List": [{"Id": str(p.id), "Code": p.code, "Title": p.title, "UnitPrice": p.price} for p in rows], "TotalCount": len(rows)}
    return await _run(request, "product/search", fn)


@router.post("/api/product/save")
async def product_save(request: Request):
    async def fn(s, b, q):
        from app.modules.billing import service as bsv
        from app.modules.billing.models import Product
        p = b.get("Product") or b
        code = str(_get(p, "Code", "ProductCode", default=""))
        ex = (await s.execute(select(Product).where(Product.code == code))).scalar_one_or_none() if code else None
        data = {"code": code, "title": _get(p, "Title", "Name"), "price": int(float(_get(p, "UnitPrice", "Price", default=0)))}
        if ex is not None:
            ex.title, ex.price = data["title"] or ex.title, data["price"]
            return {"Id": str(ex.id)}
        return {"Id": str((await bsv.create_product(s, data, user=None)).id)}
    return await _run(request, "product/save", fn)
