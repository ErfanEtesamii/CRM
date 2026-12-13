"""Module 2 tables: sequences, outbox, notifications, custom fields, saved filters, holidays."""
from datetime import date, datetime
import uuid

from sqlalchemy import Identity, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow


class Sequence(TenantMixin, Base):
    __tablename__ = "sequences"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_sequences_tenant_key"),)
    __mapper_args__ = {"primary_key": ["tenant_id", "key"]}
    key: Mapped[str] = mapped_column(String(50))
    prefix: Mapped[str] = mapped_column(String(20), default="")
    next_value: Mapped[int] = mapped_column(BigInteger, default=1)


class OutboxEvent(IdMixin, TenantMixin, Base):
    __tablename__ = "outbox_events"
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    type: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    actor_type: Mapped[str] = mapped_column(String(20), default="system")
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    depth: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    dead: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class Notification(IdMixin, TenantMixin, Base):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(500))
    important: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    delivered: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


class CustomFieldDef(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "custom_field_defs"
    __table_args__ = (UniqueConstraint("tenant_id", "entity", "key"),)
    __audited__ = True
    __display__ = "label"
    __label__ = "فیلد سفارشی"
    entity: Mapped[str] = mapped_column(String(30), index=True)
    key: Mapped[str] = mapped_column(String(60), info={"label": "کلید"})
    label: Mapped[str] = mapped_column(String(200), info={"label": "عنوان"})
    type: Mapped[str] = mapped_column(String(20), info={"label": "نوع"})
    options: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "گزینه‌ها"})
    required: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "اجباری"})
    show_in_list: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "نمایش در فهرست"})
    show_in_create_form: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "نمایش در فرم ایجاد"})
    order: Mapped[int] = mapped_column(Integer, default=0)
    pipeline_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "حذف"})


class SavedFilter(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "saved_filters"
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    entity: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    filter: Mapped[dict] = mapped_column(JSONB, default=dict)
    columns: Mapped[list] = mapped_column(JSONB, default=list)
    sort: Mapped[list] = mapped_column(JSONB, default=list)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)


class Holiday(IdMixin, TenantMixin, Base):
    __tablename__ = "holidays"
    __table_args__ = (UniqueConstraint("tenant_id", "day"),)
    __audited__ = True
    __display__ = "title"
    day: Mapped[date] = mapped_column(Date, info={"label": "تاریخ"})
    title: Mapped[str] = mapped_column(String(200), info={"label": "عنوان"})


class ImportJob(IdMixin, TenantMixin, Base):
    """SPEC 3.4: one uploaded file. Every row it creates carries import_job_id so the
    whole import can be undone."""
    __tablename__ = "import_jobs"
    entity: Mapped[str] = mapped_column(String(20), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    file_key: Mapped[str] = mapped_column(String(300))
    header_row: Mapped[int] = mapped_column(Integer, default=1)
    headers: Mapped[list] = mapped_column(JSONB, default=list)
    mapping: Mapped[dict] = mapped_column(JSONB, default=dict)        # column index (str) -> field key
    options: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(15), default="uploaded")  # uploaded, queued, running, done, failed, undone
    total: Mapped[int] = mapped_column(Integer, default=0)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    counts: Mapped[dict] = mapped_column(JSONB, default=dict)
    dry_run_counts: Mapped[dict | None] = mapped_column(JSONB)
    error_file_key: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExportJob(IdMixin, TenantMixin, Base):
    __tablename__ = "export_jobs"
    entity: Mapped[str] = mapped_column(String(20), index=True)
    filter: Mapped[dict | None] = mapped_column(JSONB)
    columns: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(15), default="queued")   # queued, running, done, failed
    count: Mapped[int] = mapped_column(Integer, default=0)
    file_key: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
