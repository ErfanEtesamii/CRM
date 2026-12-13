"""Module 12.2 — surveys."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

QUESTION_TYPES = ["nps", "csat", "single", "multi", "text", "staff"]


class Survey(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "surveys"
    __audited__ = True
    __label__ = "نظرسنجی"
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    questions: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "پرسش‌ها"})
    thank_you: Mapped[str] = mapped_column(Text, default="از وقتی که گذاشتید سپاسگزاریم.")
    reward_points: Mapped[int] = mapped_column(Integer, default=0, info={"label": "امتیاز هدیه"})
    sms_text: Mapped[str] = mapped_column(Text, default="نظر شما برای فرازهنر مهم است؛ لطفاً چند ثانیه وقت بگذارید: {link}")
    low_score_threshold: Mapped[int] = mapped_column(Integer, default=2)
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    is_default_csat: Mapped[bool] = mapped_column(Boolean, default=False)       # sent after a ticket closes


class SurveyLink(IdMixin, TenantMixin, Base):
    __tablename__ = "survey_links"
    survey_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(40), unique=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    ticket_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    staff_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SurveyResponse(IdMixin, TenantMixin, Base):
    __tablename__ = "survey_responses"
    survey_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), index=True)
    link_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    ticket_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    staff_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)
    nps: Mapped[int | None] = mapped_column(Integer)
    csat: Mapped[int | None] = mapped_column(Integer)
    staff_rating: Mapped[int | None] = mapped_column(Integer, index=True)
    comment: Mapped[str | None] = mapped_column(Text)
    low_score: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    followup_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
