"""Customer acquisition (Didar «جذب مشتری»): booking links (رزرواسیون), exhibition lead capture (لیدا),
B2B occasion reminders, and the caller-ID call log (پاپ‌آپ کالر آی‌دی)."""
import uuid
from datetime import date, datetime

from sqlalchemy import ARRAY, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

# python weekday (Mon=0) -> windows ["HH:MM","HH:MM"]; Saturday-Wednesday full day, Thursday morning, Friday off
DEFAULT_WEEKLY = {"5": [["09:00", "13:00"], ["14:00", "17:00"]], "6": [["09:00", "13:00"], ["14:00", "17:00"]],
                  "0": [["09:00", "13:00"], ["14:00", "17:00"]], "1": [["09:00", "13:00"], ["14:00", "17:00"]],
                  "2": [["09:00", "13:00"], ["14:00", "17:00"]], "3": [["09:00", "13:00"]], "4": []}


class BookingPage(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "booking_pages"
    __table_args__ = (UniqueConstraint("tenant_id", "slug"),)
    __audited__ = True
    __display__ = "title"
    __label__ = "لینک رزرو"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True, info={"label": "کاربر"})
    slug: Mapped[str] = mapped_column(String(60), info={"label": "نشانی"})
    title: Mapped[str] = mapped_column(String(150), info={"label": "عنوان"})
    intro: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح"})
    duration_min: Mapped[int] = mapped_column(Integer, default=30, info={"label": "مدت جلسه"})
    buffer_min: Mapped[int] = mapped_column(Integer, default=0, info={"label": "فاصله بین جلسه‌ها"})
    horizon_days: Mapped[int] = mapped_column(Integer, default=14, info={"label": "تا چند روز آینده"})
    min_notice_hours: Mapped[int] = mapped_column(Integer, default=2, info={"label": "حداقل فاصله تا رزرو"})
    weekly: Mapped[dict] = mapped_column(JSONB, default=lambda: dict(DEFAULT_WEEKLY), info={"label": "ساعات کاری"})
    location: Mapped[str | None] = mapped_column(String(200), info={"label": "محل یا لینک جلسه"})
    activity_type_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "نوع فعالیت"})
    confirmation_sms: Mapped[str | None] = mapped_column(Text, info={"label": "پیامک تأیید"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})


class Booking(IdMixin, TenantMixin, Base):
    __tablename__ = "bookings"
    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("booking_pages.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_min: Mapped[int] = mapped_column(Integer, default=30)
    name: Mapped[str] = mapped_column(String(150))
    mobile: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="booked", index=True)       # booked | cancelled
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class CaptureEvent(IdMixin, TenantMixin, TimestampMixin, Base):
    """An exhibition / booth / event where leads are collected (Didar «لیدا»)."""
    __tablename__ = "capture_events"
    __table_args__ = (UniqueConstraint("tenant_id", "slug"),)
    __audited__ = True
    __label__ = "رویداد جذب سرنخ"
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    slug: Mapped[str] = mapped_column(String(60), info={"label": "نشانی"})
    place: Mapped[str | None] = mapped_column(String(150), info={"label": "محل"})
    starts_on: Mapped[date | None] = mapped_column(Date, info={"label": "شروع"})
    ends_on: Mapped[date | None] = mapped_column(Date, info={"label": "پایان"})
    pipeline_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "کاریز"})
    stage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "مرحله"})
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "مسئول پیش‌فرض"})
    group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "گروه اشخاص"})
    tags: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    interests: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, info={"label": "علاقه‌مندی‌ها"})
    public_enabled: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "ثبت‌نام با QR"})
    welcome_sms: Mapped[str | None] = mapped_column(Text, info={"label": "پیامک خوش‌آمد"})
    club_join: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "عضویت در باشگاه"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})


class CaptureLead(IdMixin, TenantMixin, Base):
    __tablename__ = "capture_leads"
    __table_args__ = (UniqueConstraint("event_id", "client_id"),)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("capture_events.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(80))       # offline queue de-duplication (weak booth wifi)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    captured_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))   # None = visitor scanned the QR
    rating: Mapped[str] = mapped_column(String(8), default="warm")             # hot | warm | cold
    interests: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class OccasionReminder(IdMixin, TenantMixin, TimestampMixin, Base):
    """B2B gift occasions (Nowruz, Yalda, employee day…): N days before, a follow-up activity is made for every
    company/person in the chosen groups, assigned to its owner."""
    __tablename__ = "occasion_reminders"
    __audited__ = True
    __label__ = "یادآوری مناسبت"
    name: Mapped[str] = mapped_column(String(100), info={"label": "مناسبت"})
    jmonth: Mapped[int] = mapped_column(Integer, info={"label": "ماه"})
    jday: Mapped[int] = mapped_column(Integer, info={"label": "روز"})
    lead_days: Mapped[int] = mapped_column(Integer, default=21, info={"label": "چند روز قبل"})
    entity: Mapped[str] = mapped_column(String(10), default="company", info={"label": "برای"})      # company | person
    group_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list, info={"label": "گروه‌ها"})
    activity_type_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "نوع فعالیت"})
    title: Mapped[str] = mapped_column(String(200), default="پیگیری هدیه {occasion} برای {name}", info={"label": "عنوان فعالیت"})
    fallback_owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "مسئول جایگزین"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})


class OccasionFire(TenantMixin, Base):
    __tablename__ = "occasion_fires"
    reminder_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("occasion_reminders.id", ondelete="CASCADE"), primary_key=True)
    jyear: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    activity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CallEvent(IdMixin, TenantMixin, Base):
    """One incoming call reported by the phone system (Issabel/Asterisk, VoIP provider webhook)."""
    __tablename__ = "call_events"
    call_id: Mapped[str | None] = mapped_column(String(80), index=True)
    caller_raw: Mapped[str] = mapped_column(String(40))
    caller_norm: Mapped[str] = mapped_column(String(30), index=True)
    extension: Mapped[str | None] = mapped_column(String(20))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)   # None = every user sees it
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(12), default="ringing")          # ringing | answered | missed | dialed
    direction: Mapped[str] = mapped_column(String(4), default="in", server_default="in")     # in | out
    activity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ChatSession(IdMixin, TenantMixin, Base):
    """One website visitor talking to the sales assistant (Didar «آیدا»)."""
    __tablename__ = "chat_sessions"
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    page_url: Mapped[str | None] = mapped_column(String(500))
    ip: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(150))
    mobile: Mapped[str | None] = mapped_column(String(30))
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    messages: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)       # open | lead
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ChatMessage(IdMixin, TenantMixin, Base):
    __tablename__ = "chat_messages"
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))            # visitor | bot | staff
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AccountingPush(IdMixin, TenantMixin, Base):
    """One document or contact sent to the accounting software (Hesabfa), so nothing is sent twice."""
    __tablename__ = "accounting_pushes"
    __table_args__ = (UniqueConstraint("tenant_id", "provider", "entity", "entity_id"),)
    provider: Mapped[str] = mapped_column(String(20))
    entity: Mapped[str] = mapped_column(String(12))          # invoice | contact
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    remote_ref: Mapped[str | None] = mapped_column(String(80))
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
