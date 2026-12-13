"""Module 12.7 — the public REST API (`/api/v1/open/*`): bearer tokens with per-module read/write scopes, per-token rate limit,
cursor pagination, `?filter=` (Module 2 JSON), `?expand=`, `Idempotency-Key` on POST. It acts as the token's user, so visibility
and permissions of that user apply exactly as in the web app."""
import base64
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.base import utcnow
from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.core.deps import client_ip
from app.core.visibility import can, visible
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.integrations import service as svc
from app.modules.integrations.models import ApiToken
from app.shared import filter_engine as fe

router = APIRouter(prefix="/open", tags=["open-api"])
MAX_PAGE = 200


def err(status: int, code: str, message: str, **extra):
    return HTTPException(status, detail={"code": code, "message": message, **extra})


@dataclass
class Ctx:
    token: ApiToken
    user: User
    session: AsyncSession


async def _session():
    async with sessionmaker()() as s:
        yield s


def scoped(resource: str, mode: str):
    """Dependency: authenticates the token, applies the rate limit, checks the scope and sets tenant/actor."""
    async def dep(request: Request, session: AsyncSession = Depends(_session)) -> Ctx:
        h = request.headers.get("authorization", "")
        raw = h[7:].strip() if h.lower().startswith("bearer ") else ""
        tok = await svc.find_token(session, raw)
        if tok is None:
            raise err(401, "bad_token", "توکن نامعتبر یا منقضی است")
        wait = svc.rate_check(tok.id, tok.rate_limit_per_min)
        if wait:
            e = err(429, "rate_limited", "تعداد درخواست‌ها از سقف مجاز گذشت", retry_after=wait)
            e.headers = {"Retry-After": str(wait)}
            raise e
        need = f"{resource}:{mode}"
        if need not in (tok.scopes or []):
            raise err(403, "scope", f"این توکن دسترسی «{need}» ندارد", required=need)
        set_tenant(tok.tenant_id)
        user = (await session.execute(select(User).options(joinedload(User.role), joinedload(User.visibility_group)).where(User.id == tok.user_id))).scalar_one_or_none()
        if user is None or not user.is_active:
            raise err(401, "inactive", "کاربر عامل این توکن غیرفعال است")
        set_actor(Actor(type="api", id=user.id, name=f"API: {tok.name}", ip=client_ip(request)))
        tok.last_used_at = utcnow()
        return Ctx(tok, user, session)
    return dep


# ------------------------------------------------------------------ cursor pagination

def enc_cursor(ts: datetime, id_) -> str:
    return base64.urlsafe_b64encode(json.dumps([ts.isoformat(), str(id_)]).encode()).decode()


def dec_cursor(c: str):
    try:
        ts, id_ = json.loads(base64.urlsafe_b64decode(c.encode()))
        return datetime.fromisoformat(ts), uuid.UUID(id_)
    except Exception:  # noqa: BLE001
        raise err(422, "bad_cursor", "مقدار cursor نامعتبر است")


async def paginate(ctx: Ctx, stmt, model, request: Request, serialize, filter_entity: str | None = None, ts_col=None):
    q = request.query_params
    limit = min(max(int(q.get("limit", 50) or 50), 1), MAX_PAGE)
    if q.get("filter"):
        if filter_entity is None:
            raise err(422, "no_filter", "این منبع فیلتر نمی‌پذیرد")
        try:
            node = json.loads(q["filter"])
            stmt = fe.apply_filter(stmt, node, filter_entity, ctx.user)
        except (ValueError, fe.FilterError) as e:
            raise err(422, "bad_filter", f"فیلتر نامعتبر است: {e}")
    ts = ts_col if ts_col is not None else model.created_at
    if q.get("cursor"):
        t, i = dec_cursor(q["cursor"])
        stmt = stmt.where(tuple_(ts, model.id) < tuple_(t, i))
    rows = (await ctx.session.execute(stmt.order_by(ts.desc(), model.id.desc()).limit(limit + 1))).scalars().unique().all()
    more = len(rows) > limit
    rows = rows[:limit]
    expand = {x for x in (q.get("expand") or "").split(",") if x}
    data = await serialize(ctx, rows, expand)
    nxt = enc_cursor(getattr(rows[-1], ts.key), rows[-1].id) if more and rows else None
    return {"data": jsonable_encoder(data), "next_cursor": nxt, "has_more": more}


# ------------------------------------------------------------------ serializers

async def _names(ctx, model, ids, attr):
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {r.id: r for r in (await ctx.session.execute(select(model).where(model.id.in_(ids)))).scalars()}


async def _expand(ctx, rows, out, expand: set):
    from app.modules.people.models import Company, Person
    from app.modules.pipelines.models import Pipeline, Stage
    if "owner" in expand:
        m = await _names(ctx, User, [getattr(r, "owner_id", None) for r in rows], "owner_id")
        for r, o in zip(rows, out):
            u = m.get(getattr(r, "owner_id", None))
            o["owner"] = {"id": u.id, "full_name": u.full_name} if u else None
    if "person" in expand:
        m = await _names(ctx, Person, [getattr(r, "person_id", None) for r in rows], "person_id")
        for r, o in zip(rows, out):
            p = m.get(getattr(r, "person_id", None))
            o["person"] = {"id": p.id, "display_name": p.display_name} if p else None
    if "company" in expand:
        m = await _names(ctx, Company, [getattr(r, "company_id", None) for r in rows], "company_id")
        for r, o in zip(rows, out):
            c = m.get(getattr(r, "company_id", None))
            o["company"] = {"id": c.id, "name": c.name} if c else None
    if "stage" in expand:
        m = await _names(ctx, Stage, [getattr(r, "stage_id", None) for r in rows], "stage_id")
        for r, o in zip(rows, out):
            s = m.get(getattr(r, "stage_id", None))
            o["stage"] = {"id": s.id, "name": s.name} if s else None
    if "pipeline" in expand:
        m = await _names(ctx, Pipeline, [getattr(r, "pipeline_id", None) for r in rows], "pipeline_id")
        for r, o in zip(rows, out):
            p = m.get(getattr(r, "pipeline_id", None))
            o["pipeline"] = {"id": p.id, "name": p.name} if p else None
    return out


async def ser_people(ctx, rows, expand):
    from app.modules.people.models import ContactPhone
    phones: dict = {}
    for ph in (await ctx.session.execute(select(ContactPhone).where(ContactPhone.owner_type == "person", ContactPhone.owner_id.in_([r.id for r in rows])))).scalars():
        phones.setdefault(ph.owner_id, []).append({"number": ph.number_norm, "kind": ph.kind, "primary": ph.is_primary})
    out = [{"id": r.id, "code": r.auto_code, "first_name": r.first_name, "last_name": r.last_name, "display_name": r.display_name, "phones": phones.get(r.id, []),
            "owner_id": r.owner_id, "birthday": r.birthday, "vip": r.vip, "custom": r.custom, "created_at": r.created_at, "updated_at": r.updated_at} for r in rows]
    return await _expand(ctx, rows, out, expand)


async def ser_companies(ctx, rows, expand):
    out = [{"id": r.id, "code": r.auto_code, "name": r.name, "industry": r.industry, "owner_id": r.owner_id, "custom": r.custom, "created_at": r.created_at} for r in rows]
    return await _expand(ctx, rows, out, expand)


async def ser_items(ctx, rows, expand):
    out = []
    for r in rows:
        see = r.owner_id == ctx.user.id or can(ctx.user, "deals.see_others_amount")
        out.append({"id": r.id, "number": r.number, "kind": r.kind, "title": r.title, "pipeline_id": r.pipeline_id, "stage_id": r.stage_id, "status": r.status,
                    "owner_id": r.owner_id, "person_id": r.person_id, "company_id": r.company_id, "amount": r.amount if see else None,
                    "expected_close_date": r.expected_close_date, "external_ref": r.external_ref, "created_at": r.created_at, "won_at": r.won_at, "lost_at": r.lost_at})
    return await _expand(ctx, rows, out, expand)


async def ser_pipelines(ctx, rows, expand):
    from app.modules.pipelines.models import Stage
    st: dict = {}
    for s in (await ctx.session.execute(select(Stage).where(Stage.pipeline_id.in_([r.id for r in rows])).order_by(Stage.order))).scalars():
        st.setdefault(s.pipeline_id, []).append({"id": s.id, "name": s.name, "order": s.order, "probability": s.default_probability, "final": s.is_final})
    return [{"id": r.id, "kind": r.kind, "name": r.name, "archived": r.archived, "stages": st.get(r.id, [])} for r in rows]


async def ser_activities(ctx, rows, expand):
    out = [{"id": r.id, "type_id": r.type_id, "title": r.title, "due_at": r.due_at, "done": r.done, "done_at": r.done_at, "result": r.result, "owner_id": r.owner_id,
            "person_id": r.person_id, "company_id": r.company_id, "item_id": r.item_id, "created_at": r.created_at} for r in rows]
    return await _expand(ctx, rows, out, expand)


async def ser_notes(ctx, rows, expand):
    return [{"id": r.id, "body": r.body, "author_id": r.author_id, "person_id": r.person_id, "company_id": r.company_id, "item_id": r.item_id, "created_at": r.created_at} for r in rows]


async def ser_products(ctx, rows, expand):
    return [{"id": r.id, "code": r.code, "sku": r.sku, "title": r.title, "price": r.price, "unit": r.unit, "active": r.active, "tax_percent": r.tax_percent,
             "group_id": r.group_id, "created_at": r.created_at} for r in rows]


async def ser_invoices(ctx, rows, expand):
    out = [{"id": r.id, "number": r.number, "status": r.status, "item_id": r.item_id, "person_id": r.person_id, "company_id": r.company_id, "issue_date": r.issue_date,
            "total": r.total, "paid_total": r.paid_total, "currency": r.currency, "created_at": r.created_at} for r in rows]
    return await _expand(ctx, rows, out, expand)


async def ser_payments(ctx, rows, expand):
    return [{"id": r.id, "item_id": r.item_id, "invoice_id": r.invoice_id, "amount": r.amount, "status": r.status, "due_date": r.due_date, "paid_at": r.paid_at,
             "method": r.method, "reference": r.reference, "created_at": r.created_at} for r in rows]


async def ser_sms(ctx, rows, expand):
    return [{"id": r.id, "direction": r.direction, "number": r.number, "body": r.body, "status": r.status, "kind": r.kind, "person_id": r.person_id,
             "sent_at": r.sent_at, "created_at": r.created_at} for r in rows]


async def ser_users(ctx, rows, expand):
    return [{"id": r.id, "full_name": r.full_name, "role": r.role.name if r.role else None, "active": r.is_active} for r in rows]


async def ser_cfields(ctx, rows, expand):
    return [{"id": r.id, "entity": r.entity, "key": r.key, "label": r.label, "type": r.type, "options": r.options, "required": r.required} for r in rows]


async def ser_forms(ctx, rows, expand):
    return [{"id": r.id, "name": r.name, "fields": r.fields, "active": r.active, "target": r.target, "created_at": r.created_at} for r in rows]


def _models():
    from app.modules.activities.models import Activity, Note
    from app.modules.billing.models import Invoice, Payment, Product
    from app.modules.forms.models import WebForm
    from app.modules.people.models import Company, Person
    from app.modules.pipelines.models import Pipeline, PipelineItem
    from app.modules.sms.models import SmsMessage
    from app.shared.models import CustomFieldDef
    return {"people": Person, "companies": Company, "items": PipelineItem, "pipelines": Pipeline, "activities": Activity, "notes": Note, "products": Product,
            "invoices": Invoice, "payments": Payment, "sms": SmsMessage, "users": User, "custom_fields": CustomFieldDef, "forms": WebForm}


def _alive(stmt, M):
    return stmt.where(M.deleted_at.is_(None)) if hasattr(M, "deleted_at") else stmt


async def _list(ctx: Ctx, request: Request, key: str, serialize, entity: str | None = None, base=None, vis: str | None = None):
    M = _models()[key]
    stmt = base if base is not None else _alive(select(M), M)
    if vis:
        stmt = visible(stmt, ctx.user, vis, M)
    return await paginate(ctx, stmt, M, request, serialize, entity)


# ------------------------------------------------------------------ read endpoints

@router.get("/people")
async def people(request: Request, ctx: Ctx = Depends(scoped("people", "read"))):
    return await _list(ctx, request, "people", ser_people, "person", vis="person")


@router.get("/companies")
async def companies(request: Request, ctx: Ctx = Depends(scoped("companies", "read"))):
    return await _list(ctx, request, "companies", ser_companies, "company", vis="company")


def _items(kind: str):
    M = _models()["items"]
    return _alive(select(M).where(M.kind == kind), M)


@router.get("/deals")
async def deals(request: Request, ctx: Ctx = Depends(scoped("deals", "read"))):
    M = _models()["items"]
    return await paginate(ctx, visible(_items("deal"), ctx.user, "deal", M), M, request, ser_items, "deal")


@router.get("/cases")
async def cases(request: Request, ctx: Ctx = Depends(scoped("cases", "read"))):
    M = _models()["items"]
    return await paginate(ctx, visible(_items("case"), ctx.user, "case", M), M, request, ser_items, "case")


@router.get("/pipelines")
async def pipelines(request: Request, ctx: Ctx = Depends(scoped("pipelines", "read"))):
    return await _list(ctx, request, "pipelines", ser_pipelines)


@router.get("/activities")
async def activities(request: Request, ctx: Ctx = Depends(scoped("activities", "read"))):
    M = _models()["activities"]
    stmt = _alive(select(M), M)
    if not (ctx.user.role.is_owner or can(ctx.user, "visibility.see_all")):
        stmt = stmt.where(M.owner_id == ctx.user.id)
    return await paginate(ctx, stmt, M, request, ser_activities, "activity")


@router.get("/notes")
async def notes(request: Request, ctx: Ctx = Depends(scoped("notes", "read"))):
    from app.modules.people.models import Person
    M, I, P = _models()["notes"], _models()["items"], _models()["people"]
    stmt = _alive(select(M), M)
    if not (ctx.user.role.is_owner or can(ctx.user, "visibility.see_all")):
        vi = visible(select(I.id), ctx.user, "deal", I).where(I.kind == "deal").union(visible(select(I.id), ctx.user, "case", I).where(I.kind == "case"))
        vp = visible(select(P.id), ctx.user, "person", P)
        stmt = stmt.where(or_(M.item_id.in_(vi), and_(M.item_id.is_(None), M.person_id.in_(vp)), M.author_id == ctx.user.id))
    return await paginate(ctx, stmt, M, request, ser_notes)


@router.get("/products")
async def products(request: Request, ctx: Ctx = Depends(scoped("products", "read"))):
    return await _list(ctx, request, "products", ser_products)


@router.get("/invoices")
async def invoices(request: Request, ctx: Ctx = Depends(scoped("invoices", "read"))):
    M = _models()["invoices"]
    stmt = select(M)
    if not (ctx.user.role.is_owner or can(ctx.user, "visibility.see_all")):
        stmt = stmt.where(M.owner_id == ctx.user.id)
    return await paginate(ctx, stmt, M, request, ser_invoices)


@router.get("/payments")
async def payments(request: Request, ctx: Ctx = Depends(scoped("payments", "read"))):
    M = _models()["payments"]
    stmt = select(M)
    if not (ctx.user.role.is_owner or can(ctx.user, "visibility.see_all")):
        stmt = stmt.where(M.owner_id == ctx.user.id)
    return await paginate(ctx, stmt, M, request, ser_payments)


@router.get("/sms")
async def sms_list(request: Request, ctx: Ctx = Depends(scoped("sms", "read"))):
    if not can(ctx.user, "sms.panel"):
        raise err(403, "forbidden", "کاربر عامل این توکن به پنل پیامک دسترسی ندارد")
    return await _list(ctx, request, "sms", ser_sms)


@router.get("/users")
async def users(request: Request, ctx: Ctx = Depends(scoped("users", "read"))):
    return await _list(ctx, request, "users", ser_users, base=select(User).options(joinedload(User.role)))


@router.get("/custom-fields")
async def custom_fields(request: Request, ctx: Ctx = Depends(scoped("custom_fields", "read"))):
    M = _models()["custom_fields"]
    return await paginate(ctx, select(M), M, request, ser_cfields, ts_col=M.order)


@router.get("/forms")
async def forms(request: Request, ctx: Ctx = Depends(scoped("forms", "read"))):
    if not can(ctx.user, "forms.manage"):
        raise err(403, "forbidden", "کاربر عامل این توکن به فرم‌ها دسترسی ندارد")
    return await _list(ctx, request, "forms", ser_forms)


@router.get("/tickets")
async def tickets(request: Request, ctx: Ctx = Depends(scoped("tickets", "read"))):
    from app.modules.tickets.models import TicketMeta
    I = _models()["items"]
    stmt = visible(_items("case").join(TicketMeta, TicketMeta.item_id == I.id), ctx.user, "case", I)

    async def ser(c, rows, expand):
        metas = {m.item_id: m for m in (await c.session.execute(select(TicketMeta).where(TicketMeta.item_id.in_([r.id for r in rows])))).scalars()}
        out = [{"id": r.id, "number": r.number, "title": r.title, "person_id": r.person_id, "owner_id": r.owner_id, "status": metas[r.id].status,
                "category": metas[r.id].category, "priority": metas[r.id].priority, "channel": metas[r.id].channel, "created_at": metas[r.id].created_at,
                "first_response_due": metas[r.id].first_response_due, "resolution_due": metas[r.id].resolution_due} for r in rows]
        return await _expand(c, rows, out, expand)
    return await paginate(ctx, stmt, I, request, ser, "case")


# ------------------------------------------------------------------ writes (all honour Idempotency-Key)

async def run_write(ctx: Ctx, request: Request, fn, status: int = 201):
    """Wraps a write: idempotency replay, error mapping, commit. fn(ctx) -> JSON-able dict."""
    key = request.headers.get("idempotency-key")
    row = None
    try:
        if key:
            state = await svc.idempotent_begin(ctx.session, ctx.token, key, request.method, request.url.path, await request.body())
            if state[0] == "replay":
                await ctx.session.commit()
                return JSONResponse(state[2], status_code=state[1], headers={"Idempotent-Replayed": "true"})
            row = state[1]
        data = jsonable_encoder(await fn(ctx))
    except Conflict as e:
        await ctx.session.rollback()
        raise err(409, "conflict", str(e))
    except HTTPException:
        await ctx.session.rollback()
        raise
    except Exception as e:  # noqa: BLE001 - domain errors from other modules are Persian messages
        await ctx.session.rollback()
        from app.modules.pipelines.service import Forbidden
        if isinstance(e, Forbidden):
            raise err(403, "forbidden", "کاربر عامل این توکن اجازه‌ی این کار را ندارد")
        if e.__class__.__name__ in ("Validation", "NeedsConfirmation", "StaleVersion", "DuplicateFound", "Skip"):
            raise err(422, "invalid", str(e) or "درخواست نامعتبر است")
        raise
    if row is not None:
        row.status_code, row.response = status, data
    await ctx.session.commit()
    return JSONResponse(data, status_code=status)


class PersonIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    mobile: str | None = None
    email: str | None = None
    city: str | None = None
    birthday: date | None = None
    custom: dict = {}
    source_id: uuid.UUID | None = None


@router.post("/people")
async def create_person(body: PersonIn, request: Request, ctx: Ctx = Depends(scoped("people", "write"))):
    from app.modules.people import service as ps

    async def fn(c):
        if not (body.mobile or body.email or body.first_name or body.last_name):
            raise Conflict("دست‌کم نام یا شماره موبایل یا ایمیل لازم است")
        extra = {"custom": body.custom} if body.custom else {}
        if body.birthday:
            extra["birthday"] = body.birthday
        p, created, _ = await ps.create_person(c.session, first_name=body.first_name, last_name=body.last_name,
                                               phones=[ps.PhoneIn(body.mobile, "mobile", True, False)] if body.mobile else [], emails=[body.email] if body.email else [],
                                               addresses=[ps.AddressIn(city=body.city, is_default=True)] if body.city else [], owner_id=c.user.id, created_by=c.user.id,
                                               source="api", source_id=body.source_id, **extra)
        return {"id": p.id, "created": created, "display_name": p.display_name}
    return await run_write(ctx, request, fn)


class CompanyIn(BaseModel):
    name: str = Field(min_length=1)
    phone: str | None = None
    email: str | None = None
    industry: str | None = None


@router.post("/companies")
async def create_company(body: CompanyIn, request: Request, ctx: Ctx = Depends(scoped("companies", "write"))):
    from app.modules.people import service as ps

    async def fn(c):
        co, created, _ = await ps.create_company(c.session, name=body.name, phones=[ps.PhoneIn(body.phone, "work", True, False)] if body.phone else [],
                                                 emails=[body.email] if body.email else [], owner_id=c.user.id, created_by=c.user.id, source="api", industry=body.industry)
        return {"id": co.id, "created": created}
    return await run_write(ctx, request, fn)


class ItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    pipeline_id: uuid.UUID
    stage_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    amount: int | None = Field(default=None, ge=0)
    external_ref: str | None = Field(default=None, max_length=150)
    description: str | None = None


async def _create_item(ctx, request, kind, body: ItemIn):
    from app.modules.pipelines import service as ps

    async def fn(c):
        it, created = await ps.create_item(c.session, kind=kind, title=body.title, pipeline_id=body.pipeline_id, stage_id=body.stage_id, user=c.user, person_id=body.person_id,
                                           company_id=body.company_id, amount=body.amount, external_ref=body.external_ref, description=body.description)
        return {"id": it.id, "number": it.number, "created": created}
    return await run_write(ctx, request, fn)


@router.post("/deals")
async def create_deal(body: ItemIn, request: Request, ctx: Ctx = Depends(scoped("deals", "write"))):
    return await _create_item(ctx, request, "deal", body)


@router.post("/cases")
async def create_case(body: ItemIn, request: Request, ctx: Ctx = Depends(scoped("cases", "write"))):
    return await _create_item(ctx, request, "case", body)


class ActivityIn(BaseModel):
    type_id: uuid.UUID
    title: str = Field(min_length=1, max_length=300)
    due_date: date
    person_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    description: str | None = None


@router.post("/activities")
async def create_activity(body: ActivityIn, request: Request, ctx: Ctx = Depends(scoped("activities", "write"))):
    from app.modules.activities import service as acts

    async def fn(c):
        links = {k: v for k, v in {"person_id": body.person_id, "item_id": body.item_id}.items() if v}
        a = await acts.create_activity(c.session, user=c.user, type_id=body.type_id, due_date=body.due_date, title=body.title, description=body.description, source="api", **links)
        return {"id": a.id}
    return await run_write(ctx, request, fn)


class NoteIn(BaseModel):
    body: str = Field(min_length=1)
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None


@router.post("/notes")
async def create_note(body: NoteIn, request: Request, ctx: Ctx = Depends(scoped("notes", "write"))):
    from app.modules.activities import service as acts

    async def fn(c):
        n = await acts.add_note(c.session, c.user, body.body, person_id=body.person_id, company_id=body.company_id, item_id=body.item_id)
        return {"id": n.id}
    return await run_write(ctx, request, fn)


class PaymentIn(BaseModel):
    item_id: uuid.UUID
    amount: int = Field(gt=0)
    method: str | None = None
    reference: str | None = None
    paid: bool = True


@router.post("/payments")
async def create_payment(body: PaymentIn, request: Request, ctx: Ctx = Depends(scoped("payments", "write"))):
    from app.modules.billing import service as bs

    async def fn(c):
        p = await bs.create_payment(c.session, item_id=body.item_id, amount=body.amount, method=body.method, reference=body.reference, user=c.user, paid_now=body.paid)
        return {"id": p.id, "status": p.status}
    return await run_write(ctx, request, fn)


class SmsIn(BaseModel):
    mobile: str
    text: str = Field(min_length=1, max_length=1000)


@router.post("/sms/send")
async def sms_send(body: SmsIn, request: Request, ctx: Ctx = Depends(scoped("sms", "write"))):
    from app.modules.sms import service as sms

    async def fn(c):
        if not can(c.user, "sms.panel"):
            raise Conflict("کاربر عامل این توکن به پنل پیامک دسترسی ندارد")
        m = await sms.send_text(c.session, body.mobile, body.text, user=c.user, kind="manual")
        if m is None:
            raise Conflict("پیامک در صف قرار نگرفت (خط فعال ندارید یا شماره پیامک نمی‌گیرد)")
        return {"id": m.id, "status": m.status}
    return await run_write(ctx, request, fn)


class TicketIn(BaseModel):
    person_id: uuid.UUID | None = None
    mobile: str | None = None
    subject: str = Field(min_length=1, max_length=250)
    body: str | None = None
    category: str = "other"
    priority: str = "medium"


@router.post("/tickets")
async def create_ticket(body: TicketIn, request: Request, ctx: Ctx = Depends(scoped("tickets", "write"))):
    from app.modules.people import service as ps
    from app.modules.tickets import service as ts

    async def fn(c):
        pid = body.person_id
        if pid is None:
            if not body.mobile:
                raise Conflict("شخص یا شماره موبایل را بدهید")
            p, _, _ = await ps.create_person(c.session, phones=[ps.PhoneIn(body.mobile, "mobile", True, False)], source="api")
            pid = p.id
        it, meta = await ts.create_ticket(c.session, person_id=pid, subject=body.subject, body=body.body, category=body.category, priority=body.priority, channel="staff", user=c.user)
        return {"id": it.id, "number": it.number, "status": meta.status}
    return await run_write(ctx, request, fn)


# ------------------------------------------------------------------ club

async def _member_by_mobile(session, mobile: str):
    from app.modules.club.models import ClubMember
    from app.modules.people.models import ContactPhone
    from app.shared.search import normalize_phone
    n = normalize_phone(mobile)
    ph = (await session.execute(select(ContactPhone).where(ContactPhone.number_norm == n, ContactPhone.owner_type == "person"))).scalars().first()
    m = (await session.execute(select(ClubMember).where(ClubMember.person_id == ph.owner_id))).scalar_one_or_none() if ph else None
    if m is None:
        raise Conflict("عضو باشگاه با این شماره پیدا نشد")
    return m


@router.get("/club/member")
async def club_member(mobile: str, ctx: Ctx = Depends(scoped("club", "read"))):
    try:
        m = await _member_by_mobile(ctx.session, mobile)
    except Conflict as e:
        raise err(404, "not_found", str(e))
    return jsonable_encoder({"member_no": m.member_no, "status": m.status, "tier_id": m.tier_id, "points_available": m.points_available, "points_pending": m.points_pending,
                             "wallet": m.wallet_balance, "referral_code": m.referral_code})


class EarnIn(BaseModel):
    mobile: str
    points: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=1, max_length=200)
    source_id: str = Field(min_length=1, max_length=100)


@router.post("/club/earn")
async def club_earn(body: EarnIn, request: Request, ctx: Ctx = Depends(scoped("club", "write"))):
    from app.modules.club import service as club

    async def fn(c):
        if not can(c.user, "club.adjust_points"):
            raise Conflict("کاربر عامل این توکن اجازه‌ی افزودن امتیاز ندارد")
        m = await _member_by_mobile(c.session, body.mobile)
        pts = await club.award(c.session, m, "api", body.source_id, points=body.points, note=body.reason, created_by=c.user.id)
        return {"booked": pts, "points_available": m.points_available}
    return await run_write(ctx, request, fn, 200)


class RedeemIn(BaseModel):
    mobile: str
    points: int = Field(gt=0)
    kind: str = "wallet"
    order_total: int | None = None


@router.post("/club/redeem")
async def club_redeem(body: RedeemIn, request: Request, ctx: Ctx = Depends(scoped("club", "write"))):
    from app.modules.club import service as club

    async def fn(c):
        m = await _member_by_mobile(c.session, body.mobile)
        out = await club.redeem(c.session, m.id, body.points, body.kind, order_total=body.order_total, staff=True, created_by=c.user.id)
        return out if isinstance(out, dict) else {"ok": True}
    return await run_write(ctx, request, fn, 200)


class CouponCheckIn(BaseModel):
    code: str
    order_total: int = Field(ge=0)
    channel: str = "website"
    mobile: str | None = None


@router.post("/club/coupons/validate")
async def coupon_validate(body: CouponCheckIn, request: Request, ctx: Ctx = Depends(scoped("club", "read"))):
    from app.modules.club import service as club
    try:
        mid = (await _member_by_mobile(ctx.session, body.mobile)).id if body.mobile else None
        return jsonable_encoder(await club.validate_coupon(ctx.session, body.code, order_total=body.order_total, channel=body.channel, member_id=mid))
    except Conflict as e:
        raise err(409, "conflict", str(e))


class CouponUseIn(BaseModel):
    code: str
    order_ref: str = Field(min_length=1, max_length=100)
    discount: int = Field(ge=0)
    channel: str = "website"
    mobile: str | None = None


@router.post("/club/coupons/consume")
async def coupon_consume(body: CouponUseIn, request: Request, ctx: Ctx = Depends(scoped("club", "write"))):
    from app.modules.club import service as club

    async def fn(c):
        mid = (await _member_by_mobile(c.session, body.mobile)).id if body.mobile else None
        r = await club.use_coupon(c.session, body.code, order_ref=body.order_ref, channel=body.channel, discount=body.discount, member_id=mid)
        return {"used": r is not None}
    return await run_write(ctx, request, fn, 200)


@router.get("/ping")
async def ping(ctx: Ctx = Depends(scoped("users", "read"))):
    """Smoke test for integrators: returns who the token acts as and its scopes."""
    return {"ok": True, "acts_as": ctx.user.full_name, "scopes": ctx.token.scopes, "sandbox": ctx.token.sandbox}
