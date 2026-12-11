"""Module 6 registrations: entity names, product import, visibility helper for documents."""
from sqlalchemy import or_, select

from app.core.visibility import visible
from app.modules.billing.models import Invoice, Payment, Product, ProductGroup, Quote
from app.modules.pipelines.models import PipelineItem
from app.shared.entities import register_entity_name
from app.shared.io import ImportField, ImportSpec, RowError, register_importer
from app.shared.search import normalize_fa

for k, v in (("products", "محصول"), ("product_groups", "گروه محصول"), ("quotes", "پیش‌فاکتور"),
             ("invoices", "فاکتور"), ("payments", "پرداخت"), ("billing_settings", "تنظیمات مالی")):
    register_entity_name(k, v)


def visible_docs(stmt, user, Model):
    """A document is visible with its deal (deal visibility level), to its creator and owner, and always
    when it has no deal."""
    sub = visible(select(PipelineItem.id), user, "deal", PipelineItem)
    return stmt.where(or_(Model.item_id.is_(None), Model.item_id.in_(sub), Model.created_by == user.id,
                          Model.owner_id == user.id))


def visible_payments(stmt, user):
    sub = visible(select(PipelineItem.id), user, "deal", PipelineItem)
    return stmt.where(or_(Payment.item_id.is_(None), Payment.item_id.in_(sub), Payment.created_by == user.id,
                          Payment.owner_id == user.id))


PRODUCT_FIELDS = [
    ImportField("code", "کد کالا", ("code", "کد", "sku"), required=True),
    ImportField("title", "عنوان", ("title", "name", "نام", "نام کالا"), required=True),
    ImportField("group", "گروه", ("group", "دسته", "category")),
    ImportField("unit", "واحد", ("unit",)),
    ImportField("price", "قیمت", ("price", "قیمت فروش")),
    ImportField("cost_price", "قیمت تمام‌شده", ("cost", "cost price")),
    ImportField("tax_percent", "مالیات (٪)", ("tax", "vat")),
    ImportField("description", "توضیحات", ("description", "desc")),
    ImportField("stock_tehran", "موجودی تهران", ("stock", "موجودی")),
    ImportField("stock_isfahan", "موجودی اصفهان", ()),
    ImportField("dkp", "کد دیجی‌کالا (DKP)", ("dkp",)),
]


def _num(v, name):
    if v in (None, ""):
        return None
    try:
        return float(normalize_fa(str(v)).replace(",", "").replace("٬", ""))
    except ValueError as e:
        raise RowError(f"«{name}» عدد معتبر نیست") from e


async def _product_row(session, vals, opts, job) -> str:
    from app.modules.billing import service as svc
    code = (vals.get("code") or "").strip()
    if not code or not (vals.get("title") or "").strip():
        raise RowError("کد و عنوان لازم است")
    gid = None
    if vals.get("group"):
        name = vals["group"].strip()
        g = (await session.execute(select(ProductGroup).where(ProductGroup.name == name))).scalars().first()
        if g is None:
            g = ProductGroup(name=name)
            session.add(g)
            await session.flush()
        gid = g.id
    data = {"title": vals["title"].strip(), "unit": vals.get("unit") or "عدد", "description": vals.get("description"),
            "group_id": gid}
    for k in ("price", "cost_price", "tax_percent"):
        n = _num(vals.get(k), k)
        if n is not None:
            data[k] = int(n) if k != "tax_percent" else n
    if vals.get("dkp"):
        data["marketplace_codes"] = {"digikala": vals["dkp"].strip()}
    existing = (await session.execute(select(Product).where(Product.code == code))).scalar_one_or_none()
    if existing is not None:
        if opts.get("on_match", "skip") == "skip":
            return "skipped"
        await svc.update_product(session, existing, {k: v for k, v in data.items() if v not in (None, "")})
        result = "updated"
        p = existing
    else:
        p = await svc.create_product(session, {"code": code, **data})
        p.import_job_id = job.id
        result = "new"
    for wh, key in (("tehran", "stock_tehran"), ("isfahan", "stock_isfahan")):
        n = _num(vals.get(key), key)
        if n is not None:
            await svc.adjust_stock(session, p.id, wh, new_on_hand=int(n), reason="adjustment", source="import")
    return result


async def _undo_products(session, job) -> int:
    rows = (await session.execute(select(Product).where(Product.import_job_id == job.id))).scalars().all()
    n = 0
    for p in rows:
        if await __import__("app.modules.billing.service", fromlist=["x"]).product_in_use(session, p.id):
            continue
        await session.delete(p)
        n += 1
    await session.flush()
    return n


register_importer(ImportSpec("product", "محصولات", "products.manage", PRODUCT_FIELDS, _product_row, _undo_products))
