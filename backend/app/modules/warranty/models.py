"""Module 12.4 — warranty serials."""
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow


class WarrantyBatch(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "warranty_batches"
    __audited__ = True
    __label__ = "دسته گارانتی"
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    count: Mapped[int] = mapped_column(Integer, default=0)
    warranty_months: Mapped[int] = mapped_column(Integer, default=12, info={"label": "ماه گارانتی"})
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class WarrantySerial(IdMixin, TenantMixin, Base):
    __tablename__ = "warranty_serials"
    __table_args__ = (UniqueConstraint("tenant_id", "serial"),)
    serial: Mapped[str] = mapped_column(String(24))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warranty_batches.id", ondelete="SET NULL"), index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    warranty_months: Mapped[int] = mapped_column(Integer, default=12)
    status: Mapped[str] = mapped_column(String(10), default="new", index=True)       # new | activated | void
    activated_by_person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    purchase_channel: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(100))
    expires_at: Mapped[date | None] = mapped_column(Date)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
