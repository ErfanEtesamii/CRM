"""Module 7 tables (SPEC 7.1): lines, templates, messages, batches, inbound rules, settings."""
from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin

DRIVER_LABELS = {"android_gateway": "گیت‌وی اندروید (سیم‌کارت شرکت)", "panel_modirpayamak": "مدیر پیامک",
                 "melipayamak": "ملی‌پیامک", "kavenegar": "کاوه‌نگار", "smsir": "SMS.ir", "ippanel": "IPPanel / فراز اس‌ام‌اس",
                 "ghasedak": "قاصدک", "panel_generic": "پنل پیامک (نشانی دلخواه)", "custom_http": "سرویس دلخواه (API هر اپ پیامکی)"}
TEMPLATE_KINDS = {"birthday": "تولد", "canned_reply": "پاسخ آماده", "stage_message": "پیام مرحله", "club": "باشگاه",
                  "payment_reminder": "یادآوری پرداخت", "otp": "کد تأیید", "internal": "داخلی"}
MESSAGE_STATUSES = {"draft": "پیش‌نویس", "pending_review": "در انتظار بازبینی", "queued": "در صف", "sending": "در حال ارسال",
                    "sent": "ارسال‌شده", "delivered": "تحویل‌شده", "failed": "ناموفق", "cancelled": "لغوشده",
                    "received": "دریافتی"}
BATCH_STATUSES = {"draft": "پیش‌نویس", "awaiting_approval": "در انتظار تأیید", "approved": "تأییدشده",
                  "sending": "در حال ارسال", "paused": "متوقف", "done": "تمام‌شده", "stopped_on_error": "متوقف‌شده با خطا"}
MATCH_KINDS = {"equals": "برابر باشد با", "starts_with": "شروع شود با", "ends_with": "پایان یابد با",
               "contains": "شامل باشد", "not_contains": "شامل نباشد", "any": "هر متنی"}
ACTION_KINDS = {"add_sender_as_person": "افزودن فرستنده به‌عنوان شخص", "auto_reply": "پاسخ خودکار",
                "forward": "ارسال به شماره‌های دیگر", "call_url": "فراخوانی آدرس (webhook)",
                "extract_email_to_profile": "ثبت ایمیل داخل متن در پروفایل", "create_case": "ساخت پرونده",
                "club_join": "عضویت در باشگاه مشتریان"}


class SmsLine(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_lines"
    __audited__ = True
    __label__ = "خط پیامک"
    name: Mapped[str] = mapped_column(String(100), info={"label": "نام"})
    number: Mapped[str | None] = mapped_column(String(30), info={"label": "شماره"})
    driver: Mapped[str] = mapped_column(String(30), default="android_gateway", info={"label": "نوع خط"})
    # local_url, cloud_url, device_id, api_key, username, password, sender, webhook_token (masked on read, never audited)
    driver_config: Mapped[dict] = mapped_column(JSONB, default=dict)
    send_interval_sec: Mapped[int] = mapped_column(Integer, default=60, info={"label": "فاصله ارسال (ثانیه)"})
    daily_limit: Mapped[int | None] = mapped_column(Integer, info={"label": "سقف روزانه"})
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "خط پیش‌فرض"})
    receives_inbound: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "دریافت پیامک ورودی"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    last_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SmsTemplate(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_templates"
    __audited__ = True
    __label__ = "پیامک آماده"
    __display__ = "title"
    title: Mapped[str] = mapped_column(String(200), info={"label": "عنوان"})
    kind: Mapped[str] = mapped_column(String(20), default="canned_reply", info={"label": "نوع"})
    body: Mapped[str] = mapped_column(Text, info={"label": "متن"})
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_lines.id", ondelete="SET NULL"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})


class SmsBatch(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_batches"
    __audited__ = True
    __label__ = "دسته‌ی پیامک"
    name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_lines.id", ondelete="SET NULL"))
    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_templates.id", ondelete="SET NULL"))
    body: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[dict | None] = mapped_column(JSONB)
    total: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="draft", info={"label": "وضعیت"})
    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    review_required: Mapped[bool] = mapped_column(Boolean, default=True)
    stop_on_error: Mapped[bool] = mapped_column(Boolean, default=True)
    pause_reason: Mapped[str | None] = mapped_column(String(300))
    report: Mapped[dict | None] = mapped_column(JSONB)
    marketing: Mapped[bool] = mapped_column(Boolean, default=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SmsMessage(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_messages"
    direction: Mapped[str] = mapped_column(String(3), default="out")
    line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_lines.id", ondelete="SET NULL"), index=True)
    number: Mapped[str] = mapped_column(String(30), index=True)          # recipient (out) or sender (in), normalized
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_templates.id", ondelete="SET NULL"))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sms_batches.id", ondelete="SET NULL"), index=True)
    body: Mapped[str] = mapped_column(Text)
    recipient_name: Mapped[str | None] = mapped_column(String(300))      # name shown on the review screen
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    kind: Mapped[str] = mapped_column(String(30), default="manual")
    marketing: Mapped[bool] = mapped_column(Boolean, default=False)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    parts: Mapped[int] = mapped_column(Integer, default=1)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(300))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    provider_message_id: Mapped[str | None] = mapped_column(String(100), index=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    action_log: Mapped[list | None] = mapped_column(JSONB)
    __table_args__ = (Index("ix_sms_messages_queue", "line_id", "status", "scheduled_at"),
                      Index("ix_sms_messages_dedupe", "dedupe_key"))


class SmsInboundRule(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_inbound_rules"
    __audited__ = True
    __label__ = "قانون پیامک ورودی"
    __display__ = "title"
    title: Mapped[str] = mapped_column(String(200), info={"label": "عنوان"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    line_ids: Mapped[list] = mapped_column(JSONB, default=list)            # empty = all lines
    match_kind: Mapped[str] = mapped_column(String(20), default="any", info={"label": "شرط متن"})
    match_text: Mapped[str | None] = mapped_column(String(500), info={"label": "متن"})
    sender_prefixes: Mapped[list] = mapped_column(JSONB, default=list)
    sender_must_be_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    sender_group_ids: Mapped[list] = mapped_column(JSONB, default=list)
    actions: Mapped[list] = mapped_column(JSONB, default=list)
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})


class SmsSettings(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sms_settings"
    __audited__ = True
    __label__ = "تنظیمات پیامک"
    bulk_approval_threshold: Mapped[int] = mapped_column(Integer, default=20, info={"label": "حد تأیید ارسال گروهی"})
    quiet_start: Mapped[str] = mapped_column(String(5), default="22:00", info={"label": "شروع ساعت سکوت"})
    quiet_end: Mapped[str] = mapped_column(String(5), default="08:00", info={"label": "پایان ساعت سکوت"})
    reviewers: Mapped[list] = mapped_column(JSONB, default=list)
    report_recipients: Mapped[list] = mapped_column(JSONB, default=list)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    max_parts_without_confirm: Mapped[int] = mapped_column(Integer, default=6)
