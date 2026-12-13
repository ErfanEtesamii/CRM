"""Module 12.1 — web forms and their submissions."""
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, SoftDeleteMixin, TenantMixin, TimestampMixin, utcnow

FIELD_TYPES = ["text", "phone", "email", "textarea", "number", "date", "select", "multiselect", "checkbox"]


class WebForm(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "web_forms"
    __audited__ = True
    __label__ = "وب‌فرم"
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    fields: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "فیلدها"})
    target: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "مقصد"})            # {kind, pipeline_id, stage_id}
    owner_rule: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "مسئول"})        # {mode: fixed|assignment, user_id}
    tags: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    success_message: Mapped[str] = mapped_column(Text, default="ممنون! اطلاعات شما ثبت شد و همکاران ما با شما تماس می‌گیرند.")
    redirect_url: Mapped[str | None] = mapped_column(String(500))
    notify_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    club_join: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "عضویت در باشگاه"})
    captcha: Mapped[dict] = mapped_column(JSONB, default=dict)      # {honeypot, min_seconds, rate_per_hour, provider}
    confirmation_sms: Mapped[str | None] = mapped_column(Text)
    webhook_secret: Mapped[str | None] = mapped_column(String(80))
    webhook_mapping: Mapped[dict] = mapped_column(JSONB, default=dict)     # external key (dotted) -> field key
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class FormSubmission(IdMixin, TenantMixin, Base):
    __tablename__ = "form_submissions"
    __table_args__ = (UniqueConstraint("form_id", "client_id"),)
    form_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("web_forms.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(80))            # offline queue de-duplication
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64), index=True)
    utm: Mapped[dict] = mapped_column(JSONB, default=dict)
    referrer: Mapped[str | None] = mapped_column(String(500))
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(12), default="ok", index=True)     # ok | spam | error
    reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
