"""Persian names of entity types, used in audit sentences and notifications.
Later modules add their own entries with register_entity_name()."""

_NAMES = {
    "users": "کاربر", "roles": "نقش", "teams": "تیم", "visibility_groups": "گروه مجوز مشاهده",
    "security_settings": "تنظیمات امنیتی", "custom_field_defs": "فیلد سفارشی", "saved_filters": "نمای ذخیره‌شده",
    "holidays": "تعطیلی", "deal": "معامله", "case": "کارت", "person": "شخص", "company": "شرکت",
}


def register_entity_name(key: str, name: str):
    _NAMES[key] = name


def entity_name(key: str | None) -> str:
    if not key:
        return ""
    return _NAMES.get(key, key)
