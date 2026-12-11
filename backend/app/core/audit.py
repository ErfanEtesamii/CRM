"""Audit writer (SPEC 1.3 step 6).

A before_flush hook compares old vs new values of every audited object, converts both
to human-readable Persian display strings (foreign keys -> names, enums -> labels,
lists -> comma-joined names, attachments -> file names; never a Python repr) and inserts
one audit_logs row per object in the same transaction.
"""
from datetime import date, datetime, time
import json
import uuid
from decimal import Decimal

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.core.base import TECHNICAL_FIELDS, Base, new_id, utcnow
from app.core.context import current_actor, current_tenant_id

ACTION_VERBS = {
    "create": "ایجاد کرد", "update": "ویرایش کرد", "delete": "حذف کرد", "restore": "بازگرداند",
    "login": "وارد سیستم شد", "login_failed": "ورود ناموفق داشت", "logout": "از سیستم خارج شد",
    "export": "خروجی گرفت", "import": "اطلاعات وارد کرد", "permission_change": "دسترسی‌ها را تغییر داد",
    "deactivate": "غیرفعال کرد", "merge": "ادغام کرد", "bulk_update": "به‌صورت گروهی ویرایش کرد",
}
ACTOR_BADGES = {"user": "UI", "api": "API", "automation": "اتوماسیون", "sync": "همگام‌سازی", "system": "سیستم"}


def _model_for_table(table):
    for m in Base.registry.mappers:
        if m.local_table is table:
            return m.class_
    return None


def _ref_name(session: Session, cls, value) -> str:
    if value is None:
        return ""
    with session.no_autoflush:
        obj = session.get(cls, value)
    if obj is None:
        return "(حذف‌شده)"
    return str(getattr(obj, getattr(cls, "__display__", "name"), "") or "")


def display_value(session: Session, column, value) -> str:
    """Turn a raw column value into a readable Persian string."""
    if value is None or value == [] or value == "":
        return "—"
    info = column.info or {}
    if "labels" in info:
        if isinstance(value, list):
            return "، ".join(info["labels"].get(v, str(v)) for v in value)
        return info["labels"].get(value, str(value))
    if isinstance(value, bool):
        no, yes = info.get("bool", ("خیر", "بله"))
        return yes if value else no
    if info.get("permissions"):
        from app.modules.identity.permissions import PERMISSIONS
        return "، ".join(PERMISSIONS.get(p, (p,))[0] for p in value)
    if info.get("attachments"):
        return "، ".join(str(a.get("name", "فایل")) for a in value if isinstance(a, dict))
    ref = info.get("ref")
    if ref is not None:
        cls = ref if isinstance(ref, type) else _resolve_class(ref)
        if isinstance(value, list):
            return "، ".join(_ref_name(session, cls, v) for v in value)
        return _ref_name(session, cls, value)
    if column.foreign_keys:
        fk = next(iter(column.foreign_keys))
        cls = _model_for_table(fk.column.table)
        if cls is not None:
            return _ref_name(session, cls, value)
    if isinstance(value, datetime):
        from app.shared.jalali import format_jalali_datetime
        return format_jalali_datetime(value)
    if isinstance(value, date):
        from app.shared.jalali import format_jalali_date
        return format_jalali_date(value)
    if isinstance(value, time):
        from app.shared.jalali import fa_digits
        return fa_digits(value.strftime("%H:%M"))
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, uuid.UUID):
        return str(value)
    return str(value)


def _resolve_class(name: str):
    for m in Base.registry.mappers:
        if m.class_.__name__ == name:
            return m.class_
    raise LookupError(name)


def entity_label(obj) -> str:
    return str(getattr(obj, getattr(obj, "__display__", "name"), "") or "")


def _diff(session: Session, obj, include_unchanged_new: bool = False) -> list[dict]:
    state = inspect(obj)
    changes = []
    for attr in state.mapper.column_attrs:
        key = attr.key
        if key in TECHNICAL_FIELDS:
            continue
        column = attr.columns[0]
        hist = state.attrs[key].history
        if include_unchanged_new:
            new = getattr(obj, key)
            if new in (None, [], {}, ""):
                continue
            old = None
        else:
            if not hist.has_changes():
                continue
            old = hist.deleted[0] if hist.deleted else None
            new = hist.added[0] if hist.added else None
            if old == new:
                continue
        changes.append({
            "field": key,
            "label": column.info.get("label", key),
            "old": _jsonable(old),
            "new": _jsonable(new),
            "old_display": display_value(session, column, old),
            "new_display": display_value(session, column, new),
        })
    return changes


def _jsonable(v):
    if isinstance(v, (uuid.UUID, datetime, date, time)):
        return str(v)
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    return v


def make_log(action: str, entity_type: str | None = None, entity_id=None, entity_label_: str | None = None,
             changes: list | None = None, meta: dict | None = None, actor=None, tenant_id=None):
    from app.modules.identity.models import AuditLog
    actor = actor or current_actor()
    return AuditLog(
        id=new_id(), created_at=utcnow(), tenant_id=tenant_id or current_tenant_id(),
        actor_type=actor.type, actor_id=actor.id, actor_name=actor.name,
        action=action, entity_type=entity_type, entity_id=entity_id, entity_label=entity_label_,
        changes=changes or [], meta=meta or {}, ip=actor.ip, user_agent=actor.user_agent,
    )


def write_audit(session, action: str, **kw):
    """Explicit audit row for non-ORM events (login, export, bulk counts)."""
    session.add(make_log(action, **kw))


@event.listens_for(Session, "before_flush")
def _audit_before_flush(session: Session, flush_context, instances):
    if session.info.get("skip_audit"):
        return
    logs = []
    for obj in list(session.new):
        if getattr(obj, "__audited__", False):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = new_id()
            logs.append(make_log("create", obj.__tablename__, getattr(obj, "id", None), entity_label(obj),
                                 _diff(session, obj, include_unchanged_new=True)))
    for obj in list(session.dirty):
        if not getattr(obj, "__audited__", False) or not session.is_modified(obj):
            continue
        changes = _diff(session, obj)
        if not changes:
            continue
        action = "update"
        for c in changes:
            if c["field"] == "deleted_at":
                action = "delete" if c["new"] else "restore"
        changes = [c for c in changes if c["field"] not in ("deleted_at", "deleted_by")] if action != "update" else changes
        if action == "update" and any(c["field"] == "permissions" for c in changes):
            action = "permission_change"
        logs.append(make_log(action, obj.__tablename__, getattr(obj, "id", None), entity_label(obj), changes))
    for obj in list(session.deleted):
        if getattr(obj, "__audited__", False):
            logs.append(make_log("delete", obj.__tablename__, getattr(obj, "id", None), entity_label(obj)))
    for log in logs:
        session.add(log)


def sentence(log) -> str:
    """A Persian sentence for the audit timeline, e.g.
    «جواد ترک ترابی مرحله معامله «...» را از «مشتری جدید» به «ارسال» تغییر داد»."""
    from app.shared.entities import entity_name
    who = log.actor_name or ACTOR_BADGES.get(log.actor_type, "")
    ent = entity_name(log.entity_type)
    label = f"«{log.entity_label}»" if log.entity_label else ""
    if log.action == "update" and len(log.changes or []) == 1:
        c = log.changes[0]
        return f"{who} {c['label']} {ent} {label} را از «{c['old_display']}» به «{c['new_display']}» تغییر داد".replace("  ", " ")
    verb = ACTION_VERBS.get(log.action, log.action)
    if log.action in ("login", "logout", "login_failed"):
        who = log.actor_name or (log.meta or {}).get("email", "")
        return f"{who} {verb}"
    if log.action == "permission_change":
        return f"{who} دسترسی‌های {ent} {label} را تغییر داد".replace("  ", " ")
    if log.entity_type:
        return f"{who} {ent} {label} را {verb}".replace("  ", " ")
    return f"{who} {verb}"
