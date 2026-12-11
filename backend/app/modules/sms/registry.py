from app.shared.entities import register_entity_name

for k, v in (("sms_lines", "خط پیامک"), ("sms_templates", "پیامک آماده"), ("sms_batches", "دسته‌ی پیامک"),
             ("sms_inbound_rules", "قانون پیامک ورودی"), ("sms_settings", "تنظیمات پیامک"), ("sms_messages", "پیامک")):
    register_entity_name(k, v)
