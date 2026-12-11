"""Module 4 registrations: filter fields for deals and cases (Didar's list), search, the
deactivation wizard, merge children, customer-360 provider and entity names."""
from sqlalchemy import String, cast, func, or_, select, type_coerce
from sqlalchemy.dialects.postgresql import ARRAY

from app.core.visibility import visible
from app.modules.identity.service import Owned, register_owned
from app.modules.people import service as people_svc
from app.modules.people.models import Company, ContactGroupMember, Person
from app.modules.pipelines.models import (DealLine, ItemPerson, PAYMENT_STATUSES, PipelineItem, PRIORITIES,
                                          StageHistory, STATUSES)
from app.shared import filter_engine as fe
from app.shared.entities import register_entity_name
from app.shared.search import Hit, SearchProvider, rank, register_provider

register_entity_name("pipeline_items", "مورد")
register_entity_name("pipelines", "کاریز")
register_entity_name("stages", "مرحله")
register_entity_name("deal", "معامله")
register_entity_name("case", "کارت")

I = PipelineItem


def _opts(d):
    return [{"value": k, "label": v} for k, v in d.items()]


def _tags():
    return type_coerce(cast(I.tags, ARRAY(String)), ARRAY(String))


def _person_groups():
    agg = func.array_agg(cast(ContactGroupMember.group_id, String))
    return type_coerce(select(agg).where(ContactGroupMember.member_id == I.person_id)
                       .correlate(I).scalar_subquery(), ARRAY(String))


def _lines_count():
    return select(func.count()).select_from(DealLine).where(DealLine.item_id == I.id).correlate(I).scalar_subquery()


def _register(kind: str, label: str):
    fe.register_entity(kind, I, label, visibility_entity=kind)
    G = f"{label}:"
    fields = [
        fe.FieldDef(f"{kind}.title", "عنوان", "text", lambda: I.title, group=G),
        fe.FieldDef(f"{kind}.number", "شماره", "number", lambda: I.number, group=G),
        fe.FieldDef(f"{kind}.status", "وضعیت", "enum", lambda: I.status, group=G,
                    options=_opts({k: v for k, v in STATUSES.items()
                                   if (k != "closed") == (kind == "deal") or k == "open"})),
        fe.FieldDef(f"{kind}.owner_id", "مسئول", "user", lambda: I.owner_id, group=G),
        fe.FieldDef(f"{kind}.related_users", "کاربر مرتبط", "tags",
                    lambda: type_coerce(cast(I.related_user_ids, ARRAY(String)), ARRAY(String)), group=G),
        fe.FieldDef(f"{kind}.pipeline_id", "کاریز", "relation", lambda: I.pipeline_id, group=G),
        fe.FieldDef(f"{kind}.stage_id", "مرحله", "relation", lambda: I.stage_id, group=G),
        fe.FieldDef(f"{kind}.person_id", "شخص", "relation", lambda: I.person_id, group=G),
        fe.FieldDef(f"{kind}.company_id", "شرکت", "relation", lambda: I.company_id, group=G),
        fe.FieldDef(f"{kind}.tags", "برچسب", "tags", _tags, group=G),
        fe.FieldDef(f"{kind}.source_id", "شیوه آشنایی", "relation", lambda: I.source_id, group=G),
        fe.FieldDef(f"{kind}.referrer_person_id", "معرف", "relation", lambda: I.referrer_person_id, group=G),
        fe.FieldDef(f"{kind}.description", "توضیحات", "text", lambda: I.description, group=G),
        fe.FieldDef(f"{kind}.priority", "اولویت", "enum", lambda: I.priority, group=G, options=_opts(PRIORITIES)),
        fe.FieldDef(f"{kind}.created_at", "تاریخ ثبت", "datetime", lambda: I.created_at, group=G),
        fe.FieldDef(f"{kind}.updated_at", "تاریخ آخرین ویرایش", "datetime", lambda: I.updated_at, group=G),
        fe.FieldDef(f"{kind}.created_by", "ایجادکننده", "user", lambda: I.created_by, group=G),
        fe.FieldDef(f"{kind}.stage_entered_at", "تاریخ ورود به مرحله", "datetime", lambda: I.stage_entered_at,
                    group=G),
        fe.FieldDef(f"{kind}.pipeline_entered_at", "تاریخ ورود به کاریز", "datetime", lambda: (
            select(func.max(StageHistory.moved_at)).where(
                StageHistory.item_id == I.id,
                or_(StageHistory.from_pipeline_id.is_(None), StageHistory.from_pipeline_id != I.pipeline_id),
                StageHistory.to_pipeline_id == I.pipeline_id).correlate(I).scalar_subquery()), group=G),
        fe.FieldDef(f"{kind}.last_activity_done_at", "تاریخ آخرین فعالیت انجام‌شده", "datetime",
                    lambda: I.last_activity_done_at, group=G),
        fe.FieldDef(f"{kind}.next_activity_at", "تاریخ فعالیت بعدی", "datetime", lambda: I.next_activity_at,
                    group=G),
        fe.FieldDef(f"{kind}.has_next_activity", "فعالیت برنامه‌ریزی‌شده دارد", "bool",
                    lambda: I.has_next_activity, group=G),
        fe.FieldDef(f"{kind}.has_overdue", "فعالیت عقب‌افتاده دارد", "bool", lambda: I.has_overdue, group=G),
        fe.FieldDef(f"{kind}.is_stagnant", "راکد", "bool", lambda: I.is_stagnant, group=G),
        fe.FieldDef(f"{kind}.is_rotten", "فاسد شده", "bool", lambda: I.is_rotten, group=G),
        fe.FieldDef(f"{kind}.health_score", "امتیاز سلامت", "number", lambda: I.health_score, group=G),
        fe.FieldDef(f"{kind}.external_ref", "شناسه خارجی", "text", lambda: I.external_ref, group=G),
        fe.FieldDef(f"{kind}.closed_at", "تاریخ بستن", "datetime", lambda: I.closed_at, group=G),
        fe.FieldDef("person.display_name", "نام شخص", "text", lambda: Person.display_name, group="شخص:",
                    joins=(fe.Join("person", Person, lambda: Person.id == I.person_id),)),
        fe.FieldDef("person.groups", "گروه شخص", "tags", _person_groups, group="شخص:"),
        fe.FieldDef("company.name", "نام شرکت", "text", lambda: Company.name, group="شرکت:",
                    joins=(fe.Join("company", Company, lambda: Company.id == I.company_id),)),
    ]
    if kind == "deal":
        fields += [
            fe.FieldDef("deal.amount", "قیمت", "money", lambda: I.amount, group=G),
            fe.FieldDef("deal.currency", "نوع ارز", "enum", lambda: I.currency, group=G,
                        options=[{"value": "IRR", "label": "ریال"}, {"value": "USD", "label": "دلار"},
                                 {"value": "EUR", "label": "یورو"}]),
            fe.FieldDef("deal.probability", "احتمال موفقیت", "number", lambda: I.probability, group=G),
            fe.FieldDef("deal.expected_close_date", "تاریخ احتمالی بستن", "date", lambda: I.expected_close_date,
                        group=G),
            fe.FieldDef("deal.payment_status", "وضعیت پرداخت", "enum", lambda: I.payment_status, group=G,
                        options=_opts(PAYMENT_STATUSES)),
            fe.FieldDef("deal.won_at", "تاریخ موفق", "datetime", lambda: I.won_at, group=G),
            fe.FieldDef("deal.lost_at", "تاریخ شکست", "datetime", lambda: I.lost_at, group=G),
            fe.FieldDef("deal.lost_reason_id", "دلیل شکست", "relation", lambda: I.lost_reason_id, group=G),
            fe.FieldDef("deal.lost_note", "توضیح دلیل شکست", "text", lambda: I.lost_note, group=G),
            fe.FieldDef("deal.lines_count", "تعداد محصول", "number", _lines_count, group=G),
        ]
    for f in fields:
        fe.register_field(kind, f)


_register("deal", "معامله")
_register("case", "کارت")

register_owned(Owned("deals", "معاملات جاری", PipelineItem,
                     open_clause=lambda m: (m.kind == "deal") & (m.status == "open")))
register_owned(Owned("cases", "کارت‌های باز", PipelineItem,
                     open_clause=lambda m: (m.kind == "case") & (m.status == "open")))

# merge: deals and cases follow the surviving person / company
for key, label, model, col, ent in (
        ("items_person", "معاملات و کارت‌ها", PipelineItem, "person_id", "person"),
        ("items_referrer", "معرف معاملات", PipelineItem, "referrer_person_id", "person"),
        ("item_people", "افراد درگیر در معامله", ItemPerson, "person_id", "person"),
        ("items_company", "معاملات و کارت‌ها", PipelineItem, "company_id", "company")):
    people_svc.register_child(people_svc.ChildRef(key, label, model, col, ent))


@people_svc.register_stats_provider
async def _won_deals_stats(session, person_ids):
    """Customer 360: won deals count as purchases until invoices exist (Module 6 refines LTV)."""
    rows = (await session.execute(select(
        I.person_id, func.coalesce(func.sum(I.amount), 0), func.count(), func.max(I.won_at)).where(
        I.person_id.in_(person_ids), I.kind == "deal", I.status == "won", I.deleted_at.is_(None))
        .group_by(I.person_id))).all()
    return {pid: {"ltv": int(s), "orders_count": int(c), "last_purchase_at": w} for pid, s, c, w in rows}


async def _search(session, user, q, kind):
    stmt = (select(I, func.similarity(I.search_text, q).label("sim"))
            .where(I.kind == kind, I.deleted_at.is_(None),
                   or_(I.search_text.contains(q), I.search_text.op("%")(q)))
            .order_by(func.similarity(I.search_text, q).desc()).limit(20))
    stmt = visible(stmt, user, kind, I)
    from app.modules.pipelines.models import STATUSES as S
    return [Hit(kind, str(it.id), f"{it.title}", f"#{it.number} · {S.get(it.status, '')}",
                f"/{'deals' if kind == 'deal' else 'cases'}/{it.id}",
                rank(q, [str(it.number), f"#{it.number}", (it.external_ref or "").lower()], it.search_text,
                     float(sim or 0)))
            for it, sim in (await session.execute(stmt)).all()]


register_provider(SearchProvider("deal", "معاملات", lambda s, u, q: _search(s, u, q, "deal")))
register_provider(SearchProvider("case", "کارت‌ها", lambda s, u, q: _search(s, u, q, "case")))
