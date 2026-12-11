"""Visibility as a query filter (SPEC 1.3 step 5).

Every list/get query of an owned entity passes through visible(). Users without access
to a row never receive it; users with `hidden.see_titles` receive it masked.
"""
from sqlalchemy import false, literal, or_, select, true

from app.modules.identity.models import Team, TeamMember, User


def can(user, permission: str) -> bool:
    if user is None or not user.is_active:
        return False
    if user.role.is_owner:
        return True
    return permission in (user.role.permissions or [])


def sees_all(user) -> bool:
    return user.role.is_owner or can(user, "visibility.see_all")


def _my_team_ids(user):
    return select(TeamMember.team_id).where(TeamMember.user_id == user.id).union(
        select(Team.id).where(Team.manager_user_id == user.id))


def users_in_same_visibility_group(user):
    if user.visibility_group_id is None:
        return select(User.id).where(User.id == user.id)
    return select(User.id).where(User.visibility_group_id == user.visibility_group_id)


def users_in_my_teams(user):
    """Team mates; managers also see everyone in teams they manage."""
    return select(TeamMember.user_id).where(TeamMember.team_id.in_(_my_team_ids(user)))


def visibility_clause(user, entity: str, Model):
    """SQL boolean deciding if a row is visible, or None when everything is."""
    if sees_all(user):
        return None
    rules = (user.visibility_group.rules if user.visibility_group else {}) or {}
    level = rules.get(entity, "owner_only")
    if level == "everyone":
        return None
    cond = Model.owner_id == user.id
    if hasattr(Model, "related_user_ids"):
        cond = or_(cond, Model.related_user_ids.contains([user.id]))
    if level == "owner_and_group":
        cond = or_(cond, Model.owner_id.in_(users_in_same_visibility_group(user)))
    elif level == "owner_and_team":
        cond = or_(cond, Model.owner_id.in_(users_in_my_teams(user)))
    return cond


def visible(stmt, user, entity: str, Model):
    cond = visibility_clause(user, entity, Model)
    return stmt if cond is None else stmt.where(cond)


def with_visibility_flag(stmt, user, entity: str, Model):
    """For list screens: users with hidden.see_titles get all rows plus an `is_visible`
    column; the serializer then masks hidden rows (title only, no amount, no link).
    Everyone else gets only visible rows (flag always true)."""
    cond = visibility_clause(user, entity, Model)
    if cond is None:
        return stmt.add_columns(true().label("is_visible"))
    if can(user, "hidden.see_titles"):
        from sqlalchemy import case
        return stmt.add_columns(case((cond, true()), else_=false()).label("is_visible"))
    return stmt.where(cond).add_columns(true().label("is_visible"))


def mask_row(data: dict, title_field: str = "title") -> dict:
    return {"id": None, title_field: data.get(title_field), "masked": True}
