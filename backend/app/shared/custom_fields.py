"""Custom fields (SPEC 2.2).

Definitions live in custom_field_defs; values live in each entity row's `custom` JSONB
keyed by definition id. A Pydantic model is built at runtime from the active defs and
validates `custom` on every write. Each def is registered in the filter registry.
"""
from datetime import date
import re
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError, create_model, field_validator
from sqlalchemy import BigInteger, Boolean, Date, Numeric, String, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.shared import filter_engine as fe
from app.shared.models import CustomFieldDef
from app.shared.search import normalize_phone

ENTITIES = ("person", "company", "deal", "case", "product", "activity")
TYPES = ("text", "long_text", "number", "money", "date", "select", "multi_select", "user", "phone",
         "email", "url", "checkbox", "file")
TYPE_LABELS = {
    "text": "متن کوتاه", "long_text": "متن بلند", "number": "عدد", "money": "مبلغ", "date": "تاریخ",
    "select": "انتخابی", "multi_select": "چندانتخابی", "user": "کاربر", "phone": "تلفن", "email": "ایمیل",
    "url": "آدرس اینترنتی", "checkbox": "تیک", "file": "فایل",
}
# custom type -> filter-engine type
FILTER_TYPE = {"text": "text", "long_text": "text", "phone": "text", "email": "text", "url": "text",
               "number": "number", "money": "money", "date": "date", "select": "enum",
               "multi_select": "tags", "user": "user", "checkbox": "bool"}


class CustomFieldError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def slugify(label: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return s or "field"


def _py_type(d: CustomFieldDef):
    t = d.type
    opts = [o["value"] if isinstance(o, dict) else o for o in (d.options or [])]
    if t in ("text", "long_text", "url", "file"):
        return str
    if t == "phone":
        return str
    if t == "email":
        return EmailStr
    if t in ("number",):
        return float
    if t == "money":
        return int
    if t == "date":
        return date
    if t == "checkbox":
        return bool
    if t == "user":
        return uuid.UUID
    if t == "select":
        return str
    if t == "multi_select":
        return list[str]
    raise ValueError(t)


def build_validator(defs: list[CustomFieldDef]) -> type[BaseModel]:
    fields = {}
    validators = {}
    for d in defs:
        if d.deleted_at is not None:
            continue
        py = _py_type(d)
        fields[str(d.id)] = (py if d.required else py | None, ... if d.required else None)
        opts = {o["value"] if isinstance(o, dict) else o for o in (d.options or [])}
        if d.type in ("select", "multi_select") and opts:
            def check(v, _opts=opts, _label=d.label):
                vals = v if isinstance(v, list) else [v]
                for x in vals:
                    if x is not None and x not in _opts:
                        raise ValueError(f"گزینه «{x}» برای «{_label}» مجاز نیست")
                return v
            validators[f"v_{d.id.hex}"] = field_validator(str(d.id))(check)
        if d.type == "phone":
            validators[f"p_{d.id.hex}"] = field_validator(str(d.id))(lambda v: normalize_phone(v) if v else v)
    model = create_model("CustomValues", __config__=ConfigDict(extra="forbid", strict=False),
                         __validators__=validators, **fields)
    return model


def validate_custom(defs: list[CustomFieldDef], values: dict | None, pipeline_id=None) -> dict:
    """Validates and returns a JSON-serialisable dict. Defs limited to other pipelines are skipped."""
    active = [d for d in defs if d.deleted_at is None and (not d.pipeline_ids or pipeline_id in d.pipeline_ids)]
    labels = {str(d.id): d.label for d in active}
    try:
        obj = build_validator(active)(**(values or {}))
    except ValidationError as e:
        errs = {}
        for err in e.errors():
            k = str(err["loc"][0]) if err["loc"] else "_"
            msg = err["msg"].removeprefix("Value error, ")
            if err["type"] == "missing":
                msg = "این فیلد اجباری است"
            elif err["type"] == "extra_forbidden":
                msg = "فیلد ناشناخته"
            errs[labels.get(k, k)] = msg
        raise CustomFieldError(errs) from e
    return obj.model_dump(mode="json", exclude_none=True)


async def defs_for(session: AsyncSession, entity: str, include_deleted=False) -> list[CustomFieldDef]:
    stmt = select(CustomFieldDef).where(CustomFieldDef.entity == entity)
    if not include_deleted:
        stmt = stmt.where(CustomFieldDef.deleted_at.is_(None))
    return (await session.execute(stmt.order_by(CustomFieldDef.order, CustomFieldDef.created_at))).scalars().all()


# ---------- registration into the filter engine ----------

def filter_field_for(d: CustomFieldDef, model, group: str = "") -> fe.FieldDef | None:
    ft = FILTER_TYPE.get(d.type)
    if ft is None:
        return None
    key = str(d.id)

    def expr(m=model, k=key, t=ft):
        raw = m.custom[k]
        if t == "text" or t == "enum":
            return raw.astext
        if t in ("number",):
            return cast(raw.astext, Numeric)
        if t == "money":
            return cast(raw.astext, BigInteger)
        if t == "date":
            return cast(raw.astext, Date)
        if t == "bool":
            return cast(raw.astext, Boolean)
        if t == "user":
            from sqlalchemy.dialects.postgresql import UUID
            return cast(raw.astext, UUID(as_uuid=True))
        if t == "tags":
            return func.array(select(func.jsonb_array_elements_text(raw)).scalar_subquery())
        return raw.astext

    options = [{"value": o["value"] if isinstance(o, dict) else o,
                "label": o.get("label", o["value"]) if isinstance(o, dict) else o} for o in (d.options or [])]
    return fe.FieldDef(key=f"{d.entity}.custom.{d.key}", label=d.label, type=ft, expr=expr,
                       options=options or None, group=group)


def register_defs(entity_name: str, defs: list[CustomFieldDef], model, group: str = ""):
    if entity_name not in fe.REGISTRY:
        return
    ent = fe.REGISTRY[entity_name]
    for k in [k for k in ent.fields if ".custom." in k]:
        ent.fields.pop(k)
    for d in defs:
        if d.deleted_at is None:
            fd = filter_field_for(d, model, group)
            if fd:
                fe.register_field(entity_name, fd)


# ---------- service: create / update / reorder / delete / restore / change type ----------

async def create_def(session: AsyncSession, entity: str, label: str, type_: str, **kw) -> CustomFieldDef:
    if entity not in ENTITIES:
        raise CustomFieldError({"entity": "موجودیت نامعتبر"})
    if type_ not in TYPES:
        raise CustomFieldError({"type": "نوع نامعتبر"})
    key = kw.pop("key", None) or slugify(label)
    existing = {d.key for d in await defs_for(session, entity, include_deleted=True)}
    base, i = key, 2
    while key in existing:
        key, i = f"{base}_{i}", i + 1
    order = kw.pop("order", None)
    if order is None:
        order = len(existing)
    d = CustomFieldDef(entity=entity, key=key, label=label, type=type_, order=order, **kw)
    session.add(d)
    await session.flush()
    return d


async def reorder(session: AsyncSession, entity: str, ids_in_order: list[uuid.UUID]):
    defs = {d.id: d for d in await defs_for(session, entity)}
    for i, did in enumerate(ids_in_order):
        if did in defs:
            defs[did].order = i


async def soft_delete(session: AsyncSession, d: CustomFieldDef):
    d.deleted_at = utcnow()


async def restore(session: AsyncSession, d: CustomFieldDef):
    d.deleted_at = None


def _converts(value, new_type: str, options: list | None) -> bool:
    try:
        tmp = CustomFieldDef(id=uuid.uuid4(), entity="x", key="k", label="k", type=new_type,
                             options=options or [], required=False)
        validate_custom([tmp], {str(tmp.id): value})
        return True
    except CustomFieldError:
        return False


async def change_type(session: AsyncSession, d: CustomFieldDef, new_type: str, table: str,
                      options: list | None = None) -> int:
    """Allowed only when every stored value converts; otherwise raise with the bad count.
    `table` is the entity table holding `custom` (passed by the owning module)."""
    if not re.fullmatch(r"[a-z_]+", table):
        raise ValueError("invalid table")
    rows = (await session.execute(
        text(f"SELECT custom -> :k AS v FROM {table} WHERE custom ? :k"), {"k": str(d.id)})).all()
    bad = sum(1 for (v,) in rows if v is not None and not _converts(v, new_type, options))
    if bad:
        raise CustomFieldError({"type": f"{bad} مقدار موجود به نوع جدید تبدیل نمی‌شود"})
    d.type = new_type
    if options is not None:
        d.options = options
    return len(rows)
