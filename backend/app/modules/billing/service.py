"""Module 6 service: products and stock, quotes (proformas) with versions and the public
accept flow, invoices, payments and installments, payment status, reminders (SPEC 6.3)."""
from datetime import date, datetime, timedelta
import hashlib
import secrets
import uuid

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import money
from app.core.audit import write_audit
from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.events import emit, subscribe
from app.core.visibility import can
from app.modules.billing.models import (BillingSettings, Invoice, Payment, Product, ProductGroup, Quote, QuoteOtp,
                                        StockLevel, StockMove, WAREHOUSES)
from app.modules.identity.service import Conflict
from app.modules.pipelines import service as pipe
from app.modules.pipelines.models import DealLine, PipelineItem, Source
from app.shared import jalali
from app.shared.notifications import notify
from app.shared.search import build_search_text, normalize_fa_display, normalize_phone
from app.shared.sequences import next_code


class Forbidden(Exception):
    def __init__(self, permission: str):
        super().__init__("شما اجازه این کار را ندارید")
        self.permission = permission


def require(user, permission: str):
    if user is not None and not can(user, permission):
        raise Forbidden(permission)


# Module 7 registers a function (session, mobile, text) -> None that really sends the SMS.
SMS_SENDERS: list = []
# Module 10 / Part 8 registers async (session, product_ids|None) -> dict that pulls WooCommerce stock.
STOCK_SOURCES: list = []


def _uid(user):
    return getattr(user, "id", None)


# ======================= settings =======================

async def get_billing(session: AsyncSession) -> BillingSettings:
    s = (await session.execute(select(BillingSettings).where(
        BillingSettings.tenant_id == current_tenant_id()))).scalar_one_or_none()
    if s is None:
        s = BillingSettings(seller_name="فرازهنر", default_terms=(
            "اعتبار این پیش‌فاکتور مطابق تاریخ درج‌شده است. قیمت‌ها به ریال و بدون هزینه ارسال است مگر آنکه ذکر شود."))
        session.add(s)
        await session.flush()
    return s


async def update_billing(session, data: dict, user=None) -> BillingSettings:
    require(user, "settings.manage")
    s = await get_billing(session)
    allowed = {"seller_name", "economic_code", "national_id", "postal_code", "province", "city", "county", "address",
               "phone", "fax", "default_tax_percent", "template_html", "paper", "multi_currency", "rates", "display_currency",
               "discount_threshold", "accept_is_won", "quote_valid_days", "default_terms", "reminder_before",
               "reminder_unit", "reminder_user_id", "reminder_sms_enabled", "reminder_sms_template_id",
               "gateway_driver", "gateway_config"}
    for k, v in data.items():
        if k in allowed:
            setattr(s, k, v)
    if s.reminder_unit not in ("days", "weeks"):
        raise Conflict("واحد یادآوری باید روز یا هفته باشد")
    if s.paper not in ("A4", "A5"):
        raise Conflict("اندازه کاغذ باید A4 یا A5 باشد")
    if not (0 <= float(s.discount_threshold) <= 100):
        raise Conflict("حد تخفیف باید بین صفر و صد باشد")
    await session.flush()
    return s


# ======================= products =======================

def product_search_text(p: Product) -> str:
    codes = " ".join(str(v) for v in (p.marketplace_codes or {}).values() if v)
    return build_search_text(p.code, p.sku, p.title, p.description, codes)


async def _group_ids_below(session, gid) -> list[uuid.UUID]:
    out, todo = [gid], [gid]
    while todo:
        kids = (await session.execute(select(ProductGroup.id).where(ProductGroup.parent_id.in_(todo)))).scalars().all()
        todo = [k for k in kids if k not in out]
        out += todo
    return out


async def create_product(session, data: dict, user=None) -> Product:
    require(user, "products.manage")
    code = (data.get("code") or "").strip()
    title = normalize_fa_display(data.get("title"))
    if not code or not title:
        raise Conflict("کد و عنوان محصول را وارد کنید")
    if (await session.execute(select(Product.id).where(Product.code == code))).first():
        raise Conflict(f"کد «{code}» قبلاً برای محصول دیگری ثبت شده است")
    if int(data.get("price") or 0) < 0:
        raise Conflict("قیمت نمی‌تواند منفی باشد")
    p = Product(code=code, title=title)
    _apply_product(p, data)
    session.add(p)
    await session.flush()
    p.search_text = product_search_text(p)
    return p


PRODUCT_FIELDS = ("sku", "title", "description", "group_id", "unit", "price", "cost_price", "tax_percent", "active",
                  "discount_type", "customer_discount_percent", "image", "marketplace_codes",
                  "club_points_multiplier", "custom")


def _apply_product(p: Product, data: dict):
    for k in PRODUCT_FIELDS:
        if k in data:
            v = data[k]
            if k in ("price", "cost_price"):
                v = int(v or 0)
            if k == "title":
                v = normalize_fa_display(v)
            setattr(p, k, v)
    if data.get("discount_type") not in (None, "percent", "amount"):
        raise Conflict("نوع تخفیف نامعتبر است")


async def update_product(session, p: Product, data: dict, user=None) -> Product:
    require(user, "products.manage")
    if "code" in data and data["code"] and data["code"] != p.code:
        if (await session.execute(select(Product.id).where(Product.code == data["code"], Product.id != p.id))).first():
            raise Conflict(f"کد «{data['code']}» قبلاً ثبت شده است")
        p.code = data["code"].strip()
    _apply_product(p, data)
    p.search_text = product_search_text(p)
    await session.flush()
    return p


async def product_in_use(session, product_id) -> bool:
    return bool((await session.execute(select(DealLine.id).where(DealLine.product_id == product_id).limit(1))).first()
                or any(ln.get("product_id") == str(product_id) for ln in await _all_doc_lines(session)))


async def _all_doc_lines(session):
    out = []
    for M in (Quote, Invoice):
        for (lines,) in (await session.execute(select(M.lines))).all():
            out.extend(lines or [])
    return out


async def delete_product(session, p: Product, user=None) -> str:
    """6.4: a product used on deals or documents is only deactivated."""
    require(user, "products.manage")
    if await product_in_use(session, p.id):
        p.active = False
        await session.flush()
        return "deactivated"
    await session.delete(p)
    await session.flush()
    return "deleted"


async def bulk_price_update(session, *, group_id, percent: float, apply: bool, user=None, round_to: int = 1) -> dict:
    """Change prices by a percent for a group (and its sub-groups). Existing documents never change."""
    require(user, "products.manage")
    if percent <= -100 or percent > 1000:
        raise Conflict("درصد تغییر معتبر نیست")
    gids = await _group_ids_below(session, group_id) if group_id else None
    stmt = select(Product).where(Product.active.is_(True))
    if gids is not None:
        stmt = stmt.where(Product.group_id.in_(gids))
    rows = (await session.execute(stmt)).scalars().all()
    changes = []
    for p in rows:
        new = money.rnd(money._d(p.price) * (100 + money._d(percent)) / 100)
        if round_to > 1:
            new = int(round(new / round_to)) * round_to
        changes.append({"id": str(p.id), "code": p.code, "title": p.title, "old": p.price, "new": new})
        if apply:
            p.price = new
    if apply:
        write_audit(session, "update", entity_type="products", entity_id=None, entity_label_="قیمت گروهی",
                    changes=[{"field": "price", "label": "قیمت", "old": f"{len(rows)} محصول", "new": f"{percent}٪",
                              "old_display": f"{len(rows)} محصول", "new_display": f"{percent}٪"}])
    await session.flush()
    return {"count": len(changes), "applied": apply, "changes": changes[:200]}


# ---- stock ----

def warehouse_for(item: PipelineItem | None, source_name: str | None) -> str:
    """6.3.5: SnappShop «صنایع دستی خراطی» -> isfahan; Digikala FBD -> digikala_fbd; otherwise tehran."""
    override = (item.custom or {}).get("warehouse") if item is not None else None
    if override in WAREHOUSES:
        return override
    n = (source_name or "")
    if "خراطی" in n:
        return "isfahan"
    if "fbd" in n.lower():
        return "digikala_fbd"
    return "tehran"


async def item_warehouse(session, item: PipelineItem) -> str:
    name = None
    if item.source_id:
        name = (await session.execute(select(Source.name).where(Source.id == item.source_id))).scalar_one_or_none()
    return warehouse_for(item, name)


async def _level(session, product_id, warehouse) -> StockLevel:
    lv = (await session.execute(select(StockLevel).where(StockLevel.product_id == product_id,
                                                         StockLevel.warehouse == warehouse))).scalar_one_or_none()
    if lv is None:
        lv = StockLevel(product_id=product_id, warehouse=warehouse, on_hand=0, reserved=0)
        session.add(lv)
        await session.flush()
    return lv


async def adjust_stock(session, product_id, warehouse: str, *, new_on_hand: int | None = None, delta: int | None = None,
                       reason: str = "adjustment", ref: str | None = None, user=None, source: str = "manual",
                       note: str | None = None) -> StockLevel:
    if warehouse not in WAREHOUSES:
        raise Conflict("انبار نامعتبر است")
    lv = await _level(session, product_id, warehouse)
    if new_on_hand is not None:
        delta = int(new_on_hand) - lv.on_hand
    delta = int(delta or 0)
    lv.on_hand += delta
    lv.updated_at = utcnow()
    lv.source = source
    if delta:
        session.add(StockMove(product_id=product_id, warehouse=warehouse, qty=delta, reason=reason, ref=ref,
                              by=_uid(user), note=note))
    await session.flush()
    return lv


async def recompute_reserved(session, product_ids=None):
    """Open deals reserve their lines (6.3.5). reserved = sum of open-deal line qty per warehouse."""
    stmt = (select(DealLine.product_id, PipelineItem, DealLine.qty).join(PipelineItem, PipelineItem.id == DealLine.item_id)
            .where(PipelineItem.status == "open", PipelineItem.kind == "deal", PipelineItem.deleted_at.is_(None),
                   DealLine.product_id.is_not(None)))
    if product_ids is not None:
        stmt = stmt.where(DealLine.product_id.in_(list(product_ids)))
    sums: dict[tuple, int] = {}
    wh_cache: dict = {}
    for pid, item, qty in (await session.execute(stmt)).all():
        if item.id not in wh_cache:
            wh_cache[item.id] = await item_warehouse(session, item)
        k = (pid, wh_cache[item.id])
        sums[k] = sums.get(k, 0) + int(float(qty))
    lv_stmt = select(StockLevel)
    if product_ids is not None:
        lv_stmt = lv_stmt.where(StockLevel.product_id.in_(list(product_ids)))
    seen = set()
    for lv in (await session.execute(lv_stmt)).scalars():
        lv.reserved = sums.get((lv.product_id, lv.warehouse), 0)
        seen.add((lv.product_id, lv.warehouse))
    for (pid, wh), q in sums.items():
        if (pid, wh) not in seen:
            session.add(StockLevel(product_id=pid, warehouse=wh, on_hand=0, reserved=q))
    await session.flush()


async def availability(session, lines: list[dict], item: PipelineItem | None = None) -> list[dict]:
    """Badge per line: green enough free stock, amber it is available but reserved by other open deals,
    red short even without reservations (SPEC 6.2.2). Never blocks."""
    wh = await item_warehouse(session, item) if item is not None else "tehran"
    out = []
    for ln in lines:
        pid = ln.get("product_id")
        if not pid:
            out.append({"badge": None})
            continue
        lv = await _level(session, uuid.UUID(str(pid)), wh)
        qty = float(ln.get("qty") or 0)
        mine = 0
        if item is not None and item.status == "open":
            mine = sum(float(x.qty) for x in await pipe.get_lines(session, item.id) if str(x.product_id) == str(pid))
        reserved_other = max(lv.reserved - mine, 0)
        free = lv.on_hand - reserved_other
        badge = "green" if free >= qty else ("amber" if lv.on_hand >= qty else "red")
        out.append({"badge": badge, "on_hand": lv.on_hand, "reserved": reserved_other, "free": free,
                    "warehouse": wh})
    return out


def _won_net(moves) -> dict:
    net: dict = {}
    for m in moves:
        net[(m.product_id, m.warehouse)] = net.get((m.product_id, m.warehouse), 0) + m.qty
    return net


async def deduct_for_won(session, item: PipelineItem) -> list[str]:
    """deal.won -> stock_moves(-qty). Returns warnings for short stock (never blocks)."""
    wh = await item_warehouse(session, item)
    lines = [ln for ln in await pipe.get_lines(session, item.id) if ln.product_id]
    existing = _won_net((await session.execute(select(StockMove).where(StockMove.ref == str(item.id)))).scalars())
    warnings = []
    for ln in lines:
        want = -int(float(ln.qty))
        have = existing.get((ln.product_id, wh), 0)
        todo = want - have
        if todo >= 0:
            continue
        lv = await _level(session, ln.product_id, wh)
        if lv.on_hand + todo < 0:
            warnings.append(f"{ln.title_snapshot}: موجودی {lv.on_hand} و فروش {-todo}")
        await adjust_stock(session, ln.product_id, wh, delta=todo, reason="deal_won", ref=str(item.id))
    return warnings


async def reverse_for_reopen(session, item: PipelineItem):
    moves = (await session.execute(select(StockMove).where(StockMove.ref == str(item.id)))).scalars().all()
    for (pid, wh), net in _won_net(moves).items():
        if net < 0:
            await adjust_stock(session, pid, wh, delta=-net, reason="deal_reopened", ref=str(item.id))


@subscribe("deal.won")
async def _on_won(session, evt):
    item = await session.get(PipelineItem, evt.entity_id)
    if item is None:
        return
    warnings = await deduct_for_won(session, item)
    await recompute_reserved(session)
    if warnings and item.owner_id:
        from app.modules.identity.models import User
        owner = await session.get(User, item.owner_id)
        if owner:
            await notify(session, owner, "system", "موجودی انبار کمتر از فروش است", "؛ ".join(warnings),
                         link=f"/deals/{item.id}")


@subscribe("deal.reopened")
async def _on_reopened(session, evt):
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await reverse_for_reopen(session, item)
        await recompute_reserved(session)


@subscribe("deal.lost", "deal.deleted", "deal.created", "deal.lines_changed")
async def _on_reserve_change(session, evt):
    await recompute_reserved(session)


async def sync_stock(session) -> dict:
    """Every 15 minutes (cron). Does nothing until a WooCommerce adapter registers itself (Part 8)."""
    if not STOCK_SOURCES:
        return {"skipped": "not_connected"}
    out = {}
    for fn in STOCK_SOURCES:
        out.update(await fn(session, None) or {})
    return out


# ======================= documents =======================

async def normalize_lines(session, lines: list[dict]) -> list[dict]:
    out = []
    for i, d in enumerate(lines or []):
        title = (d.get("title") or "").strip()
        p = None
        if d.get("product_id"):
            p = await session.get(Product, uuid.UUID(str(d["product_id"])))
        if p is not None and not title:
            title = p.title
        if not title:
            raise Conflict("عنوان کالا را وارد کنید")
        qty = d.get("qty") or 0
        if float(qty) <= 0:
            raise Conflict("تعداد باید بیشتر از صفر باشد")
        if int(d.get("unit_price") or 0) < 0:
            raise Conflict("قیمت نمی‌تواند منفی باشد")
        dt = d.get("discount_type") or "amount"
        if dt not in ("amount", "percent"):
            raise Conflict("نوع تخفیف نامعتبر است")
        net, tax = money.line_amounts(qty, d.get("unit_price"), dt, d.get("discount_value"), d.get("tax_percent"))
        out.append({"product_id": str(p.id) if p else None, "code": (p.code if p else d.get("code")),
                    "title": title, "unit": (p.unit if p else d.get("unit")) or "عدد", "qty": float(qty),
                    "unit_price": int(d.get("unit_price") or 0), "discount_type": dt,
                    "discount_value": float(d.get("discount_value") or 0),
                    "tax_percent": float(d.get("tax_percent") or 0), "net": net, "tax": tax, "total": net + tax,
                    "order": i})
    return out


def _buyer_from(person, company, phone: str | None = None, address: str | None = None) -> dict:
    return {"name": (company.name if company else (person.display_name if person else "")),
            "person_name": person.display_name if person else None, "mobile": phone,
            "economic_code": getattr(company, "economic_code", None), "national_id": getattr(company, "national_id", None),
            "address": address}


async def buyer_snapshot(session, person_id, company_id) -> dict:
    from app.modules.people.models import Address, Company, ContactPhone, Person
    person = await session.get(Person, person_id) if person_id else None
    company = await session.get(Company, company_id) if company_id else None
    phone = None
    if person:
        ph = (await session.execute(select(ContactPhone).where(ContactPhone.owner_id == person.id).order_by(
            ContactPhone.is_primary.desc()))).scalars().first()
        phone = ph.number_raw if ph else None
    addr = None
    owner = company or person
    if owner:
        a = (await session.execute(select(Address).where(Address.owner_id == owner.id).order_by(
            Address.is_default.desc()))).scalars().first()
        if a:
            addr = " ، ".join(x for x in (a.province, a.city, a.address_line) if x) or None
    return _buyer_from(person, company, phone, addr)


def _recompute(doc, lines: list[dict], shipping: int, doc_discount: int, threshold: float):
    doc.lines = lines
    doc.shipping, doc.doc_discount = int(shipping or 0), int(doc_discount or 0)
    doc.subtotal, doc.tax_total, doc.total = money.doc_totals(lines, doc.shipping, doc.doc_discount)
    gross_disc = 0
    for ln in lines:
        gross_disc += money.rnd(money.line_discount(ln["qty"], ln["unit_price"], ln["discount_type"], ln["discount_value"]))
    doc.discount_total = gross_disc + doc.doc_discount
    doc.max_discount_percent = round(money.discount_percent_of(lines, doc.doc_discount), 2)
    if doc.total < 0:
        raise Conflict("مبلغ کل نمی‌تواند منفی باشد؛ تخفیف را کمتر کنید")
    return doc.max_discount_percent > float(threshold)


async def _managers(session):
    from app.modules.identity.models import Role, User
    users = (await session.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
    return [u for u in users if can(u, "discounts.approve")]


async def _gate(session, doc, over: bool, kind: str, user=None):
    """6.3.2 — above the threshold the document waits for a manager; it cannot be sent or printed."""
    if over and not (doc.approved_by and doc.approved_at):
        if user is not None and can(user, "discounts.approve"):
            doc.approved_by, doc.approved_at = user.id, utcnow()      # a manager's own document needs no second approval
            return False
        doc.status = "pending_approval"
        for m in await _managers(session):
            if m.id != _uid(user):
                await notify(session, m, "system", f"تأیید تخفیف {kind} {doc.number}",
                             f"تخفیف {doc.max_discount_percent}٪ از حد مجاز بیشتر است",
                             link=f"/finance/{'quotes' if kind == 'پیش‌فاکتور' else 'invoices'}/{doc.id}")
        emit(session, "document.approval_requested", doc.__tablename__, doc.id,
             {"number": doc.number, "percent": float(doc.max_discount_percent)})
        return True
    if not over:
        doc.approved_by = doc.approved_at = None
        if doc.status == "pending_approval":
            doc.status = "draft"
    elif doc.status == "pending_approval":
        doc.status = "draft"
    return False


async def create_quote(session, *, user=None, item_id=None, person_id=None, company_id=None, lines=None, shipping=0,
                       doc_discount=0, notes=None, terms=None, valid_until: date | None = None,
                       payment_plan: dict | None = None, owner_id=None) -> Quote:
    require(user, "proformas.manage")
    st = await get_billing(session)
    item = await session.get(PipelineItem, item_id) if item_id else None
    if item_id and item is None:
        raise Conflict("معامله پیدا نشد")
    if item is not None:
        person_id = person_id or item.person_id
        company_id = company_id or item.company_id
        owner_id = owner_id or item.owner_id
    if lines is None:
        if item is None:
            raise Conflict("اقلام پیش‌فاکتور را وارد کنید")
        lines = [pipe._line_dict(ln) | {"product_id": ln.product_id} for ln in await pipe.get_lines(session, item.id)]
    norm = await normalize_lines(session, lines)
    if not norm:
        raise Conflict("پیش‌فاکتور باید دست‌کم یک کالا داشته باشد")
    today = jalali.tehran_today()
    q = Quote(number=await next_code(session, "proforma"), item_id=item_id, person_id=person_id,
              company_id=company_id, owner_id=owner_id or _uid(user), created_by=_uid(user), issue_date=today,
              series_id=uuid.uuid4(), version=1, status="draft", public_token=secrets.token_urlsafe(24),
              valid_until=valid_until or today + timedelta(days=st.quote_valid_days), notes=notes,
              terms=terms if terms is not None else st.default_terms, payment_plan=payment_plan,
              buyer=await buyer_snapshot(session, person_id, company_id), currency=item.currency if item else "IRR")
    over = _recompute(q, norm, shipping, doc_discount, st.discount_threshold)
    session.add(q)
    await session.flush()
    await _gate(session, q, over, "پیش‌فاکتور", user)
    emit(session, "quote.created", "quotes", q.id, {"number": q.number, "item_id": item_id, "total": q.total})
    return q


async def latest_in_series(session, q: Quote) -> Quote:
    return (await session.execute(select(Quote).where(Quote.series_id == q.series_id).order_by(
        Quote.version.desc()).limit(1))).scalar_one()


EDITABLE_QUOTE = ("draft", "pending_approval")


async def update_quote(session, q: Quote, data: dict, user=None) -> Quote:
    require(user, "proformas.manage")
    if q.status not in EDITABLE_QUOTE:
        raise Conflict("پیش‌فاکتور ارسال‌شده را نمی‌توان ویرایش کرد؛ نسخه جدید بسازید")
    st = await get_billing(session)
    lines = await normalize_lines(session, data["lines"]) if "lines" in data else q.lines
    if not lines:
        raise Conflict("پیش‌فاکتور باید دست‌کم یک کالا داشته باشد")
    before = (q.max_discount_percent, q.total)
    over = _recompute(q, lines, data.get("shipping", q.shipping), data.get("doc_discount", q.doc_discount),
                      st.discount_threshold)
    for k in ("notes", "terms", "valid_until", "payment_plan", "person_id", "company_id"):
        if k in data:
            setattr(q, k, data[k])
    if "person_id" in data or "company_id" in data:
        q.buyer = await buyer_snapshot(session, q.person_id, q.company_id)
    if (q.max_discount_percent, q.total) != before:
        q.approved_by = q.approved_at = None          # an approval covers the numbers that were approved
    q.pdf_hash = None
    await session.flush()
    await _gate(session, q, over, "پیش‌فاکتور", user)
    return q


async def new_version(session, q: Quote, user=None) -> Quote:
    require(user, "proformas.manage")
    latest = await latest_in_series(session, q)
    if latest.id != q.id:
        raise Conflict("فقط از آخرین نسخه می‌توان نسخه جدید ساخت")
    if q.status in ("accepted",):
        raise Conflict("پیش‌فاکتور پذیرفته‌شده نسخه جدید ندارد")
    st = await get_billing(session)
    n = Quote(number=q.number, item_id=q.item_id, person_id=q.person_id, company_id=q.company_id, owner_id=q.owner_id,
              created_by=_uid(user), issue_date=jalali.tehran_today(), series_id=q.series_id, version=q.version + 1,
              status="draft", public_token=secrets.token_urlsafe(24), notes=q.notes, terms=q.terms,
              valid_until=jalali.tehran_today() + timedelta(days=st.quote_valid_days), payment_plan=q.payment_plan,
              buyer=q.buyer, currency=q.currency)
    over = _recompute(n, list(q.lines), q.shipping, q.doc_discount, st.discount_threshold)
    q.status = "superseded"
    session.add(n)
    await session.flush()
    await _gate(session, n, over, "پیش‌فاکتور", user)
    emit(session, "quote.versioned", "quotes", n.id, {"number": n.number, "version": n.version})
    return n


async def approve_document(session, doc, user) -> object:
    require(user, "discounts.approve")
    if doc.status != "pending_approval":
        raise Conflict("این سند در انتظار تأیید نیست")
    doc.approved_by, doc.approved_at = user.id, utcnow()
    doc.status = "draft"
    emit(session, "document.approved", doc.__tablename__, doc.id, {"number": doc.number})
    if doc.created_by and doc.created_by != user.id:
        from app.modules.identity.models import User
        creator = await session.get(User, doc.created_by)
        if creator:
            await notify(session, creator, "system", f"تخفیف {doc.number} تأیید شد", None)
    await session.flush()
    return doc


def public_url(q: Quote) -> str:
    return f"/p/{q.public_token}"


def _ensure_sendable(doc):
    if doc.status == "pending_approval":
        raise Conflict("تخفیف این سند هنوز تأیید نشده است؛ ارسال و چاپ ممکن نیست")


async def send_quote(session, q: Quote, user=None, send_sms: bool = True) -> dict:
    require(user, "proformas.manage")
    _ensure_sendable(q)
    if q.status not in ("draft", "sent", "viewed"):
        raise Conflict("این پیش‌فاکتور قابل ارسال نیست")
    if q.valid_until and q.valid_until < jalali.tehran_today():
        raise Conflict("اعتبار پیش‌فاکتور تمام شده؛ نسخه جدید بسازید")
    q.status, q.sent_at = "sent", utcnow()
    result = {"url": public_url(q), "sms": "skipped"}
    mobile = (q.buyer or {}).get("mobile")
    if send_sms and mobile:
        text = f"پیش‌فاکتور شماره {jalali.fa_digits(q.number)} فرازهنر: {{BASE_URL}}{public_url(q)}"
        for fn in SMS_SENDERS:
            await fn(session, mobile, text)
            result["sms"] = "sent"
        if not SMS_SENDERS:
            result["sms"] = "pending_sms_module"
        emit(session, "sms.requested", "quotes", q.id, {"mobile": mobile, "text": text, "kind": "quote_link",
                                                        "person_id": q.person_id, "item_id": q.item_id})
    emit(session, "quote.sent", "quotes", q.id, {"number": q.number, "url": public_url(q)})
    await session.flush()
    return result


async def mark_viewed(session, q: Quote):
    if q.status == "sent":
        q.status, q.viewed_at = "viewed", utcnow()
        if q.owner_id:
            from app.modules.identity.models import User
            owner = await session.get(User, q.owner_id)
            if owner:
                await notify(session, owner, "related", f"مشتری پیش‌فاکتور {q.number} را دید", None,
                             link=f"/finance/quotes/{q.id}")
        emit(session, "quote.viewed", "quotes", q.id, {"number": q.number})
    elif q.status in ("draft",):
        pass


async def reject_quote(session, q: Quote, reason: str | None = None, user=None):
    if q.status not in ("sent", "viewed", "draft"):
        raise Conflict("این پیش‌فاکتور قابل رد کردن نیست")
    q.status = "rejected"
    q.notes = ((q.notes or "") + (f"\nدلیل رد: {reason}" if reason else "")).strip() or None
    emit(session, "quote.rejected", "quotes", q.id, {"number": q.number})
    await session.flush()


async def expire_quotes(session, today: date | None = None) -> int:
    today = today or jalali.tehran_today()
    rows = (await session.execute(select(Quote).where(Quote.status.in_(("draft", "sent", "viewed")),
                                                      Quote.valid_until.is_not(None), Quote.valid_until < today))
            ).scalars().all()
    for q in rows:
        q.status = "expired"
    await session.flush()
    return len(rows)


# ---- invoices ----

async def _freeze_rate(session, doc, st: BillingSettings):
    if doc.currency and doc.currency != "IRR" and st.multi_currency:
        rate = (st.rates or {}).get(doc.currency)
        if not rate:
            raise Conflict(f"نرخ ارز {doc.currency} در تنظیمات مالی ثبت نشده است")
        doc.exchange_rate = rate
    elif doc.currency != "IRR":
        doc.currency = "IRR"


async def create_invoice(session, *, user=None, item_id=None, person_id=None, company_id=None, lines=None,
                         shipping=0, doc_discount=0, notes=None, terms=None, quote: Quote | None = None,
                         issue: bool = False, owner_id=None) -> Invoice:
    require(user, "invoices.manage")
    st = await get_billing(session)
    item = await session.get(PipelineItem, item_id) if item_id else None
    if item is not None:
        person_id, company_id = person_id or item.person_id, company_id or item.company_id
        owner_id = owner_id or item.owner_id
    if lines is None:
        if quote is not None:
            lines = quote.lines
        elif item is not None:
            lines = [pipe._line_dict(ln) | {"product_id": ln.product_id} for ln in await pipe.get_lines(session, item.id)]
        else:
            raise Conflict("اقلام فاکتور را وارد کنید")
    norm = await normalize_lines(session, lines)
    if not norm:
        raise Conflict("فاکتور باید دست‌کم یک کالا داشته باشد")
    inv = Invoice(number=await next_code(session, "invoice"), item_id=item_id, person_id=person_id,
                  company_id=company_id, owner_id=owner_id or _uid(user), created_by=_uid(user),
                  issue_date=jalali.tehran_today(), status="draft", quote_id=quote.id if quote else None,
                  notes=notes if notes is not None else (quote.notes if quote else None),
                  terms=terms if terms is not None else (quote.terms if quote else st.default_terms),
                  buyer=quote.buyer if quote else await buyer_snapshot(session, person_id, company_id),
                  currency=(quote.currency if quote else (item.currency if item else "IRR")))
    over = _recompute(inv, norm, quote.shipping if quote else shipping, quote.doc_discount if quote else doc_discount,
                      st.discount_threshold)
    if quote is not None and quote.approved_at:
        inv.approved_by, inv.approved_at = quote.approved_by, quote.approved_at
    session.add(inv)
    await session.flush()
    held = await _gate(session, inv, over, "فاکتور", user)
    if issue and not held:
        await issue_invoice(session, inv, user)
    emit(session, "invoice.created", "invoices", inv.id, {"number": inv.number, "item_id": item_id, "total": inv.total})
    return inv


async def update_invoice(session, inv: Invoice, data: dict, user=None) -> Invoice:
    require(user, "invoices.manage")
    if inv.status not in ("draft", "pending_approval"):
        raise Conflict("فاکتور صادرشده قابل ویرایش نیست؛ آن را باطل و فاکتور تازه صادر کنید")
    st = await get_billing(session)
    lines = await normalize_lines(session, data["lines"]) if "lines" in data else inv.lines
    over = _recompute(inv, lines, data.get("shipping", inv.shipping), data.get("doc_discount", inv.doc_discount),
                      st.discount_threshold)
    for k in ("notes", "terms"):
        if k in data:
            setattr(inv, k, data[k])
    inv.approved_by = inv.approved_at = None
    inv.pdf_hash = None
    await session.flush()
    await _gate(session, inv, over, "فاکتور", user)
    return inv


async def issue_invoice(session, inv: Invoice, user=None) -> Invoice:
    require(user, "invoices.manage")
    _ensure_sendable(inv)
    if inv.status != "draft":
        raise Conflict("فقط پیش‌نویس را می‌توان صادر کرد")
    st = await get_billing(session)
    await _freeze_rate(session, inv, st)
    inv.status, inv.issue_date = "issued", jalali.tehran_today()
    inv.pdf_hash = None
    await session.flush()
    await attach_payments(session, inv)
    await recompute_invoice(session, inv)
    emit(session, "invoice.issued", "invoices", inv.id, {"number": inv.number, "total": inv.total, "item_id": inv.item_id})
    return inv


async def void_invoice(session, inv: Invoice, reason: str | None, user=None) -> Invoice:
    require(user, "invoices.manage")
    if inv.status == "void":
        raise Conflict("این فاکتور قبلاً باطل شده است")
    paid = (await session.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.invoice_id == inv.id, Payment.status == "paid"))).scalar_one()
    if paid:
        raise Conflict("این فاکتور پرداخت ثبت‌شده دارد؛ ابتدا پرداخت‌ها را لغو یا برگشت دهید")
    for p in (await session.execute(select(Payment).where(Payment.invoice_id == inv.id,
                                                          Payment.status.in_(("scheduled", "overdue"))))).scalars():
        p.status = "cancelled"
    inv.status, inv.voided_at, inv.void_reason = "void", utcnow(), reason     # the number is never reused (6.4)
    await session.flush()
    if inv.item_id:
        await recompute_item_payment(session, inv.item_id)
    emit(session, "invoice.voided", "invoices", inv.id, {"number": inv.number})
    return inv


async def active_invoice_for(session, item_id) -> Invoice | None:
    return (await session.execute(select(Invoice).where(Invoice.item_id == item_id, Invoice.status.in_(
        ("issued", "partially_paid", "paid"))).order_by(Invoice.created_at.desc()).limit(1))).scalar_one_or_none()


async def attach_payments(session, inv: Invoice):
    """Payments of the deal that belong to no invoice yet join the newly issued invoice."""
    if not inv.item_id:
        return
    for p in (await session.execute(select(Payment).where(Payment.item_id == inv.item_id,
                                                          Payment.invoice_id.is_(None)))).scalars():
        p.invoice_id = inv.id


async def recompute_invoice(session, inv: Invoice):
    if inv.status in ("draft", "pending_approval", "void"):
        return
    paid = (await session.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.invoice_id == inv.id, Payment.status == "paid"))).scalar_one()
    inv.paid_total = int(paid)
    inv.status = "paid" if paid >= inv.total > 0 else ("partially_paid" if paid > 0 else "issued")
    await session.flush()


# ---- accepting a proforma (6.3.4) ----

async def accept_quote(session, q: Quote, *, via: str, name: str | None = None, mobile: str | None = None,
                       user=None) -> Invoice:
    if via == "staff":
        require(user, "proformas.manage")
    if q.status == "accepted":
        raise Conflict("این پیش‌فاکتور قبلاً پذیرفته شده است")
    _ensure_sendable(q)
    latest = await latest_in_series(session, q)
    if latest.id != q.id:
        raise Conflict("این نسخه از پیش‌فاکتور جایگزین شده است")
    if q.status in ("rejected", "expired", "superseded"):
        raise Conflict("این پیش‌فاکتور دیگر قابل پذیرش نیست")
    if q.valid_until and q.valid_until < jalali.tehran_today():
        raise Conflict("اعتبار این پیش‌فاکتور تمام شده است")
    q.status, q.accepted_at, q.accepted_via = "accepted", utcnow(), via
    q.accepted_name = name or (user.full_name if user is not None else None)
    q.accepted_mobile = mobile
    inv = await create_invoice(session, user=None, item_id=q.item_id, person_id=q.person_id, company_id=q.company_id,
                               quote=q, issue=True, owner_id=q.owner_id)
    inv.created_by = _uid(user) or q.created_by
    q.invoice_id = inv.id
    item = await session.get(PipelineItem, q.item_id) if q.item_id else None
    if item is not None and item.kind == "deal":
        if item.status == "open":
            await _sync_deal_lines(session, item, q)
        if q.payment_plan:
            await create_schedule(session, item, **_plan_args(q.payment_plan, inv.total), invoice=inv, user=None)
        st = await get_billing(session)
        if st.accept_is_won and item.status == "open":
            await pipe.mark_won(session, item, user=None, planned_action="keep")
    if q.owner_id:
        from app.modules.identity.models import User
        owner = await session.get(User, q.owner_id)
        if owner:
            await notify(session, owner, "related", f"پیش‌فاکتور {q.number} پذیرفته شد",
                         f"فاکتور {inv.number} صادر شد", link=f"/finance/invoices/{inv.id}")
    emit(session, "quote.accepted", "quotes", q.id, {"number": q.number, "invoice_id": inv.id, "via": via})
    await session.flush()
    return inv


async def _sync_deal_lines(session, item: PipelineItem, q: Quote):
    """The accepted version is what the customer agreed to: the deal's lines become its lines."""
    cur = [(str(ln.product_id), ln.title_snapshot, float(ln.qty), ln.unit_price) for ln in await pipe.get_lines(session, item.id)]
    new = [(ln.get("product_id"), ln["title"], ln["qty"], ln["unit_price"]) for ln in q.lines]
    if cur != new:
        await pipe.set_lines(session, item, [{"product_id": ln.get("product_id"), "title": ln["title"], "qty": ln["qty"],
                                               "unit_price": ln["unit_price"], "discount_type": ln["discount_type"],
                                               "discount_value": ln["discount_value"],
                                               "tax_percent": ln["tax_percent"]} for ln in q.lines])
    if item.amount != q.total:
        item.amount, item.amount_manual = q.total, True


# ---- OTP for the public accept page ----

OTP_TTL = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5
OTP_COOLDOWN = timedelta(seconds=60)


def _hash(code: str, q: Quote) -> str:
    return hashlib.sha256(f"{code}:{q.id}:{q.public_token}".encode()).hexdigest()


async def issue_otp(session, q: Quote, name: str, mobile: str) -> str:
    mobile = normalize_phone(mobile)
    if not (name or "").strip() or len(mobile) != 11 or not mobile.startswith("09"):
        raise Conflict("نام و شماره موبایل معتبر وارد کنید")
    recent = (await session.execute(select(QuoteOtp).where(QuoteOtp.quote_id == q.id, QuoteOtp.mobile == mobile)
                                    .order_by(QuoteOtp.created_at.desc()).limit(1))).scalar_one_or_none()
    if recent and utcnow() - recent.created_at < OTP_COOLDOWN:
        raise Conflict("کد تازه‌ای همین چند لحظه پیش ارسال شد؛ کمی صبر کنید")
    code = f"{secrets.randbelow(900000) + 100000}"
    session.add(QuoteOtp(quote_id=q.id, mobile=mobile, name=name.strip(), code_hash=_hash(code, q),
                         expires_at=utcnow() + OTP_TTL))
    await session.flush()
    for fn in SMS_SENDERS:
        await fn(session, mobile, f"کد تأیید پیش‌فاکتور فرازهنر: {code}")
    return code


async def check_otp(session, q: Quote, mobile: str, code: str) -> QuoteOtp:
    mobile = normalize_phone(mobile)
    otp = (await session.execute(select(QuoteOtp).where(QuoteOtp.quote_id == q.id, QuoteOtp.mobile == mobile,
                                                        QuoteOtp.used.is_(False)).order_by(
        QuoteOtp.created_at.desc()).limit(1))).scalar_one_or_none()
    if otp is None or otp.expires_at < utcnow():
        raise Conflict("کد منقضی شده است؛ کد تازه بگیرید")
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        raise Conflict("تعداد تلاش‌ها زیاد بود؛ کد تازه بگیرید")
    otp.attempts += 1
    if not secrets.compare_digest(otp.code_hash, _hash(str(code).strip(), q)):
        await session.flush()
        raise Conflict("کد وارد‌شده درست نیست")
    otp.used = True
    await session.flush()
    return otp


# ======================= payments =======================

def _plan_args(plan: dict, total: int) -> dict:
    return {"count": int(plan.get("count") or 1), "first_due": date.fromisoformat(plan["first_due"]),
            "interval_days": int(plan.get("interval_days") or 30), "amounts": plan.get("amounts"),
            "down_payment": int(plan.get("down_payment") or 0), "total": total,
            "down_payment_due": date.fromisoformat(plan["down_payment_due"]) if plan.get("down_payment_due") else None}


def split_amounts(total: int, count: int, amounts: list[int] | None = None, down_payment: int = 0) -> list[int]:
    """Equal split (the last installment absorbs the remainder) or custom amounts that must add up."""
    rest = total - down_payment
    if rest < 0:
        raise Conflict("پیش‌پرداخت از مبلغ کل بیشتر است")
    if amounts:
        if len(amounts) != count:
            raise Conflict("تعداد مبلغ‌ها با تعداد اقساط یکی نیست")
        if sum(amounts) != rest:
            raise Conflict("جمع مبلغ اقساط با مبلغ باقی‌مانده برابر نیست")
        return [int(a) for a in amounts]
    if count < 1:
        raise Conflict("تعداد اقساط باید دست‌کم یک باشد")
    base = rest // count
    out = [base] * count
    out[-1] += rest - base * count
    return out


async def create_payment(session, *, item_id=None, invoice_id=None, amount: int, due_date: date | None = None,
                         installment_no=None, owner_id=None, method=None, note=None, user=None,
                         paid_now: bool = False, reference=None) -> Payment:
    if int(amount) <= 0:
        raise Conflict("مبلغ پرداخت باید بیشتر از صفر باشد")
    item = await session.get(PipelineItem, item_id) if item_id else None
    if invoice_id is None and item_id:
        inv = await active_invoice_for(session, item_id)
        invoice_id = inv.id if inv else None
    p = Payment(item_id=item_id, invoice_id=invoice_id, amount=int(amount), due_date=due_date,
                installment_no=installment_no, status="scheduled", method=method, note=note, created_by=_uid(user),
                owner_id=owner_id or (item.owner_id if item else _uid(user)))
    session.add(p)
    await session.flush()
    if paid_now:
        await mark_paid(session, p, user=user, method=method or "cash", reference=reference)
    else:
        await ensure_reminder(session, p)
    return p


async def create_schedule(session, item: PipelineItem, *, count: int, first_due: date, interval_days: int = 30,
                          amounts=None, down_payment: int = 0, total: int | None = None, invoice: Invoice | None = None,
                          down_payment_due: date | None = None, user=None, owner_id=None) -> list[Payment]:
    """The multi-step payment wizard (6.2.5)."""
    total = int(total if total is not None else item.amount)
    existing = (await session.execute(select(func.count()).select_from(Payment).where(
        Payment.item_id == item.id, Payment.status.in_(("scheduled", "overdue", "paid"))))).scalar_one()
    if existing and user is not None:
        raise Conflict("این معامله از قبل پرداخت ثبت‌شده دارد؛ ابتدا آن‌ها را لغو کنید")
    parts = split_amounts(total, count, amounts, down_payment)
    inv_id = invoice.id if invoice else None
    if inv_id is None:
        inv = await active_invoice_for(session, item.id)
        inv_id = inv.id if inv else None
    out, no = [], 1
    if down_payment:
        out.append(await create_payment(session, item_id=item.id, invoice_id=inv_id, amount=down_payment,
                                        due_date=down_payment_due or jalali.tehran_today(), installment_no=0,
                                        owner_id=owner_id, user=user, note="پیش‌پرداخت"))
    for i, a in enumerate(parts):
        due = first_due + timedelta(days=interval_days * i)
        out.append(await create_payment(session, item_id=item.id, invoice_id=inv_id, amount=a, due_date=due,
                                        installment_no=no, owner_id=owner_id, user=user))
        no += 1
    return out


async def mark_paid(session, p: Payment, *, user=None, method: str | None = None, reference: str | None = None,
                    paid_at: datetime | None = None, cheque_no=None, cheque_date=None) -> Payment:
    """Needs `payments.approve`; otherwise the payment waits in the approval queue (6.2.5)."""
    if p.status == "paid":
        raise Conflict("این پرداخت قبلاً ثبت شده است")
    if p.status == "cancelled":
        raise Conflict("این پرداخت لغو شده است")
    if method and method not in ("cash", "card_to_card", "pos", "gateway", "cheque", "marketplace"):
        raise Conflict("روش پرداخت نامعتبر است")
    if method == "cheque" and not (cheque_no or p.cheque_no):
        raise Conflict("شماره چک را وارد کنید")
    p.cheque_no = cheque_no or p.cheque_no
    p.cheque_date = cheque_date or p.cheque_date
    if user is None or can(user, "payments.approve"):
        p.status, p.paid_at = "paid", paid_at or utcnow()
        p.method = method or p.method or "cash"
        p.reference = reference or p.reference
        p.approved_by = _uid(user)
        p.claimed_by = p.claimed_at = None
        await session.flush()
        await after_payment_change(session, p)
        emit(session, "payment.paid", "payments", p.id, {"amount": p.amount, "item_id": p.item_id})
    else:
        p.claimed_by, p.claimed_at = user.id, utcnow()
        p.claimed_method, p.claimed_reference = method or "cash", reference
        await session.flush()
        for m in [u for u in await _all_users(session) if can(u, "payments.approve")]:
            if m.id != user.id:
                await notify(session, m, "system", "پرداخت در انتظار تأیید",
                             f"{user.full_name} پرداخت {jalali.fa_digits(f'{p.amount:,}')} ریالی را ثبت کرد",
                             link=f"/finance?tab=payments&status=pending")
        emit(session, "payment.approval_requested", "payments", p.id, {"amount": p.amount})
    return p


async def _all_users(session):
    from app.modules.identity.models import User
    return (await session.execute(select(User).where(User.is_active.is_(True)))).scalars().all()


async def approve_payment(session, p: Payment, user) -> Payment:
    require(user, "payments.approve")
    if p.status == "paid" or not p.claimed_by:
        raise Conflict("این پرداخت در انتظار تأیید نیست")
    p.status, p.paid_at = "paid", p.claimed_at or utcnow()
    p.method, p.reference = p.claimed_method or p.method or "cash", p.claimed_reference or p.reference
    p.approved_by = user.id
    claimer = p.claimed_by
    p.claimed_by = p.claimed_at = None
    await session.flush()
    await after_payment_change(session, p)
    emit(session, "payment.paid", "payments", p.id, {"amount": p.amount, "item_id": p.item_id})
    if claimer and claimer != user.id:
        from app.modules.identity.models import User
        c = await session.get(User, claimer)
        if c:
            await notify(session, c, "system", "پرداخت شما تأیید شد", None)
    return p


async def reject_claim(session, p: Payment, user):
    require(user, "payments.approve")
    p.claimed_by = p.claimed_at = p.claimed_method = p.claimed_reference = None
    await session.flush()


async def set_bounced(session, p: Payment, user=None):
    if p.status != "paid":
        raise Conflict("فقط پرداخت ثبت‌شده برگشت می‌خورد")
    p.status, p.approved_by = "bounced", None
    await session.flush()
    await after_payment_change(session, p)
    emit(session, "payment.bounced", "payments", p.id, {"amount": p.amount, "item_id": p.item_id})


async def cancel_payment(session, p: Payment, user=None):
    if p.status == "paid":
        raise Conflict("پرداخت ثبت‌شده را ابتدا برگشت دهید")
    p.status = "cancelled"
    await session.flush()
    await _close_reminder(session, p)
    await after_payment_change(session, p)


async def after_payment_change(session, p: Payment):
    if p.invoice_id:
        inv = await session.get(Invoice, p.invoice_id)
        if inv:
            await recompute_invoice(session, inv)
    if p.item_id:
        await recompute_item_payment(session, p.item_id)
    if p.status == "paid":
        await _close_reminder(session, p)


async def recompute_item_payment(session, item_id) -> str:
    """6.3.6: paid if paid sum >= deal amount, partial if > 0, else unpaid."""
    item = await session.get(PipelineItem, item_id)
    if item is None:
        return "unpaid"
    paid = int((await session.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.item_id == item_id, Payment.status == "paid"))).scalar_one())
    status = "paid" if paid > 0 and paid >= int(item.amount or 0) else ("partial" if paid > 0 else "unpaid")
    if item.payment_status != status:
        item.payment_status = status
        await session.flush()
    return status


# ---- reminders and overdue (6.3.7) ----

def reminder_date(due: date, st: BillingSettings) -> date:
    return due - timedelta(days=int(st.reminder_before) * (7 if st.reminder_unit == "weeks" else 1))


async def _payment_type_id(session):
    from app.modules.activities.models import ActivityType
    return (await session.execute(select(ActivityType.id).where(ActivityType.name == "پیگیری واریزی"))).scalar_one_or_none()


async def ensure_reminder(session, p: Payment, today: date | None = None, st: BillingSettings | None = None) -> bool:
    """Creates the «پیگیری واریزی» activity when today has reached due - N. Exactly one per payment."""
    from app.modules.activities import service as act
    today = today or jalali.tehran_today()
    st = st or await get_billing(session)
    if p.status not in ("scheduled", "overdue") or p.due_date is None or p.reminder_activity_id:
        return False
    if today < reminder_date(p.due_date, st) or today > p.due_date:
        return False
    type_id = await _payment_type_id(session)
    if type_id is None:
        return False
    item = await session.get(PipelineItem, p.item_id) if p.item_id else None
    owner = st.reminder_user_id or p.owner_id or (item.owner_id if item else None)
    if owner is None:
        return False
    no = f"قسط {jalali.fa_digits(p.installment_no)}" if p.installment_no else "پرداخت"
    a = await act.create_activity(
        session, type_id=type_id, due_date=today, owner_id=owner, source="payment",
        title=f"پیگیری واریزی {no} — سررسید {jalali.format_jalali_date(p.due_date)}",
        description=f"مبلغ {jalali.fa_digits(f'{p.amount:,}')} ریال",
        item_id=p.item_id, person_id=item.person_id if item else None,
        company_id=item.company_id if item else None)
    p.reminder_activity_id = a.id
    if st.reminder_sms_enabled and item is not None and item.person_id and not p.reminder_sms_at:
        p.reminder_sms_at = utcnow()
        emit(session, "sms.requested", "payments", p.id,
             {"kind": "payment_reminder", "person_id": item.person_id, "item_id": item.id, "amount": p.amount,
              "due_date": p.due_date.isoformat(), "template_id": st.reminder_sms_template_id})
    await session.flush()
    return True


async def _close_reminder(session, p: Payment):
    if not p.reminder_activity_id:
        return
    from app.modules.activities.models import Activity
    a = await session.get(Activity, p.reminder_activity_id)
    if a is not None and not a.done and a.deleted_at is None:
        a.deleted_at = utcnow()
        await session.flush()
        from app.modules.activities import service as act
        await act.recompute_items(session, [i for i in (a.item_id,) if i])


async def run_payment_automation(session, today: date | None = None) -> dict:
    """Nightly: reminder activities exactly N days before due, then overdue the day after due."""
    today = today or jalali.tehran_today()
    st = await get_billing(session)
    made = overdue = 0
    for p in (await session.execute(select(Payment).where(Payment.status.in_(("scheduled", "overdue")),
                                                          Payment.due_date.is_not(None)))).scalars().all():
        if await ensure_reminder(session, p, today, st):
            made += 1
        if p.status == "scheduled" and p.due_date < today and not p.claimed_by:
            p.status = "overdue"
            overdue += 1
            if not p.overdue_notified_at:
                p.overdue_notified_at = utcnow()
                if p.owner_id:
                    from app.modules.identity.models import User
                    o = await session.get(User, p.owner_id)
                    if o:
                        await notify(session, o, "related", "پرداخت عقب‌افتاد",
                                     f"سررسید {jalali.format_jalali_date(p.due_date)} گذشته است",
                                     link=f"/deals/{p.item_id}" if p.item_id else None)
                emit(session, "payment.overdue", "payments", p.id, {"item_id": p.item_id, "amount": p.amount})
    expired = await expire_quotes(session, today)
    await session.flush()
    return {"reminders": made, "overdue": overdue, "expired_quotes": expired}
