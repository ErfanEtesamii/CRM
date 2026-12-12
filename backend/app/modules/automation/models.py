"""Module 9 tables (SPEC 9.1): automation rules and runs, stage cadences, assignment rules."""
from datetime import datetime
import uuid

from sqlalchemy import (Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

RUN_STATUSES = {"queued": "در صف", "running": "در حال اجرا", "waiting": "در انتظار", "done": "انجام شد",
                "failed": "ناموفق", "skipped": "رد شد", "cancelled": "لغو شد"}
ASSIGN_METHODS = {"round_robin": "نوبتی", "weighted": "نوبتی وزن‌دار", "least_open": "کم‌کارترین"}
APPLIES_ON = {"created": "هنگام ساخته شدن", "stage_entered": "ورود به مرحله", "pipeline_entered": "ورود به کاریز"}


class AutomationRule(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "automation_rules"
    __audited__ = True
    __label__ = "قانون اتوماسیون"
    name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال", "bool": ("غیرفعال", "فعال")})
    trigger: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "رویداد شروع"})
    conditions: Mapped[dict | None] = mapped_column(JSONB, info={"label": "شرط‌ها"})
    actions: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "اقدام‌ها"})
    run_as_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), info={"label": "اجرا به نام"})
    max_runs_per_item: Mapped[int | None] = mapped_column(Integer, info={"label": "حداکثر اجرا برای هر مورد"})
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AutomationRun(IdMixin, TenantMixin, Base):
    __tablename__ = "automation_runs"
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("automation_rules.id", ondelete="CASCADE"), index=True)
    rule_version: Mapped[int] = mapped_column(Integer, default=1)
    trigger_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    dedupe_key: Mapped[str] = mapped_column(String(300))
    entity_type: Mapped[str | None] = mapped_column(String(30))     # deal | case | person | company | activity
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    current_step: Mapped[int] = mapped_column(Integer, default=0)
    resume_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    depth: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    # The run keeps the actions it started with, so editing the rule never changes a waiting run (SPEC 9.7).
    actions_snapshot: Mapped[list] = mapped_column(JSONB, default=list)
    run_as_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    context: Mapped[dict] = mapped_column(JSONB, default=dict)      # trigger payload + extras for placeholders
    wait_state: Mapped[dict | None] = mapped_column(JSONB)          # {"until": filter, "deadline": iso, "on_timeout"}
    log: Mapped[list] = mapped_column(JSONB, default=list)
    fire_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("rule_id", "dedupe_key", name="uq_automation_runs_rule_key"),
                      Index("ix_automation_runs_waiting", "status", "resume_at"))


class AutomationWatermark(Base):
    """Time-based triggers: the end of the last window evaluated for a rule (never miss, never double-fire)."""
    __tablename__ = "automation_watermarks"
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("automation_rules.id", ondelete="CASCADE"),
                                               primary_key=True)
    last_to: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CadenceTemplate(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "cadence_templates"
    __audited__ = True
    __label__ = "کادنس"
    name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    steps: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "گام‌ها"})
    on_stage_exit: Mapped[str] = mapped_column(String(15), default="cancel_open",
                                               info={"label": "هنگام خروج از مرحله",
                                                     "labels": {"cancel_open": "لغو باز‌ها", "keep": "نگه‌داشتن"}})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})


class CadenceRun(IdMixin, TenantMixin, Base):
    __tablename__ = "cadence_runs"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    stage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cadence_templates.id", ondelete="CASCADE"))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    base_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_activity_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    pending_steps: Mapped[list] = mapped_column(JSONB, default=list)      # steps waiting for their condition
    status: Mapped[str] = mapped_column(String(12), default="active")     # active | cancelled | done
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("tenant_id", "dedupe_key", name="uq_cadence_runs_key"),)


class CadenceSmsLink(Base):
    """Connects a cadence SMS to its activity so the activity completes when the SMS is sent."""
    __tablename__ = "cadence_sms_links"
    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    activity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    auto_complete: Mapped[bool] = mapped_column(Boolean, default=True)


class AssignmentRule(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "assignment_rules"
    __audited__ = True
    __label__ = "قانون تخصیص خودکار"
    name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال", "bool": ("غیرفعال", "فعال")})
    entity: Mapped[str] = mapped_column(String(10), default="deal", info={"label": "نوع"})
    applies_on: Mapped[str] = mapped_column(String(20), default="created",
                                            info={"label": "زمان اجرا", "labels": APPLIES_ON})
    conditions: Mapped[dict | None] = mapped_column(JSONB, info={"label": "شرط‌ها"})
    target_type: Mapped[str] = mapped_column(String(10), default="team", info={"label": "هدف"})
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    method: Mapped[str] = mapped_column(String(15), default="round_robin",
                                        info={"label": "روش", "labels": ASSIGN_METHODS})
    respect_attendance: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "فقط حاضرین"})
    max_open_per_user: Mapped[int | None] = mapped_column(Integer, info={"label": "حداکثر مورد باز برای هر نفر"})
    fallback_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"),
                                                               info={"label": "کاربر جایگزین", "ref": "User"})


class AssignmentPointer(TenantMixin, Base):
    """Round-robin pointer and smooth-weighted state, one row per rule (or cadence step) key."""
    __tablename__ = "assignment_pointers"
    __mapper_args__ = {"primary_key": ["tenant_id", "key"]}
    key: Mapped[str] = mapped_column(String(120))
    last_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    state: Mapped[dict] = mapped_column(JSONB, default=dict)


class AssignmentLog(IdMixin, TenantMixin, Base):
    __tablename__ = "assignment_log"
    rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str | None] = mapped_column(String(60))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
