"""The API panel's providers: the fields each one needs and the engine environment variable behind each.

A field is (key, label, kind, env, default). kind: secret | text | unit (rial/toman)."""

_DK = [("access_token", "Access Token", "secret", "ACCESS_TOKEN", ""),
       ("refresh_token", "Refresh Token", "secret", "REFRESH_TOKEN", ""),
       ("client_code", "Client Code", "text", "CLIENT_CODE", ""),
       ("client_secret", "Client Secret", "secret", "CLIENT_SECRET", ""),
       ("base_url", "آدرس API", "text", "BASE_URL", "https://seller.digikala.com"),
       ("price_unit", "واحد قیمت", "unit", "PRICE_UNIT", "rial")]
_SNAPP = [("auth_token", "توکن", "secret", "AUTH_TOKEN", ""),
          ("agent_user", "Agent User", "text", "AGENT_USER", ""),
          ("vendor_id", "Vendor ID", "text", "VENDOR_ID", ""),
          ("base_url", "آدرس API", "text", "BASE_URL", "https://apix.snappshop.ir/automation/v1"),
          ("price_unit", "واحد قیمت", "unit", "PRICE_UNIT", "toman")]


def _p(title, group, prefix, fields, required, source=None, note=None):
    return {"title": title, "group": group, "prefix": prefix, "fields": fields, "required": required,
            "source": source, "note": note}


PROVIDERS: dict[str, dict] = {
    "digikala": _p("دیجی‌کالا (فروشگاه اول)", "marketplace", "DIGIKALA_", _DK, ["access_token", "refresh_token"], "digikala"),
    "digikala2": _p("دیجی‌کالا (فروشگاه دوم)", "marketplace", "DIGIKALA2_", _DK, ["access_token", "refresh_token"], "digikala2"),
    "snappshop": _p("اسنپ‌شاپ (حساب اول)", "marketplace", "SNAPPSHOP_", _SNAPP, ["auth_token", "vendor_id"], "snappshop"),
    "snappshop2": _p("اسنپ‌شاپ (حساب دوم)", "marketplace", "SNAPPSHOP2_", _SNAPP, ["auth_token", "vendor_id"], "snappshop2"),
    "basalam": _p("باسلام", "marketplace", "BASALAM_", [
        ("access_token", "Access Token", "secret", "ACCESS_TOKEN", ""),
        ("base_url", "آدرس API", "text", "BASE_URL", "https://order-processing.basalam.com"),
        ("price_unit", "واحد قیمت", "unit", "PRICE_UNIT", "rial")], ["access_token"], "basalam"),
    "tapsishop": _p("تپسی‌شاپ", "marketplace", "TAPSISHOP_", [
        ("auth_token", "توکن", "secret", "AUTH_TOKEN", ""),
        ("webhook_token", "توکن وبهوک", "secret", "WEBHOOK_TOKEN", ""),
        ("base_url", "آدرس API", "text", "BASE_URL", "https://vendorgw.tapsi.shop"),
        ("price_unit", "واحد قیمت", "unit", "PRICE_UNIT", "rial")], ["auth_token"], "tapsishop"),
    "farazhonar": _p("سایت (ووکامرس)", "marketplace", "FARAZHONAR_", [
        ("base_url", "آدرس سایت", "text", "BASE_URL", "https://farazhonar.com"),
        ("consumer_key", "Consumer Key", "secret", "CONSUMER_KEY", ""),
        ("consumer_secret", "Consumer Secret", "secret", "CONSUMER_SECRET", ""),
        ("price_unit", "واحد قیمت", "unit", "PRICE_UNIT", "toman")], ["consumer_key", "consumer_secret"], "farazhonar"),
    "modirpayamak": _p("مدیر پیامک", "sms", "MODIR_PAYAMAK_", [
        ("token", "توکن API", "secret", "TOKEN", ""),
        ("from_number", "شماره خط فرستنده", "text", "FROM_NUMBER", "")], ["token", "from_number"],
        note="برای پیامک سفارش‌های اکسپرس و همچنین به عنوان خط پیامکی CRM استفاده می‌شود."),
    "sms_gateway": _p("گوشی اندروید (SMS Gateway)", "sms", "SMS_GATEWAY_", [
        ("cloud_username", "نام کاربری ابری", "text", "CLOUD_USERNAME", ""),
        ("cloud_password", "رمز ابری", "secret", "CLOUD_PASSWORD", ""),
        ("url", "آدرس گوشی در شبکه", "text", "URL", ""),
        ("username", "نام کاربری محلی", "text", "USERNAME", ""),
        ("password", "رمز محلی", "secret", "PASSWORD", ""),
        ("sim_number", "شماره سیم (۱ یا ۲)", "text", "SIM_NUMBER", "")], [],
        note="برای «پیامک ۱» به مشتری از سیم‌کارت شرکت."),
}


def missing_fields(provider: str, config: dict) -> list[str]:
    spec = PROVIDERS[provider]
    labels = {f[0]: f[1] for f in spec["fields"]}
    missing = [labels[k] for k in spec["required"] if not str(config.get(k) or "").strip()]
    if provider == "sms_gateway" and not (config.get("cloud_username") or config.get("url")):
        missing.append("نام کاربری ابری یا آدرس گوشی")
    return missing


def provider_env(provider: str, config: dict) -> dict[str, str]:
    spec = PROVIDERS[provider]
    out = {}
    for key, _label, _kind, env, default in spec["fields"]:
        value = str(config.get(key) or default).strip()
        if value:
            out[spec["prefix"] + env] = value
    return out
