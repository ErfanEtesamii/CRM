"""Panel settings -> the environment the embedded Order Sync engine runs with."""
import re

from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import current_tenant_id
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.ordersync import bootstrap
from app.modules.ordersync.catalog import PROVIDERS, missing_fields, provider_env
from app.modules.ordersync.models import ApiConnection

DEFAULTS: dict = {
    "poll_interval": 120, "dry_run": False, "deal_poll": True, "digikala_warehouse": False, "owner_id": "",
    "telegram": {"enabled": False, "token": "", "chats": [], "owner_chat_ids": ""},
    "bale": {"enabled": False, "token": "", "chats": []},
    "express": {"recipients": [], "origin": "تهران", "origin_snappshop2": "اصفهان", "template": ""},
    "customer_sms": {"enabled": False, "dry_run": False, "mode": "manual", "route_mode": "cloud", "platforms": "",
                     "delay_hours": 5, "quiet_start": 21, "quiet_end": 9, "daily_cap": 150, "operator_chat_ids": "",
                     "ip_chat_id": "", "test_phone": "", "confirm": True, "text": "", "hidden_buttons": []},
    "extra_env": {},
    # what the CRM shows (never reaches the engine)
    "ui": {"hidden_tabs": [], "widgets": [], "hidden_widgets": [], "hidden_order_actions": [],
           "hidden_order_fields": []},
    # follow-ups created for every new order; built-in keys are activity type suffixes
    "checklist": {"builtin": {}, "custom": []},
}
SECRET_PATHS = (("telegram", "token"), ("bale", "token"))
BUILTIN_FOLLOWUPS = (("NEW_CALL", "تماس جدید"), ("SMS1", "پیامک 1"), ("SMS2", "پیامک 2"), ("SHIP", "ارسال محصول"),
                     ("SMS3", "پیامک 3"), ("SATISFACTION_CALL", "تماس رضایت"))
SMS_BUTTONS = ("send", "demo", "names", "edit", "status", "retry", "test", "clear")
# extra_env may only tune the engine; it can never redirect it or reach the CRM's own secrets
EXTRA_PREFIXES = ("CUSTOMER_SMS_", "SMS_GATEWAY_", "DIDAR_PIPELINE_STAGE_", "DIDAR_DEAL_LABEL_TITLE_",
                  "EXPRESS_", "DIGIKALA_EXPRESS_", "DIGIKALA_TOKEN_", "DIGIKALA_ID_", "LOG_LEVEL",
                  "TELEGRAM_REPORT_")


def merge(stored: dict) -> dict:
    out = {}
    for key, default in DEFAULTS.items():
        value = stored.get(key, default)
        out[key] = {**default, **value} if isinstance(default, dict) and key != "extra_env" else value
    return out


async def settings_of(session) -> dict:
    return merge(decrypt_json((await bootstrap.state_row(session)).config_enc))


def mask_settings(cfg: dict) -> dict:
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cfg.items()}
    for group, key in SECRET_PATHS:
        out[group]["has_" + key] = bool(out[group].get(key))
        out[group][key] = ""
    return out


async def save_settings(session, data: dict) -> dict:
    row = await bootstrap.state_row(session)
    cfg = merge(decrypt_json(row.config_enc))
    for key, value in data.items():
        if key not in DEFAULTS or value is None:
            continue
        if key == "extra_env":
            bad = [k for k in value if not (re.fullmatch(r"[A-Z0-9_]+", k) and k.startswith(EXTRA_PREFIXES))]
            if bad:
                raise ValueError("این متغیرها مجاز نیستند: " + ", ".join(bad))
            cfg[key] = {k: str(v) for k, v in value.items()}
        elif key == "checklist":
            cfg[key] = clean_checklist(value)
        elif isinstance(DEFAULTS[key], dict):
            incoming = {k: v for k, v in value.items() if k in DEFAULTS[key] and v is not None}
            for group, secret in SECRET_PATHS:
                if group == key and not str(incoming.get(secret) or "").strip():
                    incoming.pop(secret, None)          # empty field = keep the stored token
            cfg[key] = {**cfg[key], **incoming}
        else:
            cfg[key] = value
    cfg["poll_interval"] = min(max(int(cfg["poll_interval"] or 120), 30), 3600)
    for name in ("telegram", "bale"):
        cfg[name]["chats"] = [{"id": str(c.get("id") or "").strip(), "name": str(c.get("name") or "").strip()}
                              for c in cfg[name]["chats"] if str(c.get("id") or "").strip()][:10]
    row.config_enc = encrypt_json(cfg)
    await session.flush()
    return cfg


def clean_checklist(value: dict) -> dict:
    keys = {k for k, _ in BUILTIN_FOLLOWUPS}
    builtin = {}
    for key, rule in (value.get("builtin") or {}).items():
        if key in keys:
            builtin[key] = {"enabled": bool(rule.get("enabled", True)), "title": str(rule.get("title") or "").strip()[:100],
                            "shift_hours": min(max(int(rule.get("shift_hours") or 0), -720), 720)}
    custom = [{"title": str(r.get("title") or "").strip()[:100],
               "after_hours": min(max(int(r.get("after_hours") or 0), 0), 24 * 90),
               "type": r.get("type") if r.get("type") in keys else "NEW_CALL",
               "enabled": bool(r.get("enabled", True))}
              for r in (value.get("custom") or []) if str(r.get("title") or "").strip()]
    return {"builtin": builtin, "custom": custom[:15]}


async def connections(session) -> dict[str, ApiConnection]:
    rows = await session.execute(select(ApiConnection).where(ApiConnection.tenant_id == current_tenant_id()))
    return {c.provider: c for c in rows.scalars()}


def _flag(v) -> str:
    return "true" if v else "false"


async def build_env(session) -> tuple[dict[str, str], list[str]]:
    """(environment, warnings). Holds secrets: never log or return it through the API."""
    ids = await bootstrap.ensure(session)
    row = await bootstrap.state_row(session)
    cfg = merge(decrypt_json(row.config_enc))
    owner = await bootstrap.default_owner(session, cfg["owner_id"] or None)
    env = {**ids,
           "CRM_NATIVE": "true", "BALE_OUTBOX_ENABLED": "false",
           "DIDAR_BASE_URL": get_settings().ordersync_api_url.rstrip("/"),
           "DIDAR_API_KEY": decrypt_json(row.token_enc)["t"],
           "DIDAR_DEFAULT_OWNER_ID": str(owner.id) if owner else "",
           "DIDAR_DEAL_POLL_ENABLED": _flag(cfg["deal_poll"]), "DRY_RUN": _flag(cfg["dry_run"]),
           "POLL_INTERVAL_SECONDS": str(cfg["poll_interval"]),
           "DIGIKALA_WAREHOUSE_ENABLED": _flag(cfg["digikala_warehouse"])}
    warnings, sources = [], []
    for provider, conn in (await connections(session)).items():
        if provider not in PROVIDERS or not conn.enabled:
            continue
        config = decrypt_json(conn.config_enc)
        missing = missing_fields(provider, config)
        if missing:
            warnings.append(f"{PROVIDERS[provider]['title']}: ناقص است ({'، '.join(missing)})")
            continue
        env.update(provider_env(provider, config))
        source = PROVIDERS[provider]["source"]
        if source:
            sources.append(source)
            env[f"{source.upper()}_ENABLED"] = "true"
    env["ORDERSYNC_SOURCES"] = ",".join(sorted(sources))
    if not sources:
        warnings.append("هیچ منبع سفارشی فعال نیست (اتصال‌ها)")
    if cfg["digikala_warehouse"] and "digikala" not in sources:
        env["DIGIKALA_WAREHOUSE_ENABLED"] = "false"
        warnings.append("ارسال به انبار دیجی‌کالا به اتصال فروشگاه اول نیاز دارد")

    for name, prefix in (("telegram", "TELEGRAM_"), ("bale", "BALE_")):
        m = cfg[name]
        if not m["enabled"]:
            continue
        if not m["token"] or not m["chats"]:
            warnings.append(f"{'تلگرام' if name == 'telegram' else 'بله'}: توکن و دست‌کم یک شناسه چت لازم است")
            continue
        env[prefix + "BOT_TOKEN"] = m["token"].strip()
        for i, chat in enumerate(m["chats"], 1):
            env[f"{prefix}CHAT_ID_{i}"] = chat["id"]
            if chat["name"]:
                env[f"{prefix}CHAT_NAME_{i}"] = chat["name"]
    # reports pulled by these chats are not announced to the others (unset = the engine's original default)
    if cfg["telegram"]["owner_chat_ids"]:
        env["TELEGRAM_OWNER_CHAT_IDS"] = str(cfg["telegram"]["owner_chat_ids"])

    express = cfg["express"]
    for i, r in enumerate([r for r in express["recipients"] if str(r.get("phone") or "").strip()], 1):
        env[f"EXPRESS_ALERT_SMS_RECIPIENT_{i}"] = str(r["phone"]).strip()
        env[f"EXPRESS_ALERT_SMS_RECIPIENT_{i}_NAME"] = str(r.get("name") or "")
    if express["template"].strip():
        env["EXPRESS_SMS_TEMPLATE"] = express["template"].strip()
    env["EXPRESS_SMS_ORIGIN"] = express["origin"]
    env["EXPRESS_SMS_ORIGIN_SNAPPSHOP2"] = express["origin_snappshop2"]

    sms = cfg["customer_sms"]
    env["CUSTOMER_SMS_ENABLED"] = _flag(sms["enabled"])
    if sms["text"].strip():
        env["CUSTOMER_SMS_TEXT"] = sms["text"].strip()
    env["CUSTOMER_SMS_HIDDEN"] = ",".join(sorted(set(sms["hidden_buttons"]) & set(SMS_BUTTONS)))
    if sms["enabled"]:
        env.update({"CUSTOMER_SMS_DRY_RUN": _flag(sms["dry_run"]), "CUSTOMER_SMS_MODE": str(sms["mode"]),
                    "CUSTOMER_SMS_ROUTE_MODE": str(sms["route_mode"]), "CUSTOMER_SMS_PLATFORMS": str(sms["platforms"]),
                    "CUSTOMER_SMS_DELAY_HOURS": str(sms["delay_hours"]),
                    "CUSTOMER_SMS_QUIET_START": str(sms["quiet_start"]),
                    "CUSTOMER_SMS_QUIET_END": str(sms["quiet_end"]), "CUSTOMER_SMS_DAILY_CAP": str(sms["daily_cap"]),
                    "CUSTOMER_SMS_OPERATOR_CHAT_IDS": str(sms["operator_chat_ids"]),
                    "CUSTOMER_SMS_IP_CHAT_ID": str(sms["ip_chat_id"]),
                    "CUSTOMER_SMS_TEST_PHONE": str(sms["test_phone"]), "CUSTOMER_SMS_CONFIRM": _flag(sms["confirm"])})
    env.update(cfg["extra_env"])
    return env, warnings
