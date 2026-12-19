"""Module 6 API: products and stock, proformas, invoices, payments, billing settings,
financial documents list, public proforma page and mock gateway."""
from datetime import date, datetime, time, timedelta
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import money
from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.deps import current_user, db, require
from app.core.visibility import can
from app.modules.billing import gateway, pdf
from app.modules.billing import service as svc
from app.modules.billing.models import (INVOICE_STATUSES, Invoice, Payment, PAYMENT_METHODS, PAYMENT_STATUSES, Product,
                                        ProductGroup, Quote, QUOTE_STATUSES, StockLevel, StockMove, WAREHOUSES)
from app.modules.billing.registry import visible_docs, visible_payments
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.people.models import Company, Person
from app.modules.pipelines.models import PipelineItem
from app.shared import jalali
from app.shared.search import build_search_text, normalize_fa
from app.shared.storage import storage

router = APIRouter(tags=["billing"])
public = APIRouter(tags=["billing-public"])
PAGE = 50


def _404(what="مورد"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد یا اجازه دیدنش را ندارید"})


# ======================= products =======================

class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: uuid.UUID | None = None
    order: int | None = None


class ProductIn(BaseModel):
    code: str | None = None
    sku: str | None = None
    title: str | None = None
    description: str | None = None
    group_id: uuid.UUID | None = None
    unit: str | None = None
    price: int | None = None
    cost_price: int | None = None
    tax_percent: float | None = None
    active: bool | None = None
    discount_type: str | None = None
    customer_discount_percent: float | None = None
    marketplace_codes: dict | None = None
    club_points_multiplier: float | None = None


async def _stock_map(session, ids) -> dict:
    out: dict = {}
    if not ids:
        return out
    for lv in (await session.execute(select(StockLevel).where(StockLevel.product_id.in_(ids)))).scalars():
        out.setdefault(lv.product_id, {})[lv.warehouse] = {"on_hand": lv.on_hand, "reserved": lv.reserved}
    return out


def _product(p: Product, stock: dict | None = None, user=None) -> dict:
    d = {"id": str(p.id), "code": p.code, "sku": p.sku, "title": p.title, "description": p.description,
         "group_id": str(p.group_id) if p.group_id else None, "unit": p.unit, "price": p.price,
         "tax_percent": float(p.tax_percent), "active": p.active, "discount_type": p.discount_type,
         "customer_discount_percent": float(p.customer_discount_percent), "marketplace_codes": p.marketplace_codes,
         "club_points_multiplier": float(p.club_points_multiplier), "image": p.image,
         "stock": stock or {}}
    if user is None or can(user, "products.manage"):
        d["cost_price"] = p.cost_price
    return d


@router.get("/product-groups")
async def groups(user=Depends(current_user), session: AsyncSession = Depends(db)):
    gs = (await session.execute(select(ProductGroup).order_by(ProductGroup.order, ProductGroup.name))).scalars().all()
    counts = dict((await session.execute(select(Product.group_id, func.count()).where(Product.active.is_(True))
                                         .group_by(Product.group_id))).all())
    total = sum(counts.values())
    return {"total": total, "ungrouped": counts.get(None, 0),
            "groups": [{"id": str(g.id), "name": g.name, "parent_id": str(g.parent_id) if g.parent_id else None,
                        "order": g.order, "count": counts.get(g.id, 0)} for g in gs]}


@router.post("/product-groups", status_code=201)
async def add_group(body: GroupIn, user=Depends(require("products.manage")), session: AsyncSession = Depends(db)):
    n = (await session.execute(select(func.count()).select_from(ProductGroup))).scalar_one()
    g = ProductGroup(name=body.name.strip(), parent_id=body.parent_id, order=body.order if body.order is not None else n)
    session.add(g)
    await session.commit()
    return {"id": str(g.id)}


@router.patch("/product-groups/{gid}")
async def edit_group(gid: uuid.UUID, body: GroupIn, user=Depends(require("products.manage")),
                     session: AsyncSession = Depends(db)):
    g = await session.get(ProductGroup, gid)
    if g is None:
        raise _404("گروه")
    if body.parent_id == g.id:
        raise Conflict("گروه نمی‌تواند زیرمجموعه‌ی خودش باشد")
    g.name, g.parent_id = body.name.strip(), body.parent_id
    if body.order is not None:
        g.order = body.order
    await session.commit()
    return {"ok": True}


@router.delete("/product-groups/{gid}")
async def delete_group(gid: uuid.UUID, user=Depends(require("products.manage")), session: AsyncSession = Depends(db)):
    g = await session.get(ProductGroup, gid)
    if g is None:
        raise _404("گروه")
    used = (await session.execute(select(func.count()).select_from(Product).where(Product.group_id == gid))).scalar_one()
    kids = (await session.execute(select(func.count()).select_from(ProductGroup).where(
        ProductGroup.parent_id == gid))).scalar_one()
    if used or kids:
        raise Conflict("این گروه محصول یا زیرگروه دارد؛ ابتدا آن‌ها را جابه‌جا کنید")
    await session.delete(g)
    await session.commit()
    return {"ok": True}


@router.get("/products")
async def list_products(q: str | None = None, group_id: uuid.UUID | None = None, active: bool | None = None,
                        page: int = 1, size: int = PAGE, user=Depends(current_user),
                        session: AsyncSession = Depends(db)):
    stmt = select(Product)
    if group_id:
        stmt = stmt.where(Product.group_id.in_(await svc._group_ids_below(session, group_id)))
    if active is not None:
        stmt = stmt.where(Product.active.is_(active))
    if q and q.strip():
        t = build_search_text(q)
        stmt = stmt.where(or_(Product.search_text.ilike(f"%{t}%"), Product.code.ilike(f"%{q.strip()}%")))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await session.execute(stmt.order_by(Product.title).offset((page - 1) * size).limit(min(size, 200)))
            ).scalars().all()
    st = await _stock_map(session, [p.id for p in rows])
    gname = dict((await session.execute(select(ProductGroup.id, ProductGroup.name))).all())
    return {"total": total, "page": page, "items": [_product(p, st.get(p.id), user) | {
        "group": gname.get(p.group_id)} for p in rows]}


@router.post("/products", status_code=201)
async def add_product(body: ProductIn, user=Depends(require("products.manage")), session: AsyncSession = Depends(db)):
    p = await svc.create_product(session, body.model_dump(exclude_none=True), user)
    await session.commit()
    return _product(p)


@router.get("/products/{pid}")
async def get_product(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    p = await session.get(Product, pid)
    if p is None:
        raise _404("محصول")
    return _product(p, (await _stock_map(session, [p.id])).get(p.id), user)


@router.patch("/products/{pid}")
async def edit_product(pid: uuid.UUID, body: ProductIn, user=Depends(require("products.manage")),
                       session: AsyncSession = Depends(db)):
    p = await session.get(Product, pid)
    if p is None:
        raise _404("محصول")
    await svc.update_product(session, p, body.model_dump(exclude_unset=True), user)
    await session.commit()
    return _product(p)


@router.delete("/products/{pid}")
async def remove_product(pid: uuid.UUID, user=Depends(require("products.manage")), session: AsyncSession = Depends(db)):
    p = await session.get(Product, pid)
    if p is None:
        raise _404("محصول")
    r = await svc.delete_product(session, p, user)
    await session.commit()
    return {"result": r}


class BulkPrice(BaseModel):
    group_id: uuid.UUID | None = None
    percent: float
    apply: bool = False
    round_to: int = 1


@router.post("/products/bulk-price")
async def bulk_price(body: BulkPrice, user=Depends(require("products.manage")), session: AsyncSession = Depends(db)):
    r = await svc.bulk_price_update(session, group_id=body.group_id, percent=body.percent, apply=body.apply,
                                    user=user, round_to=body.round_to)
    await session.commit()
    return r


class StockIn(BaseModel):
    warehouse: str
    new_on_hand: int = Field(ge=0)
    note: str | None = None


@router.put("/products/{pid}/stock")
async def set_stock(pid: uuid.UUID, body: StockIn, user=Depends(require("products.manage")),
                    session: AsyncSession = Depends(db)):
    if await session.get(Product, pid) is None:
        raise _404("محصول")
    await svc.adjust_stock(session, pid, body.warehouse, new_on_hand=body.new_on_hand, user=user, note=body.note)
    await svc.recompute_reserved(session, [pid])
    await session.commit()
    return (await _stock_map(session, [pid])).get(pid, {})


@router.get("/products/{pid}/stock-moves")
async def stock_moves(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(StockMove).where(StockMove.product_id == pid).order_by(
        StockMove.at.desc()).limit(100))).scalars().all()
    return [{"warehouse": m.warehouse, "qty": m.qty, "reason": m.reason, "ref": m.ref, "at": m.at.isoformat(),
             "note": m.note} for m in rows]


class AvailIn(BaseModel):
    item_id: uuid.UUID | None = None
    lines: list[dict]


@router.post("/products/availability")
async def availability(body: AvailIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    item = await session.get(PipelineItem, body.item_id) if body.item_id else None
    return await svc.availability(session, body.lines, item)


@router.post("/stock/sync")
async def stock_sync(user=Depends(require("sync.manage")), session: AsyncSession = Depends(db)):
    r = await svc.sync_stock(session)
    await session.commit()
    return r


# ======================= settings =======================

def _settings_out(s) -> dict:
    cfg = dict(s.gateway_config or {})
    for k in ("merchant_id", "api_key", "token"):
        if cfg.get(k):
            cfg[k] = "••••" + str(cfg[k])[-3:]            # secrets never leave the server in full
    return {"seller_name": s.seller_name, "economic_code": s.economic_code, "national_id": s.national_id,
            "postal_code": s.postal_code, "province": s.province, "city": s.city, "county": s.county,
            "address": s.address, "phone": s.phone, "fax": s.fax, "has_logo": bool(s.logo_key),
            "has_stamp": bool(s.stamp_key), "default_tax_percent": float(s.default_tax_percent),
            "template_html": s.template_html, "paper": s.paper, "multi_currency": s.multi_currency, "rates": s.rates,
            "display_currency": s.display_currency,
            "discount_threshold": float(s.discount_threshold), "accept_is_won": s.accept_is_won,
            "quote_valid_days": s.quote_valid_days, "default_terms": s.default_terms,
            "reminder_before": s.reminder_before, "reminder_unit": s.reminder_unit,
            "reminder_user_id": str(s.reminder_user_id) if s.reminder_user_id else None,
            "reminder_sms_enabled": s.reminder_sms_enabled,
            "reminder_sms_template_id": str(s.reminder_sms_template_id) if s.reminder_sms_template_id else None,
            "gateway_driver": s.gateway_driver,
            "gateway_config": cfg, "placeholders": pdf.PLACEHOLDERS, "default_template": pdf.DEFAULT_TEMPLATE}


@router.get("/billing/settings")
async def get_billing(user=Depends(current_user), session: AsyncSession = Depends(db)):
    s = await svc.get_billing(session)
    out = _settings_out(s)
    if not can(user, "settings.manage"):
        for k in ("gateway_config", "template_html", "default_template", "rates"):
            out.pop(k, None)
    await session.commit()
    return out


class BillingIn(BaseModel):
    model_config = {"extra": "ignore"}
    seller_name: str | None = None
    economic_code: str | None = None
    national_id: str | None = None
    postal_code: str | None = None
    province: str | None = None
    city: str | None = None
    county: str | None = None
    address: str | None = None
    phone: str | None = None
    fax: str | None = None
    default_tax_percent: float | None = None
    template_html: str | None = None
    paper: str | None = None
    multi_currency: bool | None = None
    rates: dict | None = None
    display_currency: str | None = Field(default=None, pattern="^(toman|rial)$")
    discount_threshold: float | None = None
    accept_is_won: bool | None = None
    quote_valid_days: int | None = None
    default_terms: str | None = None
    reminder_before: int | None = None
    reminder_unit: str | None = None
    reminder_user_id: uuid.UUID | None = None
    reminder_sms_enabled: bool | None = None
    reminder_sms_template_id: uuid.UUID | None = None
    gateway_driver: str | None = None
    gateway_config: dict | None = None


@router.put("/billing/settings")
async def put_billing(body: BillingIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    data = body.model_dump(exclude_unset=True)
    s = await svc.get_billing(session)
    if "gateway_config" in data:                      # keep a stored secret when the masked value comes back
        old = dict(s.gateway_config or {})
        new = {}
        for k, v in data["gateway_config"].items():
            new[k] = old.get(k) if isinstance(v, str) and v.startswith("••••") else v
        data["gateway_config"] = new
    if data.get("gateway_driver") not in (None, "") and data["gateway_driver"] not in gateway.DRIVERS:
        raise Conflict("درگاه نامعتبر است")
    await svc.update_billing(session, data, user)
    await session.commit()
    return _settings_out(s)


@router.post("/billing/image/{kind}")
async def upload_image(kind: str, file: UploadFile = File(...), user=Depends(require("settings.manage")),
                       session: AsyncSession = Depends(db)):
    if kind not in ("logo", "stamp"):
        raise _404()
    data = await file.read()
    if len(data) > 2 * 1024 * 1024 or data[:4] not in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\xff\xd8\xff\xdb"):
        raise Conflict("فقط تصویر PNG یا JPEG تا ۲ مگابایت پذیرفته می‌شود")
    s = await svc.get_billing(session)
    key = storage().put(f"billing/{current_tenant_id()}/{kind}-{uuid.uuid4().hex[:8]}", data)
    setattr(s, f"{kind}_key", key)
    await session.commit()
    return {"ok": True}


class PreviewIn(BaseModel):
    template_html: str | None = None


@router.post("/billing/preview")
async def preview_template(body: PreviewIn, user=Depends(require("settings.manage")),
                           session: AsyncSession = Depends(db)):
    """Live preview of the template editor with sample numbers."""
    from types import SimpleNamespace as N
    s = await svc.get_billing(session)
    lines = await svc.normalize_lines(session, [{"title": "نمونه کالا", "qty": 2, "unit_price": 1500000,
                                                 "discount_type": "percent", "discount_value": 5, "tax_percent": 10}])
    sub, tax, tot = money.doc_totals(lines)
    d = N(id="x", number="Q-0", version=1, status="draft", issue_date=jalali.tehran_today(),
          valid_until=jalali.tehran_today(), lines=lines, subtotal=sub, doc_discount=0, discount_total=150000,
          tax_total=tax, shipping=0, total=tot, currency="IRR", buyer={"name": "مشتری نمونه", "mobile": "09120000000"},
          notes=None, terms=s.default_terms, pdf_key=None, pdf_hash=None)
    tmp = N(**{k: getattr(s, k) for k in ("seller_name", "economic_code", "national_id", "postal_code", "province",
                                          "city", "address", "phone", "paper", "logo_key", "stamp_key")},
            template_html=body.template_html or s.template_html)
    return HTMLResponse(pdf.render_html(d, tmp, "quote", browser=True))


# ======================= documents =======================

class LineIn(BaseModel):
    product_id: uuid.UUID | None = None
    title: str | None = None
    code: str | None = None
    unit: str | None = None
    qty: float = 1
    unit_price: int = 0
    discount_type: str = "amount"
    discount_value: float = 0
    tax_percent: float = 0


class DocIn(BaseModel):
    item_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    lines: list[LineIn] | None = None
    shipping: int = 0
    doc_discount: int = 0
    notes: str | None = None
    terms: str | None = None
    valid_until: date | None = None
    payment_plan: dict | None = None


class DocPatch(BaseModel):
    lines: list[LineIn] | None = None
    shipping: int | None = None
    doc_discount: int | None = None
    notes: str | None = None
    terms: str | None = None
    valid_until: date | None = None
    payment_plan: dict | None = None
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None


def _lines(body) -> list[dict] | None:
    return None if body.lines is None else [ln.model_dump() for ln in body.lines]


async def _names(session, doc) -> dict:
    p = await session.get(Person, doc.person_id) if doc.person_id else None
    c = await session.get(Company, doc.company_id) if doc.company_id else None
    o = await session.get(User, doc.owner_id) if doc.owner_id else None
    it = await session.get(PipelineItem, doc.item_id) if doc.item_id else None
    return {"person": p.display_name if p else None, "company": c.name if c else None, "owner": o.full_name if o else None,
            "item": {"id": str(it.id), "number": it.number, "title": it.title, "kind": it.kind} if it else None}


def _can_see_amount(user, doc) -> bool:
    return can(user, "deals.see_others_amount") or doc.owner_id == user.id or doc.created_by == user.id


async def _doc_out(session, doc, kind: str, user, detail=True) -> dict:
    n = await _names(session, doc)
    see = _can_see_amount(user, doc)
    d = {"id": str(doc.id), "kind": kind, "number": doc.number, "status": doc.status,
         "status_label": (QUOTE_STATUSES if kind == "quote" else INVOICE_STATUSES).get(doc.status),
         "issue_date": doc.issue_date.isoformat(), "total": doc.total if see else None, "currency": doc.currency,
         "owner_id": str(doc.owner_id) if doc.owner_id else None, "created_by": str(doc.created_by) if doc.created_by else None,
         "max_discount_percent": float(doc.max_discount_percent), "approved": bool(doc.approved_by), **n}
    if kind == "quote":
        d |= {"version": doc.version, "valid_until": doc.valid_until.isoformat() if doc.valid_until else None,
              "series_id": str(doc.series_id), "invoice_id": str(doc.invoice_id) if doc.invoice_id else None,
              "public_url": svc.public_url(doc)}
    else:
        d |= {"paid_total": doc.paid_total, "quote_id": str(doc.quote_id) if doc.quote_id else None}
    if detail:
        d |= {"lines": doc.lines, "subtotal": doc.subtotal, "doc_discount": doc.doc_discount,
              "discount_total": doc.discount_total, "tax_total": doc.tax_total, "shipping": doc.shipping,
              "notes": doc.notes, "terms": doc.terms, "buyer": doc.buyer,
              "person_id": str(doc.person_id) if doc.person_id else None,
              "company_id": str(doc.company_id) if doc.company_id else None,
              "item_id": str(doc.item_id) if doc.item_id else None}
        if kind == "quote":
            d |= {"payment_plan": doc.payment_plan, "sent_at": doc.sent_at.isoformat() if doc.sent_at else None,
                  "accepted_at": doc.accepted_at.isoformat() if doc.accepted_at else None,
                  "accepted_name": doc.accepted_name,
                  "versions": [{"id": str(v.id), "version": v.version, "status": v.status} for v in (await session.execute(
                      select(Quote).where(Quote.series_id == doc.series_id).order_by(Quote.version))).scalars()]}
    return d


async def _quote(session, user, qid) -> Quote:
    q = (await session.execute(visible_docs(select(Quote).where(Quote.id == qid), user, Quote))).scalar_one_or_none()
    if q is None:
        raise _404("پیش‌فاکتور")
    return q


async def _invoice(session, user, iid) -> Invoice:
    i = (await session.execute(visible_docs(select(Invoice).where(Invoice.id == iid), user, Invoice))).scalar_one_or_none()
    if i is None:
        raise _404("فاکتور")
    return i


@router.post("/quotes", status_code=201)
async def post_quote(body: DocIn, user=Depends(require("proformas.manage")), session: AsyncSession = Depends(db)):
    q = await svc.create_quote(session, user=user, item_id=body.item_id, person_id=body.person_id,
                               company_id=body.company_id, lines=_lines(body), shipping=body.shipping,
                               doc_discount=body.doc_discount, notes=body.notes, terms=body.terms,
                               valid_until=body.valid_until, payment_plan=body.payment_plan)
    await session.commit()
    return await _doc_out(session, q, "quote", user)


@router.get("/quotes/{qid}")
async def get_quote(qid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _doc_out(session, await _quote(session, user, qid), "quote", user)


@router.patch("/quotes/{qid}")
async def patch_quote(qid: uuid.UUID, body: DocPatch, user=Depends(require("proformas.manage")),
                      session: AsyncSession = Depends(db)):
    q = await _quote(session, user, qid)
    data = body.model_dump(exclude_unset=True)
    if "lines" in data:
        data["lines"] = _lines(body)
    await svc.update_quote(session, q, data, user)
    await session.commit()
    return await _doc_out(session, q, "quote", user)


@router.post("/quotes/{qid}/new-version", status_code=201)
async def quote_version(qid: uuid.UUID, user=Depends(require("proformas.manage")), session: AsyncSession = Depends(db)):
    n = await svc.new_version(session, await _quote(session, user, qid), user)
    await session.commit()
    return await _doc_out(session, n, "quote", user)


class SendIn(BaseModel):
    sms: bool = True


@router.post("/quotes/{qid}/send")
async def quote_send(qid: uuid.UUID, body: SendIn | None = None, user=Depends(require("proformas.manage")),
                     session: AsyncSession = Depends(db)):
    r = await svc.send_quote(session, await _quote(session, user, qid), user, send_sms=(body.sms if body else True))
    await session.commit()
    return r


@router.post("/quotes/{qid}/accept")
async def quote_accept(qid: uuid.UUID, user=Depends(require("proformas.manage")), session: AsyncSession = Depends(db)):
    """Staff conversion proforma -> invoice (SPEC 6.2.3)."""
    q = await _quote(session, user, qid)
    inv = await svc.accept_quote(session, q, via="staff", name=user.full_name, user=user)
    await session.commit()
    return {"invoice_id": str(inv.id), "invoice_number": inv.number}


@router.post("/quotes/{qid}/reject")
async def quote_reject(qid: uuid.UUID, reason: str | None = None, user=Depends(require("proformas.manage")),
                       session: AsyncSession = Depends(db)):
    await svc.reject_quote(session, await _quote(session, user, qid), reason, user)
    await session.commit()
    return {"ok": True}


@router.post("/quotes/{qid}/approve")
async def quote_approve(qid: uuid.UUID, user=Depends(require("discounts.approve")), session: AsyncSession = Depends(db)):
    await svc.approve_document(session, await _quote(session, user, qid), user)
    await session.commit()
    return {"ok": True}


@router.post("/invoices", status_code=201)
async def post_invoice(body: DocIn, issue: bool = False, user=Depends(require("invoices.manage")),
                       session: AsyncSession = Depends(db)):
    inv = await svc.create_invoice(session, user=user, item_id=body.item_id, person_id=body.person_id,
                                   company_id=body.company_id, lines=_lines(body), shipping=body.shipping,
                                   doc_discount=body.doc_discount, notes=body.notes, terms=body.terms, issue=issue)
    await session.commit()
    return await _doc_out(session, inv, "invoice", user)


@router.get("/invoices/{iid}")
async def get_invoice(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    inv = await _invoice(session, user, iid)
    out = await _doc_out(session, inv, "invoice", user)
    out["payments"] = await _payments_of(session, inv.id, None)
    return out


@router.patch("/invoices/{iid}")
async def patch_invoice(iid: uuid.UUID, body: DocPatch, user=Depends(require("invoices.manage")),
                        session: AsyncSession = Depends(db)):
    inv = await _invoice(session, user, iid)
    data = body.model_dump(exclude_unset=True)
    if "lines" in data:
        data["lines"] = _lines(body)
    await svc.update_invoice(session, inv, data, user)
    await session.commit()
    return await _doc_out(session, inv, "invoice", user)


@router.post("/invoices/{iid}/issue")
async def invoice_issue(iid: uuid.UUID, user=Depends(require("invoices.manage")), session: AsyncSession = Depends(db)):
    inv = await svc.issue_invoice(session, await _invoice(session, user, iid), user)
    await session.commit()
    return await _doc_out(session, inv, "invoice", user)


class VoidIn(BaseModel):
    reason: str | None = None


@router.post("/invoices/{iid}/void")
async def invoice_void(iid: uuid.UUID, body: VoidIn, user=Depends(require("invoices.manage")),
                       session: AsyncSession = Depends(db)):
    inv = await svc.void_invoice(session, await _invoice(session, user, iid), body.reason, user)
    await session.commit()
    return await _doc_out(session, inv, "invoice", user)


@router.post("/invoices/{iid}/approve")
async def invoice_approve(iid: uuid.UUID, user=Depends(require("discounts.approve")), session: AsyncSession = Depends(db)):
    await svc.approve_document(session, await _invoice(session, user, iid), user)
    await session.commit()
    return {"ok": True}


async def _render(session, doc, kind: str, as_pdf: bool):
    svc._ensure_sendable(doc)         # cannot be printed until the discount is approved (6.3.2)
    st = await svc.get_billing(session)
    if as_pdf:
        data = pdf.render_pdf(doc, st, kind)
        await session.commit()
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{kind}-{doc.number}.pdf"'})
    return HTMLResponse(pdf.render_html(doc, st, kind, browser=True))


@router.get("/quotes/{qid}/pdf")
async def quote_pdf(qid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _render(session, await _quote(session, user, qid), "quote", True)


@router.get("/quotes/{qid}/html")
async def quote_html(qid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _render(session, await _quote(session, user, qid), "quote", False)


@router.get("/invoices/{iid}/pdf")
async def invoice_pdf(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _render(session, await _invoice(session, user, iid), "invoice", True)


@router.get("/invoices/{iid}/html")
async def invoice_html(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _render(session, await _invoice(session, user, iid), "invoice", False)


@router.post("/documents/totals")
async def totals(lines: list[LineIn], shipping: int = 0, doc_discount: int = 0, user=Depends(current_user)):
    """Server-side twin of frontend/lib/money.ts (used by tests and for exports)."""
    ls = [ln.model_dump() for ln in lines]
    s, t, tot = money.doc_totals(ls, shipping, doc_discount)
    return {"subtotal": s, "tax_total": t, "total": tot}


# ======================= financial documents list (6.2.4) =======================

@router.get("/finance/documents")
async def finance_documents(tab: str = "documents", q: str | None = None, status: str | None = None,
                            kind: str | None = None, date_from: date | None = None, date_to: date | None = None,
                            min_amount: int | None = None, max_amount: int | None = None,
                            owner_id: uuid.UUID | None = None, page: int = 1, user=Depends(current_user),
                            session: AsyncSession = Depends(db)):
    rows: list = []
    counts = {}
    for k, M in (("invoice", Invoice), ("quote", Quote)):
        base = visible_docs(select(M), user, M)
        if k == "quote":      # old versions are not shown: the latest of each series only
            base = base.where(M.status != "superseded")
        counts[k] = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
        if kind and kind != k:
            continue
        stmt = base
        if status:
            stmt = stmt.where(M.status == status)
        if date_from:
            stmt = stmt.where(M.issue_date >= date_from)
        if date_to:
            stmt = stmt.where(M.issue_date <= date_to)
        if min_amount is not None:
            stmt = stmt.where(M.total >= min_amount)
        if max_amount is not None:
            stmt = stmt.where(M.total <= max_amount)
        if owner_id:
            stmt = stmt.where(M.owner_id == owner_id)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(M.buyer["name"].astext.ilike(like), M.number.ilike(like),
                                  M.buyer["person_name"].astext.ilike(like)))
        for d in (await session.execute(stmt.order_by(M.created_at.desc()).limit(500))).scalars():
            rows.append((k, d))
    rows.sort(key=lambda r: r[1].created_at, reverse=True)
    sl = rows[(page - 1) * PAGE: page * PAGE]
    creators = dict((await session.execute(select(User.id, User.full_name))).all())
    out = []
    for k, d in sl:
        o = await _doc_out(session, d, k, user, detail=False)
        o["creator"] = creators.get(d.created_by)
        o["payment_status"] = (None if k == "quote" else {"paid": "paid", "partially_paid": "partial"}.get(d.status, "unpaid"))
        out.append(o)
    return {"counts": {"all": counts["invoice"] + counts["quote"], **counts}, "total": len(rows), "page": page,
            "items": out, "statuses": {"quote": QUOTE_STATUSES, "invoice": INVOICE_STATUSES}}


# ======================= payments =======================

def _payment(p: Payment, names: dict | None = None) -> dict:
    return {"id": str(p.id), "item_id": str(p.item_id) if p.item_id else None,
            "invoice_id": str(p.invoice_id) if p.invoice_id else None, "installment_no": p.installment_no,
            "amount": p.amount, "due_date": p.due_date.isoformat() if p.due_date else None,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None, "method": p.method, "reference": p.reference,
            "cheque_no": p.cheque_no, "cheque_date": p.cheque_date.isoformat() if p.cheque_date else None,
            "status": p.status, "status_label": PAYMENT_STATUSES.get(p.status), "pending_approval": bool(p.claimed_by),
            "note": p.note, "approved": bool(p.approved_by), **(names or {})}


async def _payments_of(session, invoice_id, item_id) -> list[dict]:
    stmt = select(Payment)
    if invoice_id:
        stmt = stmt.where(Payment.invoice_id == invoice_id)
    if item_id:
        stmt = stmt.where(Payment.item_id == item_id)
    rows = (await session.execute(stmt.order_by(Payment.installment_no.nulls_last(), Payment.due_date))).scalars().all()
    return [_payment(p) for p in rows]


@router.get("/items/{iid}/finance")
async def item_finance(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await session.get(PipelineItem, iid)
    if it is None:
        raise _404()
    qs = (await session.execute(visible_docs(select(Quote).where(Quote.item_id == iid), user, Quote).order_by(
        Quote.created_at.desc()))).scalars().all()
    invs = (await session.execute(visible_docs(select(Invoice).where(Invoice.item_id == iid), user, Invoice).order_by(
        Invoice.created_at.desc()))).scalars().all()
    pays = await _payments_of(session, None, iid)
    paid = sum(p["amount"] for p in pays if p["status"] == "paid")
    return {"amount": it.amount, "payment_status": it.payment_status, "paid_total": paid,
            "quotes": [await _doc_out(session, q, "quote", user, False) for q in qs],
            "invoices": [await _doc_out(session, i, "invoice", user, False) for i in invs], "payments": pays,
            "can_approve": can(user, "payments.approve"), "methods": PAYMENT_METHODS}


class PaymentIn(BaseModel):
    amount: int = Field(gt=0)
    due_date: date | None = None
    method: str | None = None
    reference: str | None = None
    paid: bool = False
    note: str | None = None
    owner_id: uuid.UUID | None = None


@router.post("/items/{iid}/payments", status_code=201)
async def add_payment(iid: uuid.UUID, body: PaymentIn, user=Depends(require("deals.manage")),
                      session: AsyncSession = Depends(db)):
    if await session.get(PipelineItem, iid) is None:
        raise _404()
    p = await svc.create_payment(session, item_id=iid, amount=body.amount, due_date=body.due_date, method=body.method,
                                 note=body.note, user=user, paid_now=body.paid, reference=body.reference,
                                 owner_id=body.owner_id)
    await session.commit()
    return _payment(p)


class ScheduleIn(BaseModel):
    count: int = Field(ge=1, le=60)
    first_due: date
    interval_days: int = Field(default=30, ge=1, le=366)
    amounts: list[int] | None = None
    down_payment: int = 0
    down_payment_due: date | None = None
    total: int | None = None


@router.post("/items/{iid}/payment-schedule", status_code=201)
async def payment_schedule(iid: uuid.UUID, body: ScheduleIn, user=Depends(require("deals.manage")),
                           session: AsyncSession = Depends(db)):
    it = await session.get(PipelineItem, iid)
    if it is None:
        raise _404()
    ps = await svc.create_schedule(session, it, count=body.count, first_due=body.first_due,
                                   interval_days=body.interval_days, amounts=body.amounts,
                                   down_payment=body.down_payment, total=body.total,
                                   down_payment_due=body.down_payment_due, user=user)
    await session.commit()
    return [_payment(p) for p in ps]


@router.post("/items/{iid}/payment-full", status_code=201)
async def payment_full(iid: uuid.UUID, user=Depends(require("deals.manage")), session: AsyncSession = Depends(db)):
    """«ایجاد یک پرداخت معادل مبلغ معامله»."""
    it = await session.get(PipelineItem, iid)
    if it is None:
        raise _404()
    p = await svc.create_payment(session, item_id=iid, amount=int(it.amount), due_date=jalali.tehran_today(),
                                 installment_no=1, user=user)
    await session.commit()
    return _payment(p)


@router.get("/payments")
async def list_payments(status: str | None = None, pending: bool = False, item_id: uuid.UUID | None = None,
                        q: str | None = None, date_from: date | None = None, date_to: date | None = None,
                        page: int = 1, user=Depends(current_user), session: AsyncSession = Depends(db)):
    stmt = visible_payments(select(Payment), user)
    if status:
        stmt = stmt.where(Payment.status == status)
    if pending:
        stmt = stmt.where(Payment.claimed_by.is_not(None), Payment.status != "paid")
    if item_id:
        stmt = stmt.where(Payment.item_id == item_id)
    if date_from:
        stmt = stmt.where(Payment.due_date >= date_from)
    if date_to:
        stmt = stmt.where(Payment.due_date <= date_to)
    if q and q.strip():
        ids = (await session.execute(select(PipelineItem.id).where(PipelineItem.search_text.ilike(
            f"%{build_search_text(q)}%")))).scalars().all()
        stmt = stmt.where(Payment.item_id.in_(ids))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await session.execute(stmt.order_by(Payment.due_date.nulls_last(), Payment.created_at).offset(
        (page - 1) * PAGE).limit(PAGE))).scalars().all()
    items = {i.id: i for i in (await session.execute(select(PipelineItem).where(PipelineItem.id.in_(
        [p.item_id for p in rows if p.item_id])))).scalars()}
    return {"total": total, "items": [_payment(p, {"item": {"id": str(items[p.item_id].id), "number": items[p.item_id].number,
                                                            "title": items[p.item_id].title} if p.item_id in items else None})
                                      for p in rows]}


async def _pay(session, user, pid) -> Payment:
    p = await session.get(Payment, pid)
    if p is None:
        raise _404("پرداخت")
    return p


class PayIn(BaseModel):
    method: str = "cash"
    reference: str | None = None
    cheque_no: str | None = None
    cheque_date: date | None = None


@router.post("/payments/{pid}/pay")
async def pay(pid: uuid.UUID, body: PayIn, user=Depends(require("deals.manage")), session: AsyncSession = Depends(db)):
    p = await svc.mark_paid(session, await _pay(session, user, pid), user=user, method=body.method,
                            reference=body.reference, cheque_no=body.cheque_no, cheque_date=body.cheque_date)
    await session.commit()
    return _payment(p)


@router.post("/payments/{pid}/approve")
async def approve(pid: uuid.UUID, user=Depends(require("payments.approve")), session: AsyncSession = Depends(db)):
    p = await svc.approve_payment(session, await _pay(session, user, pid), user)
    await session.commit()
    return _payment(p)


@router.post("/payments/{pid}/reject")
async def reject(pid: uuid.UUID, user=Depends(require("payments.approve")), session: AsyncSession = Depends(db)):
    await svc.reject_claim(session, await _pay(session, user, pid), user)
    await session.commit()
    return {"ok": True}


@router.post("/payments/{pid}/bounce")
async def bounce(pid: uuid.UUID, user=Depends(require("payments.approve")), session: AsyncSession = Depends(db)):
    await svc.set_bounced(session, await _pay(session, user, pid), user)
    await session.commit()
    return {"ok": True}


@router.post("/payments/{pid}/cancel")
async def cancel(pid: uuid.UUID, user=Depends(require("deals.manage")), session: AsyncSession = Depends(db)):
    await svc.cancel_payment(session, await _pay(session, user, pid), user)
    await session.commit()
    return {"ok": True}


# ======================= public proforma page (no login) =======================

async def _public_quote(session, token: str) -> Quote:
    q = (await session.execute(select(Quote).where(Quote.public_token == token))).scalar_one_or_none()
    if q is None:
        raise _404("پیش‌فاکتور")
    set_tenant(q.tenant_id)
    set_actor(Actor(type="api", name="صفحه عمومی پیش‌فاکتور"))
    return await svc.latest_in_series(session, q)      # the link always shows the latest version


async def _public_db():
    from app.core.db import sessionmaker
    async with sessionmaker()() as session:
        yield session


def _public_view(q: Quote, st) -> dict:
    return {"number": q.number, "version": q.version, "status": q.status, "status_label": QUOTE_STATUSES.get(q.status),
            "issue_date": jalali.format_jalali_date(q.issue_date),
            "valid_until": jalali.format_jalali_date(q.valid_until) if q.valid_until else None,
            "seller": {"name": st.seller_name, "economic_code": st.economic_code, "phone": st.phone,
                       "address": " ، ".join(x for x in (st.province, st.city, st.address) if x)},
            "buyer": {"name": (q.buyer or {}).get("name")},
            "lines": [{k: ln[k] for k in ("title", "unit", "qty", "unit_price", "discount_type", "discount_value",
                                          "net", "tax", "total")} for ln in q.lines],
            "subtotal": q.subtotal, "discount_total": q.discount_total, "tax_total": q.tax_total, "shipping": q.shipping,
            "total": q.total, "notes": q.notes, "terms": q.terms, "can_accept": q.status in ("sent", "viewed"),
            "accepted_at": q.accepted_at.isoformat() if q.accepted_at else None,
            "gateway": bool(st.gateway_driver)}


@public.get("/public/quotes/{token}")
async def public_view(token: str, session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    if q.status in ("draft", "pending_approval"):
        raise _404("پیش‌فاکتور")                        # never exposed before it is sent
    await svc.mark_viewed(session, q)
    st = await svc.get_billing(session)
    await session.commit()
    return _public_view(q, st)


@public.get("/public/quotes/{token}/pdf")
async def public_pdf(token: str, session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    if q.status in ("draft", "pending_approval"):
        raise _404("پیش‌فاکتور")
    return await _render(session, q, "quote", True)


class OtpIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    mobile: str


@public.post("/public/quotes/{token}/otp")
async def public_otp(token: str, body: OtpIn, session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    if q.status not in ("sent", "viewed"):
        raise Conflict("این پیش‌فاکتور قابل پذیرش نیست")
    code = await svc.issue_otp(session, q, body.name, body.mobile)
    await session.commit()
    out = {"sent": True}
    if get_settings().environment != "production":
        out["dev_code"] = code                         # development only; production relies on the SMS sender
    elif not svc.SMS_SENDERS:
        raise HTTPException(503, detail={"code": "sms_unavailable", "message": "ارسال پیامک هنوز راه‌اندازی نشده است"})
    return out


class AcceptIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    mobile: str
    code: str


@public.post("/public/quotes/{token}/accept")
async def public_accept(token: str, body: AcceptIn, session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    await svc.check_otp(session, q, body.mobile, body.code)
    inv = await svc.accept_quote(session, q, via="public", name=body.name.strip(), mobile=body.mobile)
    await session.commit()
    return {"accepted": True, "invoice_number": inv.number}


@public.post("/public/quotes/{token}/pay")
async def public_pay(token: str, session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    st = await svc.get_billing(session)
    drv = gateway.driver(st.gateway_driver)
    if drv is None:
        raise Conflict("پرداخت آنلاین فعال نیست")
    if q.status != "accepted" or not q.invoice_id:
        raise Conflict("ابتدا پیش‌فاکتور را تأیید کنید")
    inv = await session.get(Invoice, q.invoice_id)
    due = max(inv.total - inv.paid_total, 0)
    if due <= 0:
        raise Conflict("این فاکتور پرداخت شده است")
    r = drv.start(amount=due, description=f"فاکتور {inv.number}", callback_url=f"/api/v1/public/pay/{token}/callback",
                  config=st.gateway_config or {})
    p = await svc.create_payment(session, item_id=inv.item_id, invoice_id=inv.id, amount=due, method="gateway",
                                 due_date=jalali.tehran_today(), note="پرداخت آنلاین")
    p.gateway_txn = r.txn
    await session.commit()
    return {"redirect": r.redirect_url, "txn": r.txn}


@public.get("/public/pay/{token}/callback")
async def public_pay_callback(token: str, txn: str, status: str = "", session: AsyncSession = Depends(_public_db)):
    q = await _public_quote(session, token)
    st = await svc.get_billing(session)
    drv = gateway.driver(st.gateway_driver)
    p = (await session.execute(select(Payment).where(Payment.gateway_txn == txn))).scalar_one_or_none()
    if drv is None or p is None or p.status == "paid":
        raise _404("پرداخت")
    ok, ref = drv.verify(txn=txn, amount=p.amount, params={"status": status, "Status": status}, config=st.gateway_config or {})
    if ok:
        await svc.mark_paid(session, p, user=None, method="gateway", reference=ref)
    await session.commit()
    return {"paid": bool(ok), "reference": ref}
