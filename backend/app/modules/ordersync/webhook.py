"""Generic inbound order webhook, for any platform without its own adapter. The order is stored exactly like
the engine's orders (same person, products, deal description, label and follow-up checklist)."""
import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.core.context import current_tenant_id
from app.modules.ordersync import bootstrap, didar
from app.modules.pipelines.models import Tag
from app.shared.search import normalize_phone

ENGINE_SOURCES = ("tapsishop", "digikala", "digikala2", "digikala_warehouse", "basalam", "snappshop",
                  "snappshop2", "farazhonar")
# (title, activity type, due) - same rules as the engine's src/didar/scheduling.py
CHECKLIST = [("تماس جدید", "NEW_CALL", lambda reg, ship: ship - timedelta(hours=1)),
             ("پیامک 2", "SMS2", lambda reg, ship: ship - timedelta(hours=1)),
             ("پیامک 1", "SMS1", lambda reg, ship: reg + timedelta(hours=5)),
             ("ارسال محصول", "SHIP", lambda reg, ship: ship),
             ("پیامک 3", "SMS3", lambda reg, ship: ship + timedelta(days=5)),
             ("تماس رضایت", "SATISFACTION_CALL", lambda reg, ship: ship + timedelta(days=5))]


class Customer(BaseModel):
    name: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=200)
    province: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)
    address: str = Field(default="", max_length=1000)
    postal_code: str = Field(default="", max_length=20)


class Item(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    sku: str = Field(default="", max_length=300)
    quantity: float = Field(default=1, gt=0, le=100000)
    unit_price: int = Field(ge=0, le=10**14)


class Order(BaseModel):
    source: str = Field(min_length=2, max_length=30)
    source_label: str = Field(default="", max_length=80)
    order_id: str = Field(min_length=1, max_length=100)
    order_number: str = Field(default="", max_length=100)
    price_unit: str = Field(default="rial", pattern="^(rial|toman)$")
    customer: Customer = Field(default_factory=Customer)
    items: list[Item] = Field(min_length=1, max_length=100)

    @field_validator("source")
    @classmethod
    def _source(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]+", v) or v in ENGINE_SOURCES:
            raise ValueError("source must be latin letters/digits and not one of the built-in sources")
        return v

    @field_validator("order_id")
    @classmethod
    def _order_id(cls, v):
        if re.search(r"\s", v.strip()) or not v.strip():
            raise ValueError("order_id must not contain spaces")
        return v.strip()


async def store(session, order: Order) -> dict:
    ref = f"{order.source}:{order.order_id}"
    existing = await didar.find_item(session, ref)
    if existing is not None:
        return {"id": str(existing.id), "number": existing.number, "created": False}
    ids = await bootstrap.ensure(session)
    owner = await bootstrap.default_owner(session)
    c = order.customer
    code = normalize_phone(c.phone) or f"{order.source}-{order.order_id}"
    first, _, last = c.name.strip().partition(" ")
    if not last:
        first, last = (first or "مشتری"), code
    person = await didar.upsert_person(session, {
        "CustomerCode": code, "FirstName": first, "LastName": last, "MobilePhone": normalize_phone(c.phone),
        "Email": c.email, "ProvinceName": c.province, "CityName": c.city, "ZipCode": c.postal_code,
        "Addresses": {"KeyValues": [{"Value": c.address}]}}, owner_id=owner.id if owner else None)

    factor = 10 if order.price_unit == "toman" else 1
    lines = []
    for item in order.items:
        sku = item.sku.strip()
        # a bare number is not a reliable catalogue code (same rule as the engine)
        product = await didar.upsert_product(session, {
            "Code": sku if sku and not sku.isdigit() else item.title.strip(), "Title": item.title,
            "UnitPrice": item.unit_price * factor, "ProductCategoryId": ids["DIDAR_DEFAULT_PRODUCT_CATEGORY_ID"]})
        lines.append({"ProductId": str(product.id), "Quantity": item.quantity, "UnitPrice": item.unit_price * factor})

    label = order.source_label.strip() or order.source
    tag = (await session.execute(select(Tag).where(Tag.tenant_id == current_tenant_id(),
                                                   Tag.name == label))).scalar_one_or_none()
    if tag is None:
        tag = Tag(name=label)
        session.add(tag)
        await session.flush()
    deal = await didar.save_deal(session, {
        "Title": f"معامله {person.display_name}", "PersonId": str(person.id),
        "PipelineId": ids["DIDAR_PIPELINE_ID"], "PipelineStageId": ids["DIDAR_PIPELINE_STAGE_ID"],
        "LabelIds": [str(tag.id)],
        "Description": f"فروشگاه: {label}\nشماره سفارش: {order.order_number or order.order_id}\n"
                       f"{didar.REFERENCE_PREFIX} {ref}"}, lines)

    now = datetime.now(timezone.utc)
    for title, suffix, due in CHECKLIST:
        await didar.add_activity(session, {
            "DealId": str(deal.id), "ActivityTypeId": ids[f"DIDAR_ACTIVITY_TYPE_{suffix}_ID"], "Title": title,
            "DueDate": due(now, now + timedelta(days=2)).isoformat()})
    return {"id": str(deal.id), "number": deal.number, "created": True}
