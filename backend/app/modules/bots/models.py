"""Module 12.5 tables: bot link codes, group channels, conversation state, update/notification dedupe."""
from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

TRANSPORTS = {"telegram": "تلگرام", "bale": "بله"}
TOPICS = {"new_orders": "سفارش‌های جدید", "express_orders": "سفارش‌های اکسپرس", "sync_alerts": "هشدار همگام‌سازی",
          "sms_batches": "دسته‌های پیامک", "manager_summary": "خلاصه شبانه مدیر"}


class BotLinkCode(IdMixin, TenantMixin, Base):
    """One-time code a user types in the bot to link their account. Only the hash is stored."""
    __tablename__ = "bot_link_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    transport: Mapped[str] = mapped_column(String(12))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BotChannel(IdMixin, TenantMixin, TimestampMixin, Base):
    """A group/channel the bot posts to (orders, express orders, sync alerts...)."""
    __tablename__ = "bot_channels"
    __audited__ = True
    __label__ = "کانال ربات"
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    transport: Mapped[str] = mapped_column(String(12), info={"label": "پیام‌رسان", "labels": TRANSPORTS})
    chat_id: Mapped[str] = mapped_column(String(60), info={"label": "شناسه گفتگو"})
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, info={"label": "موضوع‌ها"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال", "bool": ("غیرفعال", "فعال")})


class BotState(TenantMixin, Base):
    """Multi-step conversation (for example: waiting for the gateway IP)."""
    __tablename__ = "bot_states"
    __mapper_args__ = {"primary_key": ["transport", "chat_id"]}
    transport: Mapped[str] = mapped_column(String(12))
    chat_id: Mapped[str] = mapped_column(String(60))
    state: Mapped[str] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BotDedupe(TenantMixin, Base):
    """Seen Telegram/Bale update ids and already-announced orders: each is handled once."""
    __tablename__ = "bot_dedupe"
    __mapper_args__ = {"primary_key": ["tenant_id", "key"]}
    key: Mapped[str] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BotCounter(TenantMixin, Base):
    """Per-day counters, for example the daily express order number."""
    __tablename__ = "bot_counters"
    __mapper_args__ = {"primary_key": ["tenant_id", "key", "day"]}
    key: Mapped[str] = mapped_column(String(50))
    day: Mapped[date] = mapped_column(Date)
    n: Mapped[int] = mapped_column(Integer, default=0)
