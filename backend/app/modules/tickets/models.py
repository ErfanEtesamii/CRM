"""Module 12.3 — ticketing: SLA policies, ticket meta and messages (tickets are `case` items of the support pipeline)."""
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

PRIORITIES = {"low": "کم", "medium": "متوسط", "high": "زیاد", "urgent": "فوری"}
CATEGORIES = {"damaged": "کالای آسیب‌دیده", "wrong_item": "کالای اشتباه", "delivery_delay": "تأخیر در ارسال",
              "warranty": "گارانتی", "b2b": "سؤال سازمانی", "other": "سایر"}
CHANNELS = {"portal": "پورتال", "phone": "تلفن", "sms": "پیامک", "staff": "ثبت توسط همکار", "email": "ایمیل"}
STATUSES = {"new": "جدید", "in_progress": "در حال بررسی", "waiting": "منتظر مشتری", "resolved": "حل شده", "closed": "بسته"}
STAGE_NAMES = {"new": "جدید", "in_progress": "در حال بررسی", "waiting": "منتظر مشتری", "resolved": "حل شده", "closed": "بسته"}


class SlaPolicy(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sla_policies"
    __audited__ = True
    __label__ = "سیاست زمان پاسخ"
    name: Mapped[str] = mapped_column(String(120), info={"label": "نام"})
    # {"low": {"first": 480, "resolve": 4320}, ...} in business minutes
    targets: Mapped[dict] = mapped_column(JSONB, default=dict)
    day_start: Mapped[str] = mapped_column(String(5), default="09:00")
    day_end: Mapped[str] = mapped_column(String(5), default="17:00")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class TicketMeta(IdMixin, TenantMixin, Base):
    __tablename__ = "ticket_meta"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), unique=True)
    category: Mapped[str] = mapped_column(String(20), default="other", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    channel: Mapped[str] = mapped_column(String(10), default="staff")
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)
    sla_policy_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sla_policies.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    first_response_due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    resolution_due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    first_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_warned: Mapped[bool] = mapped_column(Boolean, default=False)
    first_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    resolve_warned: Mapped[bool] = mapped_column(Boolean, default=False)
    resolve_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    related_deal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    auto_close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    customer_last_reply_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TicketMessage(IdMixin, TenantMixin, Base):
    __tablename__ = "ticket_messages"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str] = mapped_column(String(10))          # customer | staff | note
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSONB, default=list)        # [{key, name, size, content_type}]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
