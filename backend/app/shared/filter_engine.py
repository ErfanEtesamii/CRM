"""Filter engine (SPEC 2.1): JSON filter -> SQLAlchemy, validated against a field registry.

    {"op": "and", "items": [
        {"field": "deal.stage_id", "cmp": "in", "value": [...]},
        {"op": "or", "items": [...]},
        {"field": "deal.last_activity_done_at", "cmp": "older_than_days", "value": 7}]}

Every module registers its entity and fields; custom fields register themselves at
runtime. The compiled statement is always wrapped by tenant filter + visible().
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy import Date, DateTime, and_, cast, false, not_, or_, true
from sqlalchemy.sql import ColumnElement

from app.shared import jalali

TYPE_COMPARATORS = {
    "text": {"eq", "neq", "contains", "not_contains", "starts_with", "ends_with", "empty", "not_empty"},
    "number": {"eq", "neq", "gt", "gte", "lt", "lte", "between", "empty"},
    "money": {"eq", "neq", "gt", "gte", "lt", "lte", "between", "empty"},
    "date": {"on", "before", "after", "between", "today", "yesterday", "this_week", "this_month",
             "last_n_days", "next_n_days", "older_than_days", "empty"},
    "enum": {"in", "not_in", "empty"},
    "user": {"in", "not_in", "empty"},
    "tags": {"in", "not_in", "empty"},
    "relation": {"in", "not_in", "empty"},
    "bool": {"is"},
}
TYPE_COMPARATORS["datetime"] = TYPE_COMPARATORS["date"]

CMP_LABELS = {
    "eq": "مساوی", "neq": "مخالف", "contains": "شامل", "not_contains": "شامل نباشد", "starts_with": "شروع با",
    "ends_with": "پایان با", "empty": "خالی باشد", "not_empty": "خالی نباشد", "gt": "بزرگ‌تر از",
    "gte": "مساوی یا بیشتر از", "lt": "کوچک‌تر از", "lte": "مساوی یا کمتر از", "between": "بین",
    "on": "در تاریخ", "before": "قبل از", "after": "مساوی یا بعد از", "today": "امروز", "yesterday": "دیروز",
    "this_week": "این هفته", "this_month": "این ماه", "last_n_days": "در n روز گذشته",
    "next_n_days": "در n روز آینده", "older_than_days": "قدیمی‌تر از n روز", "in": "یکی از", "not_in": "هیچ‌کدام از",
    "is": "هست",
}


class FilterError(ValueError):
    pass


@dataclass(frozen=True)
class Join:
    key: str                      # unique name, e.g. "person"
    target: object                # model or aliased model
    onclause: Callable[[], ColumnElement]
    outer: bool = True


@dataclass
class FieldDef:
    key: str                      # "deal.amount"
    label: str                    # Persian
    type: str
    expr: Callable[[], ColumnElement]
    joins: tuple[Join, ...] = ()
    options: list | None = None   # [{value, label}] for enum
    group: str = ""               # «معامله:» «شخص:» ...

    @property
    def comparators(self) -> set[str]:
        return TYPE_COMPARATORS[self.type]


@dataclass
class EntityDef:
    name: str
    model: object
    label: str
    visibility_entity: str | None = None     # visible() key; None = not owner-scoped
    fields: dict[str, FieldDef] = field(default_factory=dict)


REGISTRY: dict[str, EntityDef] = {}
# entity -> async fn(session): refreshes runtime fields (custom fields) before use.
SYNC_HOOKS: dict[str, Callable] = {}


async def sync_entity(session, entity: str):
    hook = SYNC_HOOKS.get(entity)
    if hook is not None:
        await hook(session)


def register_entity(name: str, model, label: str, visibility_entity: str | None = None) -> EntityDef:
    ent = REGISTRY.get(name) or EntityDef(name, model, label, visibility_entity)
    REGISTRY[name] = ent
    return ent


def register_field(entity: str, fd: FieldDef):
    if fd.type not in TYPE_COMPARATORS:
        raise ValueError(fd.type)
    REGISTRY[entity].fields[fd.key] = fd


def unregister_field(entity: str, key: str):
    REGISTRY[entity].fields.pop(key, None)


@dataclass
class Ctx:
    user_id: uuid.UUID | None = None
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------- value parsing ----------------

def parse_date(v) -> date:
    """Accepts ISO 'YYYY-MM-DD' or Jalali 'YYYY/MM/DD' / 'YYYY-MM-DD' with year < 1700."""
    if isinstance(v, datetime):
        return v.astimezone(jalali.TEHRAN).date()
    if isinstance(v, date):
        return v
    if not isinstance(v, str):
        raise FilterError("تاریخ نامعتبر است")
    from app.shared.search import normalize_fa
    s = normalize_fa(v).replace("/", "-")
    try:
        y, m, d = (int(x) for x in s[:10].split("-"))
    except ValueError as e:
        raise FilterError("تاریخ نامعتبر است") from e
    if y < 1700:
        return jalali.from_jalali(y, m, d)
    return date(y, m, d)


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            return int(str(v))
        except ValueError as e:
            raise FilterError("عدد نامعتبر است") from e
    return v


def _int(v) -> int:
    n = _num(v)
    if n < 0:
        raise FilterError("عدد باید مثبت باشد")
    return int(n)


# ---------------- compile ----------------

def _date_range(col, start: date, end_inclusive: date, is_datetime: bool):
    if is_datetime:
        a, b = jalali.local_range_utc(start, end_inclusive)
        return and_(col >= a, col < b)
    return and_(col >= start, col <= end_inclusive)


def _leaf(fd: FieldDef, cmp: str, value, ctx: Ctx):
    if cmp not in fd.comparators:
        raise FilterError(f"شرط «{cmp}» برای فیلد «{fd.label}» مجاز نیست")
    col = fd.expr()
    t = fd.type

    if cmp == "empty":
        if t == "text":
            return or_(col.is_(None), col == "")
        if t == "tags":
            return or_(col.is_(None), col == [])
        return col.is_(None)

    if t == "text":
        v = "" if value is None else str(value)
        esc = v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return {
            "eq": lambda: col == v,
            "neq": lambda: or_(col != v, col.is_(None)),
            "contains": lambda: col.ilike(f"%{esc}%", escape="\\"),
            "not_contains": lambda: or_(not_(col.ilike(f"%{esc}%", escape="\\")), col.is_(None)),
            "starts_with": lambda: col.ilike(f"{esc}%", escape="\\"),
            "ends_with": lambda: col.ilike(f"%{esc}", escape="\\"),
            "not_empty": lambda: and_(col.is_not(None), col != ""),
        }[cmp]()

    if t in ("number", "money"):
        if cmp == "between":
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                raise FilterError("برای «بین» دو مقدار لازم است")
            return col.between(_num(value[0]), _num(value[1]))
        v = _num(value)
        return {"eq": col == v, "neq": or_(col != v, col.is_(None)), "gt": col > v, "gte": col >= v,
                "lt": col < v, "lte": col <= v}[cmp]

    if t in ("date", "datetime"):
        is_dt = t == "datetime"
        today = jalali.tehran_today(ctx.now)
        if cmp == "older_than_days":
            n = _int(value)
            if is_dt:
                return col < ctx.now - timedelta(days=n)
            return col < today - timedelta(days=n)
        if cmp == "today":
            return _date_range(col, today, today, is_dt)
        if cmp == "yesterday":
            y = today - timedelta(days=1)
            return _date_range(col, y, y, is_dt)
        if cmp == "this_week":
            ws = jalali.week_start(today)
            return _date_range(col, ws, ws + timedelta(days=6), is_dt)
        if cmp == "this_month":
            a, b = jalali.month_bounds(today)
            return _date_range(col, a, b, is_dt)
        if cmp == "last_n_days":
            n = _int(value)
            return _date_range(col, today - timedelta(days=max(n - 1, 0)), today, is_dt)
        if cmp == "next_n_days":
            n = _int(value)
            return _date_range(col, today, today + timedelta(days=max(n - 1, 0)), is_dt)
        if cmp == "between":
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                raise FilterError("برای «بین» دو تاریخ لازم است")
            return _date_range(col, parse_date(value[0]), parse_date(value[1]), is_dt)
        d = parse_date(value)
        if cmp == "on":
            return _date_range(col, d, d, is_dt)
        if cmp == "before":
            return col < (jalali.local_day_start_utc(d) if is_dt else d)
        if cmp == "after":   # «مساوی یا بعد از»
            return col >= (jalali.local_day_start_utc(d) if is_dt else d)

    if t in ("enum", "user", "relation", "tags"):
        vals = value if isinstance(value, (list, tuple)) else [value]
        vals = [ctx.user_id if v == "me" else v for v in vals]
        if t in ("user", "relation"):
            try:
                vals = [v if isinstance(v, uuid.UUID) else uuid.UUID(str(v)) for v in vals]
            except ValueError as e:
                raise FilterError("شناسه نامعتبر است") from e
        if t == "enum" and fd.options:
            allowed = {o["value"] for o in fd.options}
            bad = [v for v in vals if v not in allowed]
            if bad:
                raise FilterError(f"مقدار نامعتبر برای «{fd.label}»")
        if t == "tags":
            ov = col.overlap(list(vals))
            return ov if cmp == "in" else or_(not_(ov), col.is_(None))
        inn = col.in_(vals)
        return inn if cmp == "in" else or_(not_(inn), col.is_(None))

    if t == "bool":
        if not isinstance(value, bool):
            raise FilterError("مقدار بله/خیر لازم است")
        return col.is_(true()) if value else or_(col.is_(false()), col.is_(None))

    raise FilterError("شرط نامعتبر")  # pragma: no cover


def compile_filter(node: dict | None, entity: str, ctx: Ctx | None = None):
    """Returns (where_clause, ordered list of joins). Unknown fields raise FilterError."""
    ctx = ctx or Ctx()
    if entity not in REGISTRY:
        raise FilterError(f"موجودیت ناشناخته: {entity}")
    ent = REGISTRY[entity]
    joins: dict[str, Join] = {}

    def walk(n, depth=0):
        if depth > 10:
            raise FilterError("فیلتر بیش از حد تودرتو است")
        if not isinstance(n, dict):
            raise FilterError("ساختار فیلتر نامعتبر است")
        if "op" in n:
            op = n["op"]
            if op not in ("and", "or"):
                raise FilterError("عملگر باید and یا or باشد")
            parts = [walk(i, depth + 1) for i in n.get("items", [])]
            if not parts:
                return true()
            return and_(*parts) if op == "and" else or_(*parts)
        key = n.get("field")
        fd = ent.fields.get(key)
        if fd is None:
            raise FilterError(f"فیلد ناشناخته: {key}")
        for j in fd.joins:
            joins.setdefault(j.key, j)
        return _leaf(fd, n.get("cmp"), n.get("value"), ctx)

    clause = walk(node) if node else true()
    return clause, list(joins.values())


def apply_filter(stmt, node: dict | None, entity: str, user=None, ctx: Ctx | None = None):
    """Compile, add joins once, then tenant filter and visible()."""
    from app.core.context import current_tenant_id
    from app.core.visibility import visible
    ent = REGISTRY[entity]
    ctx = ctx or Ctx(user_id=getattr(user, "id", None))
    clause, joins = compile_filter(node, entity, ctx)
    for j in joins:
        stmt = stmt.join(j.target, j.onclause(), isouter=j.outer)
    stmt = stmt.where(clause)
    if hasattr(ent.model, "tenant_id"):
        stmt = stmt.where(ent.model.tenant_id == current_tenant_id())
    if hasattr(ent.model, "deleted_at"):
        stmt = stmt.where(ent.model.deleted_at.is_(None))
    if user is not None and ent.visibility_entity:
        stmt = visible(stmt, user, ent.visibility_entity, ent.model)
    return stmt


def describe(node: dict, entity: str) -> list[str]:
    """Persian chips for the UI, e.g. «تاریخ ثبت معامله مساوی یا بعد از ۱۴۰۵/۰۹/۰۱»."""
    ent = REGISTRY[entity]
    out = []

    def walk(n):
        if "op" in n:
            for i in n.get("items", []):
                walk(i)
            return
        fd = ent.fields[n["field"]]
        v = n.get("value")
        if fd.type in ("date", "datetime") and isinstance(v, str):
            v = jalali.format_jalali_date(parse_date(v))
        elif isinstance(v, list):
            v = "، ".join(map(str, v))
        txt = f"{fd.label} {CMP_LABELS.get(n['cmp'], n['cmp'])}"
        if v not in (None, "") and n["cmp"] not in ("today", "yesterday", "this_week", "this_month", "empty", "not_empty"):
            txt += f" {jalali.fa_digits(v)}"
        out.append(txt)

    walk(node)
    return out


def registry_for_ui(entity: str) -> list[dict]:
    ent = REGISTRY[entity]
    return [{"key": f.key, "label": f.label, "type": f.type, "group": f.group,
             "comparators": sorted(f.comparators), "options": f.options} for f in ent.fields.values()]
