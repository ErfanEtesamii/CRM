"""Module 10 tables (SPEC 10.1): sources, synced orders, product map, shipments; plus the Didar-compat call log."""
from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

SOURCE_KEYS = {"woo": "سایت فرازهنر", "digikala1": "دیجی‌کالا ۱", "digikala2": "دیجی‌کالا ۲", "digikala_fbd": "انبار دیجی‌کالا (FBD)",
               "basalam": "باسلام", "snappshop_farazhonar": "اسنپ‌شاپ فرازهنر", "snappshop_kharati": "اسنپ‌شاپ خراطی",
               "tapsishop": "تپسی‌شاپ"}
SHORT = {"woo": "سایت", "digikala1": "دیجی۱", "digikala2": "دیجی۲", "digikala_fbd": "FBD", "basalam": "باسلام",
         "snappshop_farazhonar": "اسنپ", "snappshop_kharati": "اسنپ‌خ", "tapsishop": "تپسی"}
ORDER_STATUSES = {"new": "جدید", "synced": "همگام", "failed": "ناموفق", "manual": "دستی", "ignored": "نادیده"}


class SyncSource(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sync_sources"
    __table_args__ = (UniqueConstraint("tenant_id", "key"),)
    __audited__ = True
    __label__ = "منبع سفارش"
    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    config_enc: Mapped[str | None] = mapped_column(Text)                 # encrypted JSON: base_url, tokens, user_agent ...
    poll_interval_sec: Mapped[int] = mapped_column(Integer, default=300)
    pipeline_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipelines.id", ondelete="SET NULL"))
    stage_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stages.id", ondelete="SET NULL"))
    default_owner_rule: Mapped[dict | None] = mapped_column(JSONB)       # {"user_id": ...} | {"team_id": ...}
    warehouse: Mapped[str | None] = mapped_column(String(60))
    ship_from_city: Mapped[str | None] = mapped_column(String(60))
    commission_percent: Mapped[float | None] = mapped_column(Numeric(5, 2))
    timezone_mode: Mapped[str] = mapped_column(String(15), default="utc")          # utc | naive_tehran
    last_cursor: Mapped[dict | None] = mapped_column(JSONB)
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    failing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    alert_state: Mapped[dict | None] = mapped_column(JSONB)                       # {"last_alert_at": iso, "alerted": bool}


class SyncOrder(IdMixin, TenantMixin, Base):
    __tablename__ = "sync_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "external_ref"), Index("ix_sync_orders_status", "tenant_id", "status"))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sync_sources.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(120))
    external_ref: Mapped[str] = mapped_column(String(180))
    raw: Mapped[dict | None] = mapped_column(JSONB)
    canonical: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10), default="new")
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_items.id", ondelete="SET NULL"), index=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncProductMap(IdMixin, TenantMixin, Base):
    __tablename__ = "sync_product_map"
    __table_args__ = (UniqueConstraint("tenant_id", "source_id", "external_key"),)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sync_sources.id", ondelete="CASCADE"))
    external_key: Mapped[str] = mapped_column(String(160))
    external_title: Mapped[str | None] = mapped_column(String(300))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))


class Shipment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "shipments"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), unique=True)
    carrier: Mapped[str | None] = mapped_column(String(80))
    tracking_code: Mapped[str | None] = mapped_column(String(80))
    ship_from_city: Mapped[str | None] = mapped_column(String(60))
    express: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_seq: Mapped[int | None] = mapped_column(Integer)
    seq_day: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    label_printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompatLog(IdMixin, TenantMixin, Base):
    """Every call that reached /didar-compat (SPEC 10.5: log every call). Secrets are never stored."""
    __tablename__ = "didar_compat_log"
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(200))
    status: Mapped[int] = mapped_column(Integer)
    request: Mapped[dict | None] = mapped_column(JSONB)
    response: Mapped[dict | None] = mapped_column(JSONB)


class CompatToken(IdMixin, TenantMixin, TimestampMixin, Base):
    """API token placed where the Didar key was (SPEC 10.5). Only the SHA-256 hash is stored."""
    __tablename__ = "didar_compat_tokens"
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
