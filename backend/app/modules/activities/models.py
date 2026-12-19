"""Module 5 tables (SPEC 5.1): activity types, activities, reminders, canned notes, notes,
comments, reactions and attachments."""
from datetime import date, datetime, time
import uuid

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin

SOURCES = {"user": "کاربر", "cadence": "کادنس", "automation": "اتوماسیون", "sync": "همگام‌سازی",
           "followup": "پیگیری دوره‌ای", "payment": "پرداخت",
           "booking": "رزرو آنلاین", "occasion": "یادآوری مناسبت"}
CHANNELS = {"inapp": "داخل نرم‌افزار", "telegram": "تلگرام", "bale": "بله", "sms_to_owner": "پیامک به مسئول"}
OUTCOMES = {"answered": "پاسخ داد", "no_answer": "پاسخ نداد", "busy": "مشغول", "wrong_number": "شماره اشتباه",
            "done": "انجام شد"}


class ActivityType(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "activity_types"
    __audited__ = True
    __label__ = "نوع فعالیت"
    name: Mapped[str] = mapped_column(String(100), info={"label": "نام"})
    icon: Mapped[str] = mapped_column(String(40), default="task", info={"label": "آیکن"})
    color: Mapped[str] = mapped_column(String(20), default="#64748b", info={"label": "رنگ"})
    default_duration_min: Mapped[int] = mapped_column(Integer, default=0, info={"label": "مدت پیش‌فرض"})
    is_contact: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "ارتباط با مشتری"})
    auto_sms_template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))       # Module 7
    outcomes: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, info={"label": "نتیجه‌ها"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    show_in_form: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "نمایش در فرم"})
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})


class Activity(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "activities"
    legacy_didar_id: Mapped[str | None] = mapped_column(String(60), index=True)
    __audited__ = True
    __label__ = "فعالیت"
    __display__ = "title"
    type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("activity_types.id"), info={"label": "نوع"})
    title: Mapped[str] = mapped_column(String(300), info={"label": "عنوان"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح"})
    due_date: Mapped[date] = mapped_column(Date, index=True, info={"label": "تاریخ"})
    due_time: Mapped[time | None] = mapped_column(Time, info={"label": "ساعت"})       # None = «ساعت مشخص نیست»
    # due_date + due_time in UTC (09:00 Tehran when there is no time): sorting, reminders, next_activity_at
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_min: Mapped[int] = mapped_column(Integer, default=0, info={"label": "مدت"})
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True, info={"label": "مسئول"})
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    done: Mapped[bool] = mapped_column(Boolean, default=False, index=True, info={"label": "انجام شده"})
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "زمان انجام"})
    done_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    result: Mapped[str | None] = mapped_column(Text, info={"label": "نتیجه"})
    requires_result: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "نیاز به توضیح"})
    outcome: Mapped[str | None] = mapped_column(String(30), info={"label": "پیامد", "labels": OUTCOMES})
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"), index=True,
                                                        info={"label": "شخص"})
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"),
                                                         index=True, info={"label": "شرکت"})
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_items.id", ondelete="SET NULL"),
                                                      index=True, info={"label": "معامله/کارت"})
    # SPEC 5.7: one activity can count for a deal and a case at the same time
    extra_item_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                            info={"label": "موارد مرتبط دیگر"})
    recurrence_rule: Mapped[str | None] = mapped_column(String(200), info={"label": "تکرار"})
    recurrence_parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    recurrence_index: Mapped[int] = mapped_column(Integer, default=1)
    series_date: Mapped[date | None] = mapped_column(Date)      # date the rule gave this occurrence
    cadence_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))            # Module 9
    followup_rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    source: Mapped[str] = mapped_column(String(20), default="user", info={"label": "منبع", "labels": SOURCES})
    postponed_count: Mapped[int] = mapped_column(Integer, default=0, info={"label": "تعداد تعویق"})
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (
        Index("ix_activities_open_owner", "owner_id", "due_at", postgresql_where="done = false AND deleted_at IS NULL"),
        Index("ix_activities_extra_items", "extra_item_ids", postgresql_using="gin"),
    )


class ActivityReminder(IdMixin, TenantMixin, Base):
    __tablename__ = "activity_reminders"
    activity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    offset_min: Mapped[int] = mapped_column(Integer, default=15)
    channel: Mapped[str] = mapped_column(String(20), default="inapp")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class CannedNote(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "canned_notes"
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    activity_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("activity_types.id", ondelete="SET NULL"))


class Note(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "notes"
    __audited__ = True
    __label__ = "یادداشت"
    __display__ = "body"
    body: Mapped[str] = mapped_column(Text, info={"label": "متن"})
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_items.id", ondelete="SET NULL"), index=True)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "سنجاق"})
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Comment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "comments"
    parent_type: Mapped[str] = mapped_column(String(10))           # activity | note
    parent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    body: Mapped[str] = mapped_column(Text)
    mentions: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Reaction(IdMixin, TenantMixin, Base):
    __tablename__ = "reactions"
    target_type: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    emoji: Mapped[str] = mapped_column(String(16))
    __table_args__ = (Index("uq_reaction", "target_id", "user_id", "emoji", unique=True),)


class Attachment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "attachments"
    target_type: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    file_key: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(300))
    size: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str | None] = mapped_column(String(120))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    extra: Mapped[dict] = mapped_column(JSONB, default=dict)


class Hashtag(IdMixin, TenantMixin, TimestampMixin, Base):
    """Note hashtags (Didar settings «یادداشت‌ها»): active ones are offered in the note composer; used ones register themselves."""
    __tablename__ = "hashtags"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)
    __audited__ = True
    __label__ = "هشتگ"
    name: Mapped[str] = mapped_column(String(60), info={"label": "عنوان"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
