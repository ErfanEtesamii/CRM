"""Module 5 registrations: filter fields for activities, the deactivation wizard
(planned activities move with their owner), merge children and entity names."""
from sqlalchemy import or_

from app.core.visibility import visibility_clause
from app.modules.activities.models import Activity, Note, OUTCOMES, SOURCES
from app.modules.identity.service import Owned, register_owned
from app.modules.people import service as people_svc
from app.shared import filter_engine as fe
from app.shared.entities import register_entity_name

register_entity_name("activities", "فعالیت")
register_entity_name("activity_types", "نوع فعالیت")
register_entity_name("notes", "یادداشت")
register_entity_name("activity", "فعالیت")

A = Activity


def activity_visibility(user):
    """Activities follow the deal visibility level of the user's group, and everyone
    always sees activities they created or that are assigned to them (DECISIONS)."""
    cond = visibility_clause(user, "deal", A)
    if cond is None:
        return None
    return or_(cond, A.created_by == user.id)


def visible_activities(stmt, user):
    cond = activity_visibility(user)
    return stmt if cond is None else stmt.where(cond)


fe.register_entity("activity", A, "فعالیت", visibility_entity=None)
G = "فعالیت:"
for f in [
    fe.FieldDef("activity.title", "عنوان", "text", lambda: A.title, group=G),
    fe.FieldDef("activity.type_id", "نوع فعالیت", "relation", lambda: A.type_id, group=G),
    fe.FieldDef("activity.owner_id", "مسئول", "user", lambda: A.owner_id, group=G),
    fe.FieldDef("activity.created_by", "ایجادکننده", "user", lambda: A.created_by, group=G),
    fe.FieldDef("activity.done", "انجام شده", "bool", lambda: A.done, group=G),
    fe.FieldDef("activity.due_date", "تاریخ", "date", lambda: A.due_date, group=G),
    fe.FieldDef("activity.done_at", "زمان انجام", "datetime", lambda: A.done_at, group=G),
    fe.FieldDef("activity.outcome", "پیامد", "enum", lambda: A.outcome, group=G,
                options=[{"value": k, "label": v} for k, v in OUTCOMES.items()]),
    fe.FieldDef("activity.source", "منبع", "enum", lambda: A.source, group=G,
                options=[{"value": k, "label": v} for k, v in SOURCES.items()]),
    fe.FieldDef("activity.postponed_count", "تعداد تعویق", "number", lambda: A.postponed_count, group=G),
    fe.FieldDef("activity.person_id", "شخص", "relation", lambda: A.person_id, group=G),
    fe.FieldDef("activity.company_id", "شرکت", "relation", lambda: A.company_id, group=G),
    fe.FieldDef("activity.item_id", "معامله/کارت", "relation", lambda: A.item_id, group=G),
    fe.FieldDef("activity.description", "توضیح", "text", lambda: A.description, group=G),
    fe.FieldDef("activity.result", "نتیجه", "text", lambda: A.result, group=G),
]:
    fe.register_field("activity", f)

register_owned(Owned("activities", "فعالیت‌های برنامه‌ریزی‌شده", Activity,
                     open_clause=lambda m: (m.done.is_(False)) & (m.deleted_at.is_(None))))

for key, label, model, col, ent in (
        ("activities_person", "فعالیت‌ها", Activity, "person_id", "person"),
        ("activities_company", "فعالیت‌ها", Activity, "company_id", "company"),
        ("notes_person", "یادداشت‌ها", Note, "person_id", "person"),
        ("notes_company", "یادداشت‌ها", Note, "company_id", "company")):
    people_svc.register_child(people_svc.ChildRef(key, label, model, col, ent))
