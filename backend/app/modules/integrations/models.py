"""Module 12.7 — API tokens, idempotency keys, webhooks; plus a tiny per-tenant settings store used by 12.x modules."""
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, BigInteger
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow


class ModuleSetting(IdMixin, TenantMixin, TimestampMixin, Base):
    """Key/value settings for modules 12.x (ticket texts, warranty bonus, AI provider…)."""
    __tablename__ = "module_settings"
    __table_args__ = (UniqueConstraint("tenant_id", "key"),)
    key: Mapped[str] = mapped_column(String(60))
    value: Mapped[dict] = mapped_column(JSONB, default=dict)


class ApiToken(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "api_tokens"
    __audited__ = True
    __label__ = "توکن API"
    name: Mapped[str] = mapped_column(String(120), info={"label": "نام"})
    prefix: Mapped[str] = mapped_column(String(16), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list, info={"label": "دسترسی‌ها"})
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), info={"label": "کاربر عامل"})
    rate_limit_per_min: Mapped[int] = mapped_column(Integer, default=120, info={"label": "سقف درخواست در دقیقه"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    sandbox: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class IdempotencyKey(IdMixin, TenantMixin, Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("tenant_id", "token_id", "key"),)
    token_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    key: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(300))
    request_hash: Mapped[str] = mapped_column(String(64), default="")
    status_code: Mapped[int | None] = mapped_column(Integer)         # None while the first request is still running
    response: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class WebhookSubscription(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "webhook_subscriptions"
    __audited__ = True
    __label__ = "وبهوک"
    name: Mapped[str] = mapped_column(String(120), info={"label": "نام"})
    url: Mapped[str] = mapped_column(String(500), info={"label": "نشانی"})
    secret_enc: Mapped[str] = mapped_column(Text, default="")
    events: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, info={"label": "رویدادها"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    disabled_reason: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class WebhookDelivery(IdMixin, TenantMixin, Base):
    __tablename__ = "webhook_deliveries"
    subscription_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("webhook_subscriptions.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)   # pending | ok | failed | dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    first_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_status_code: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(String(500))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
