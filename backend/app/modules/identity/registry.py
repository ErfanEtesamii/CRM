"""Module 1 registrations in the shared engines: the `user` filter entity."""
from app.modules.identity.models import Role, User
from app.shared import filter_engine as fe

fe.register_entity("user", User, "کاربر")
_G = "کاربر:"
for f in (
    fe.FieldDef("user.full_name", "نام", "text", lambda: User.full_name, group=_G),
    fe.FieldDef("user.email", "ایمیل", "text", lambda: User.email, group=_G),
    fe.FieldDef("user.code", "کد پرسنلی", "number", lambda: User.code, group=_G),
    fe.FieldDef("user.is_active", "فعال", "bool", lambda: User.is_active, group=_G),
    fe.FieldDef("user.last_login_at", "آخرین ورود", "datetime", lambda: User.last_login_at, group=_G),
    fe.FieldDef("user.created_at", "تاریخ ایجاد", "datetime", lambda: User.created_at, group=_G),
    fe.FieldDef("user.role_id", "نقش", "relation", lambda: User.role_id, group=_G),
    fe.FieldDef("user.role_name", "نام نقش", "text", lambda: Role.name,
                joins=(fe.Join("role", Role, lambda: Role.id == User.role_id),), group=_G),
):
    fe.register_field("user", f)
