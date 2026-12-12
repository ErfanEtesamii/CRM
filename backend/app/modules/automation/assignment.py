"""Module 9.5 — auto-assignment: ordered rules, round-robin / smooth weighted / least-open, attendance hook,
fallback user, pointer row lock, assignment log, notification of the new owner."""
from datetime import datetime
import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.base import utcnow
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.events import subscribe
from app.modules.automation.common import conditions_match
from app.modules.automation.models import AssignmentLog, AssignmentPointer, AssignmentRule
from app.modules.identity.models import Team, TeamMember, User
from app.modules.pipelines import service as pipe_svc
from app.modules.pipelines.models import PipelineItem
from app.shared.notifications import notify

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- attendance hook (stub behind an interface)

class AttendanceProvider:
    """Interface to the attendance system (Telegram check-in project). The default says everybody is present;
    the real one (HTTP call to the attendance API) is plugged in with set_attendance_provider()."""

    async def is_present(self, session, user_id: uuid.UUID, at: datetime) -> bool:
        return True


_attendance: AttendanceProvider = AttendanceProvider()


def set_attendance_provider(p: AttendanceProvider | None):
    global _attendance
    _attendance = p or AttendanceProvider()


def get_attendance_provider() -> AttendanceProvider:
    return _attendance


# ---------------------------------------------------------------- picking

async def team_members(session, team_id) -> list[tuple[uuid.UUID, int]]:
    """Active members of a team with their weights, in a stable order (by user id)."""
    rows = (await session.execute(
        select(TeamMember.user_id, TeamMember.weight).join(User, User.id == TeamMember.user_id)
        .where(TeamMember.team_id == team_id, User.is_active.is_(True), User.tenant_id == current_tenant_id())
    )).all()
    return sorted(((uid, max(int(w or 1), 1)) for uid, w in rows), key=lambda r: str(r[0]))


async def open_count(session, user_id, kind: str = "deal") -> int:
    return (await session.execute(select(func.count()).select_from(PipelineItem).where(
        PipelineItem.owner_id == user_id, PipelineItem.status == "open", PipelineItem.kind == kind,
        PipelineItem.deleted_at.is_(None), PipelineItem.tenant_id == current_tenant_id()))).scalar_one()


def _next_after(last, ids: list):
    after = [u for u in ids if last is None or str(u) > str(last)]
    return after[0] if after else ids[0]


def pick(method: str, members: list[tuple[uuid.UUID, int]], last_user_id, state: dict, counts: dict | None = None):
    """Pure choice. Returns (user_id, new_state). `members` is sorted by user id."""
    ids = [m[0] for m in members]
    if method == "least_open":
        counts = counts or {}
        low = min(counts.get(u, 0) for u in ids)
        tied = [u for u in ids if counts.get(u, 0) == low]
        return _next_after(last_user_id, tied) if len(tied) > 1 else tied[0], state
    if method == "weighted":
        total = sum(w for _, w in members)
        cw = {u: int((state.get("cw") or {}).get(str(u), 0)) for u in ids}
        for u, w in members:
            cw[u] += w
        best = max(ids, key=lambda u: (cw[u], -ids.index(u)))
        cw[best] -= total
        return best, {"cw": {str(u): v for u, v in cw.items()}}
    return _next_after(last_user_id, ids), state


async def _locked_pointer(session, key: str) -> AssignmentPointer:
    await session.execute(pg_insert(AssignmentPointer).values(tenant_id=current_tenant_id(), key=key, state={})
                          .on_conflict_do_nothing())
    return (await session.execute(select(AssignmentPointer).where(
        AssignmentPointer.tenant_id == current_tenant_id(), AssignmentPointer.key == key)
        .with_for_update().execution_options(populate_existing=True))).scalar_one()


async def eligible(session, members, *, respect_attendance=False, max_open=None, kind="deal", now=None):
    out = []
    now = now or utcnow()
    for uid, w in members:
        if respect_attendance and not await _attendance.is_present(session, uid, now):
            continue
        if max_open and await open_count(session, uid, kind) >= max_open:
            continue
        out.append((uid, w))
    return out


async def pick_user(session, *, key: str, team_id, method: str = "round_robin", respect_attendance: bool = False,
                    max_open: int | None = None, kind: str = "deal"):
    """Choose a member of the team and advance the pointer (row-locked so concurrent items never collide).
    Returns None when nobody is eligible."""
    members = await eligible(session, await team_members(session, team_id), respect_attendance=respect_attendance,
                             max_open=max_open, kind=kind)
    if not members:
        return None
    ptr = await _locked_pointer(session, key)
    counts = {u: await open_count(session, u, kind) for u, _ in members} if method == "least_open" else None
    user_id, ptr.state = pick(method, members, ptr.last_user_id, ptr.state or {}, counts)
    ptr.last_user_id = user_id
    return user_id


async def preview(session, rule: AssignmentRule, n: int = 5) -> list[dict]:
    """«Who is next»: simulates the next picks without touching the pointer."""
    if rule.target_type == "user":
        return [{"user_id": str(rule.target_id)}] * 1
    members = await eligible(session, await team_members(session, rule.target_id),
                             respect_attendance=rule.respect_attendance, max_open=rule.max_open_per_user,
                             kind=rule.entity)
    if not members:
        return [{"user_id": str(rule.fallback_user_id) if rule.fallback_user_id else None, "fallback": True}]
    ptr = (await session.execute(select(AssignmentPointer).where(
        AssignmentPointer.tenant_id == current_tenant_id(), AssignmentPointer.key == str(rule.id)))).scalar_one_or_none()
    last, state = (ptr.last_user_id, dict(ptr.state or {})) if ptr else (None, {})
    counts = {u: await open_count(session, u, rule.entity) for u, _ in members}
    out = []
    for _ in range(n):
        u, state = pick(rule.method, members, last, state, counts)
        out.append({"user_id": str(u)})
        last = u
        counts[u] = counts.get(u, 0) + 1
    names = dict((await session.execute(select(User.id, User.full_name).where(
        User.id.in_([uuid.UUID(o["user_id"]) for o in out])))).all())
    for o in out:
        o["name"] = names.get(uuid.UUID(o["user_id"]))
    return out


# ---------------------------------------------------------------- applying a rule to an item

async def set_owner(session, item: PipelineItem, user_id, rule: AssignmentRule | None, reason: str | None = None):
    """Sets the owner, writes the assignment log, notifies the new owner (important notification, which the bots
    forward) and moves the item's planned cadence activities to the new owner (SPEC 9.5)."""
    from app.modules.activities.models import Activity
    if user_id is None:
        return None
    old = item.owner_id
    if old != user_id:
        await pipe_svc.update_item(session, item, {"owner_id": user_id}, user=None)
        for a in (await session.execute(select(Activity).where(
                Activity.item_id == item.id, Activity.done.is_(False), Activity.deleted_at.is_(None),
                Activity.source == "cadence", Activity.owner_id == old))).scalars():
            a.owner_id = user_id
    session.add(AssignmentLog(rule_id=rule.id if rule else None, item_id=item.id, user_id=user_id,
                              reason=reason or (rule.method if rule else None)))
    if old != user_id:
        owner = await session.get(User, user_id)
        if owner is not None and owner.is_active:
            await notify(session, owner, "assigned_to_me", f"«{item.title}» به شما واگذار شد",
                         link=f"/{'deals' if item.kind == 'deal' else 'cases'}/{item.id}")
    await session.flush()
    return user_id


async def assign(session, item: PipelineItem, applies: set[str]) -> uuid.UUID | None:
    """SPEC 9.5. The first active rule (by order) whose conditions match decides; no match keeps the owner."""
    if item.status != "open" or item.deleted_at is not None:
        return None
    rules = (await session.execute(select(AssignmentRule).where(
        AssignmentRule.tenant_id == current_tenant_id(), AssignmentRule.active.is_(True),
        AssignmentRule.entity == item.kind, AssignmentRule.applies_on.in_(applies))
        .order_by(AssignmentRule.order, AssignmentRule.created_at))).scalars().all()
    tok = set_actor(Actor(type="automation", name="تخصیص خودکار"))
    try:
        for rule in rules:
            if not await conditions_match(session, rule.conditions, item.kind, item.id):
                continue
            if rule.target_type == "user":
                return await set_owner(session, item, rule.target_id, rule)
            uid = await pick_user(session, key=str(rule.id), team_id=rule.target_id, method=rule.method,
                                  respect_attendance=rule.respect_attendance, max_open=rule.max_open_per_user,
                                  kind=item.kind)
            if uid is None:
                return await set_owner(session, item, rule.fallback_user_id, rule, reason="no_eligible_member")
            return await set_owner(session, item, uid, rule)
        return None
    finally:
        tok.var.reset(tok)


# ---------------------------------------------------------------- events

@subscribe("deal.created", "case.created")
async def _on_created(session, evt):
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await assign(session, item, {"created", "pipeline_entered"})


@subscribe("item.stage_changed")
async def _on_stage(session, evt):
    item = await session.get(PipelineItem, evt.entity_id)
    if item is None:
        return
    p = evt.payload or {}
    applies = {"stage_entered"}
    if p.get("from_pipeline_id") != p.get("to_pipeline_id"):
        applies.add("pipeline_entered")
    await assign(session, item, applies)
