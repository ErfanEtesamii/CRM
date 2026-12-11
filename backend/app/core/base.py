"""Declarative base and shared column mixins (tenancy, UUID v7 ids, timestamps, soft delete)."""
from datetime import datetime, timezone
import uuid

from uuid6 import uuid7
from sqlalchemy import DateTime, ForeignKey, MetaData, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.context import current_tenant_id

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def new_id() -> uuid.UUID:
    return uuid.UUID(str(uuid7()))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    # Set True on models whose changes must be written to audit_logs.
    __audited__ = False
    # Attribute used when this row is shown inside another record's audit diff.
    __display__ = "name"
    # Persian entity name used in audit sentences.
    __label__ = ""


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)


class TenantMixin:
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), index=True, nullable=False, default=lambda: current_tenant_id()
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )


class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


# Fields that never appear in audit diffs.
TECHNICAL_FIELDS = {"updated_at", "gateway_config", "driver_config", "created_at", "search_text", "version", "tenant_id", "password_hash", "id", "settings", "last_login_at",
                    "search_name", "display_name_locked", "import_job_id",
                    # computed health signals (SPEC 5.6) change with time and activities, not with user edits
                    "has_next_activity", "has_overdue", "is_stagnant", "is_rotten", "health_score",
                    "last_activity_done_at", "next_activity_at", "due_at", "series_date", "recurrence_index"}


def user_fk(**kw):
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), **kw)
