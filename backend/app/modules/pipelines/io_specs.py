"""Deal and case export (list view «خروجی») through the shared export framework."""
from sqlalchemy import select

from app.core.visibility import can
from app.modules.identity.models import User
from app.modules.people.models import Company, Person
from app.modules.pipelines.models import LostReason, Pipeline, PipelineItem, Source, Stage, STATUSES, Tag
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.io import ExportSpec, register_exporter

I = PipelineItem
COMMON = {"number": "شماره", "title": "عنوان", "status": "وضعیت", "pipeline": "کاریز", "stage": "مرحله",
          "person": "شخص", "company": "شرکت", "owner": "مسئول", "tags": "برچسب", "source": "شیوه آشنایی",
          "created_at": "تاریخ ثبت", "description": "توضیحات"}
DEAL = {**COMMON, "amount": "مبلغ", "probability": "احتمال موفقیت", "expected_close_date": "تاریخ احتمالی بستن",
        "won_at": "تاریخ موفق", "lost_at": "تاریخ شکست", "lost_reason": "دلیل شکست"}
CASE = {**COMMON, "closed_at": "تاریخ بستن"}


async def _fetch(session, user, filter_, columns, kind):
    await fe.sync_entity(session, kind)
    stmt = fe.apply_filter(select(I).where(I.kind == kind).order_by(I.number), filter_, kind, user,
                           fe.Ctx(user_id=user.id))
    rows = (await session.execute(stmt)).scalars().all()

    async def names(M, col="name"):
        return dict((await session.execute(select(M.id, getattr(M, col)))).all())
    people, comps = await names(Person, "display_name"), await names(Company)
    users, pls, sts = await names(User, "full_name"), await names(Pipeline), await names(Stage)
    srcs, tags, reasons = await names(Source), await names(Tag), await names(LostReason)
    see_all = can(user, "deals.see_others_amount")
    out = []
    for r in rows:
        d = {"number": r.number, "title": r.title, "status": STATUSES.get(r.status), "pipeline": pls.get(r.pipeline_id),
             "stage": sts.get(r.stage_id), "person": people.get(r.person_id, ""), "company": comps.get(r.company_id, ""),
             "owner": users.get(r.owner_id, ""), "tags": [tags.get(t, "") for t in r.tags or []],
             "source": srcs.get(r.source_id, ""), "created_at": jalali.format_jalali_datetime(r.created_at, False),
             "description": r.description or "",
             "amount": r.amount if (see_all or r.owner_id == user.id) else "", "probability": r.probability,
             "expected_close_date": jalali.format_jalali_date(r.expected_close_date, False)
             if r.expected_close_date else "",
             "won_at": jalali.format_jalali_datetime(r.won_at, False) if r.won_at else "",
             "lost_at": jalali.format_jalali_datetime(r.lost_at, False) if r.lost_at else "",
             "closed_at": jalali.format_jalali_datetime(r.closed_at, False) if r.closed_at else "",
             "lost_reason": reasons.get(r.lost_reason_id, "")}
        out.append(d)
    return out


register_exporter(ExportSpec("deal", "معاملات", "deals.manage", DEAL, lambda s, u, f, c: _fetch(s, u, f, c, "deal")))
register_exporter(ExportSpec("case", "کارت‌ها", "cases.manage", CASE, lambda s, u, f, c: _fetch(s, u, f, c, "case")))
