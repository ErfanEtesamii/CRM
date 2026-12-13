"""Module 11 API: dashboard, reports (+drill-down, XLSX), favourites, goals, RFM. Everything needs `reports.view`."""
import io
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import db, require
from app.modules.analytics import dashboard as dash
from app.modules.analytics import facts, goals as goals_mod, reports, rfm
from app.modules.analytics.metrics import Filters
from app.modules.analytics.models import DashboardLayout, Goal, ReportFavorite

router = APIRouter(prefix="/analytics", tags=["analytics"])
VIEW = require("reports.view")
MANAGE = require("settings.manage")


def nf(m="یافت نشد"):
    return HTTPException(404, detail={"code": "not_found", "message": m})


def _filters(request: Request) -> Filters:
    try:
        return Filters.from_params(dict(request.query_params))
    except (ValueError, KeyError) as e:
        raise HTTPException(422, detail={"code": "invalid", "message": str(e) or "پارامتر نامعتبر"})


def _public(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "_cells"}


@router.get("/catalog")
async def catalog(user=Depends(VIEW)):
    groups: dict = {}
    for k, (g, title, _, axes) in reports.REPORTS.items():
        groups.setdefault(g, []).append({"key": k, "title": title, "axes": list(axes)})
    return {"groups": [{"group": g, "reports": v} for g, v in groups.items()], "widgets": [{"key": k, "title": t, "report": r, "info": i} for k, t, r, i in dash.WIDGETS]}


@router.get("/dashboard")
async def dashboard(request: Request, user=Depends(VIEW), session: AsyncSession = Depends(db)):
    f = _filters(request)
    if request.query_params.get("pipeline_id"):
        f.pipeline_ids = [uuid.UUID(request.query_params["pipeline_id"])]
    if request.query_params.get("user_id"):
        f.user_ids = [uuid.UUID(request.query_params["user_id"])]
    return {"period": {"start": f.start.isoformat(), "end": f.end.isoformat()}, "data": await dash.build(session, f, user)}


@router.get("/dashboard/layout")
async def get_layout(user=Depends(VIEW), session: AsyncSession = Depends(db)):
    mine = (await session.execute(select(DashboardLayout).where(DashboardLayout.user_id == user.id))).scalars().first()
    default = (await session.execute(select(DashboardLayout).where(DashboardLayout.user_id.is_(None)))).scalars().first()
    return {"layout": (mine or default).layout if (mine or default) else {"order": [k for k, *_ in dash.WIDGETS], "hidden": []}, "is_default": mine is None}


class LayoutIn(BaseModel):
    order: list[str]
    hidden: list[str] = []


@router.put("/dashboard/layout")
async def put_layout(body: LayoutIn, user=Depends(VIEW), session: AsyncSession = Depends(db)):
    row = (await session.execute(select(DashboardLayout).where(DashboardLayout.user_id == user.id))).scalars().first() or DashboardLayout(user_id=user.id)
    row.layout = body.model_dump()
    session.add(row)
    await session.commit()
    return {"ok": True}


@router.post("/dashboard/layout/publish")
async def publish_layout(body: LayoutIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    row = (await session.execute(select(DashboardLayout).where(DashboardLayout.user_id.is_(None)))).scalars().first() or DashboardLayout(user_id=None)
    row.layout = body.model_dump()
    session.add(row)
    await session.commit()
    return {"ok": True}


@router.get("/reports/{name}")
async def report(name: str, request: Request, axis: str = "time", user=Depends(VIEW), session: AsyncSession = Depends(db)):
    if name not in reports.REPORTS:
        raise nf("گزارش پیدا نشد")
    return _public(await reports.run_report(session, name, _filters(request), user, axis))


@router.get("/reports/{name}/drill")
async def drill(name: str, request: Request, bucket: str, series: str, axis: str = "time", user=Depends(VIEW), session: AsyncSession = Depends(db)):
    """The records behind one cell of a report: exactly the ones the bar counted."""
    if name not in reports.REPORTS:
        raise nf("گزارش پیدا نشد")
    r = await reports.run_report(session, name, _filters(request), user, axis)
    ids = r["_cells"].get(f"{bucket}|{series}", [])
    return {"count": len(ids), "items": await _describe(session, name, ids, user)}


async def _describe(session, name, ids, user):
    from app.core.visibility import can
    from app.modules.analytics.metrics import Ctx
    from app.modules.analytics.models import FactCase, FactDeal
    ids = list(dict.fromkeys(ids))[:500]
    if not ids:
        return []
    if name in ("activities", "on_time"):
        from app.modules.activities.models import Activity
        return [{"id": str(a.id), "title": a.title, "entity": "activity", "at": a.done_at} for a in (await session.execute(select(Activity).where(Activity.id.in_(ids)))).scalars()]
    ctx = Ctx(user)
    out = []
    for M_, ent in ((FactDeal, "deal"), (FactCase, "case")):
        for r in (await session.execute(select(M_).where(M_.item_id.in_(ids)))).scalars():
            out.append({"id": str(r.item_id), "number": r.number, "title": r.title, "status": r.status, "entity": ent,
                        "amount": ctx.amt(r) if ent == "deal" else None, "owner_id": str(r.owner_id) if r.owner_id else None})
    return out


@router.get("/reports/{name}/export")
async def export(name: str, request: Request, axis: str = "time", user=Depends(VIEW), session: AsyncSession = Depends(db)):
    if name not in reports.REPORTS:
        raise nf("گزارش پیدا نشد")
    r = await reports.run_report(session, name, _filters(request), user, axis)
    return Response(reports.to_xlsx(r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename=report-{name}.xlsx"})


class FavIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    report: str
    filters: dict = {}


@router.get("/favorites")
async def favorites(user=Depends(VIEW), session: AsyncSession = Depends(db)):
    return [{"id": str(f.id), "name": f.name, "report": f.report, "filters": f.filters}
            for f in (await session.execute(select(ReportFavorite).where(ReportFavorite.user_id == user.id).order_by(ReportFavorite.created_at))).scalars()]


@router.post("/favorites", status_code=201)
async def add_favorite(body: FavIn, user=Depends(VIEW), session: AsyncSession = Depends(db)):
    if body.report not in reports.REPORTS:
        raise HTTPException(422, detail={"code": "invalid", "message": "گزارش نامعتبر است"})
    f = ReportFavorite(user_id=user.id, name=body.name, report=body.report, filters=body.filters)
    session.add(f)
    await session.commit()
    return {"id": str(f.id)}


@router.delete("/favorites/{fid}", status_code=204)
async def del_favorite(fid: uuid.UUID, user=Depends(VIEW), session: AsyncSession = Depends(db)):
    f = await session.get(ReportFavorite, fid)
    if f is None or f.user_id != user.id:
        raise nf()
    await session.delete(f)
    await session.commit()


# ---------------------------------------------------------------- goals

class GoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    kind: str
    unit: str = "count"
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    activity_type_ids: list[uuid.UUID] = []
    scope: str = Field(default="all", pattern="^(all|user|team)$")
    scope_id: uuid.UUID | None = None
    period: str = Field(default="monthly", pattern="^(monthly|seasonal|yearly)$")
    recurring: bool = True
    start_date: date
    target: int = Field(ge=0)
    user_targets: dict | None = None
    active: bool = True


def _check_goal(b: GoalIn):
    if b.kind not in goals_mod.KINDS:
        raise HTTPException(422, detail={"code": "invalid", "message": "نوع هدف نامعتبر است"})
    if b.kind == "deals_advanced" and not b.stage_id:
        raise HTTPException(422, detail={"code": "invalid", "message": "برای «معاملات جلو رفته» مرحله را انتخاب کنید"})
    if b.scope != "all" and not b.scope_id:
        raise HTTPException(422, detail={"code": "invalid", "message": "محدوده را انتخاب کنید"})


@router.get("/goals")
async def list_goals(active: bool = True, mine: bool = False, user=Depends(VIEW), session: AsyncSession = Depends(db)):
    gs = (await session.execute(select(Goal).where(Goal.active.is_(active)).order_by(Goal.created_at.desc()))).scalars().all()
    if mine:
        from app.modules.identity.models import TeamMember
        my_teams = {str(t) for t in (await session.execute(select(TeamMember.team_id).where(TeamMember.user_id == user.id))).scalars().all()}
        gs = [g for g in gs if g.scope == "all" or (g.scope == "user" and g.scope_id == user.id) or (g.scope == "team" and str(g.scope_id) in my_teams)]
    return [await goals_mod.progress(session, g) for g in gs]


@router.post("/goals", status_code=201)
async def add_goal(body: GoalIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    _check_goal(body)
    g = Goal(**body.model_dump(), created_by=user.id)
    session.add(g)
    await session.commit()
    return await goals_mod.progress(session, g)


@router.put("/goals/{gid}")
async def put_goal(gid: uuid.UUID, body: GoalIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    g = await session.get(Goal, gid)
    if g is None:
        raise nf()
    _check_goal(body)
    for k, v in body.model_dump().items():
        setattr(g, k, v)
    g.alerted_period = None
    await session.commit()
    return await goals_mod.progress(session, g)


@router.delete("/goals/{gid}", status_code=204)
async def del_goal(gid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    g = await session.get(Goal, gid)
    if g is None:
        raise nf()
    await session.delete(g)
    await session.commit()


# ---------------------------------------------------------------- maintenance

@router.post("/refresh")
async def refresh(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    out = await facts.rebuild_all(session)
    out["rfm"] = await rfm.run(session)
    await session.commit()
    return out
