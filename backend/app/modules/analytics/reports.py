"""SPEC 11.4 reports: every report reads facts through metrics.py, returns chart series + a table, and remembers which records sit in each
cell so the drill-down list is exactly what the bar counted."""
import io
from collections import defaultdict

from openpyxl import Workbook
from sqlalchemy import select

from app.modules.analytics import metrics as M
from app.modules.analytics import rfm
from app.modules.analytics.metrics import Ctx, Filters, bucket_key, buckets
from app.modules.analytics.models import FactCase, FactClub, FactDeal

AXES = ("time", "users", "product", "product_time")
STATUS_FA = {"won": "موفق", "open": "باز", "lost": "ناموفق"}


async def names(session) -> dict:
    from app.modules.activities.models import ActivityType
    from app.modules.billing.models import ProductGroup
    from app.modules.identity.models import Team, User
    from app.modules.pipelines.models import Pipeline, Source, Stage
    out = {}
    for key, Mdl, attr in (("user", User, "name"), ("group", ProductGroup, "name"), ("pipeline", Pipeline, "name"), ("source", Source, "name"), ("stage", Stage, "name"),
                           ("type", ActivityType, "name"), ("team", Team, "name")):
        out[key] = {r.id: getattr(r, attr, None) or getattr(r, "full_name", None) or str(r.id)[:8] for r in (await session.execute(select(Mdl))).scalars()}
    return out


def _val(r, unit, ctx, field_="amount"):
    return ctx.amt(r, field_) if unit == "amount" else 1


def _result(report, title, f, ctx, labels, series, table_cols, table_rows, cells, totals=None, chart="bar", keys=None):
    return {"keys": [str(k) for k in (keys or [])], "report": report, "title": title, "unit": f.unit, "chart": chart, "labels": labels, "series": series,
            "table": {"columns": table_cols, "rows": table_rows}, "totals": totals or {}, "amount_hidden": ctx.hidden, "_cells": cells}


async def _deal_family(session, f, user, axis, gran, report, title, rows, date_attr, series_of, series_labels):
    """Time / users / product / product×time axes over a set of deal facts, split into series."""
    ctx, nm = Ctx(user), await names(session)
    cells: dict = defaultdict(list)
    keys: dict = {}
    for r in rows:
        sk = series_of(r)
        if axis == "time":
            bks = [bucket_key(getattr(r, date_attr), gran)]
        elif axis == "users":
            bks = [str(r.owner_id)]
            keys[str(r.owner_id)] = nm["user"].get(r.owner_id, "بدون مسئول")
        elif axis == "product":
            bks = [str(g) for g in (r.product_group_ids or [None])]
            for g in (r.product_group_ids or [None]):
                keys[str(g)] = nm["group"].get(g, "بدون گروه محصول")
        else:                                                                            # product_time: bucket = time, series = product group
            bks = [bucket_key(getattr(r, date_attr), gran)]
        if axis == "product_time":
            for g in (r.product_group_ids or [None]):
                sk2 = str(g)
                keys[sk2] = nm["group"].get(g, "بدون گروه محصول")
                cells[f"{bks[0]}|{sk2}"].append(r)
        else:
            for b in bks:
                cells[f"{b}|{sk}"].append(r)
    if axis in ("time", "product_time"):
        bl = buckets(f.start, f.end, gran)
        labels_keys = [k for k, _ in bl]
        labels = [l for _, l in bl]
    else:
        labels_keys = sorted({c.split("|")[0] for c in cells}, key=lambda k: -sum(_val(x, "count", ctx) for s in series_labels for x in cells.get(f"{k}|{s}", [])))
        labels = [keys.get(k, k) for k in labels_keys]
    skeys = list(series_labels) if axis != "product_time" else sorted({c.split("|")[1] for c in cells}, key=lambda k: keys.get(k, k))
    slabel = {k: (series_labels.get(k, keys.get(k, k)) if isinstance(series_labels, dict) else keys.get(k, k)) for k in skeys}
    series = [{"key": s, "label": slabel[s], "values": [sum(_val(x, f.unit, ctx) for x in cells.get(f"{b}|{s}", [])) for b in labels_keys]} for s in skeys]
    table_rows = [[labels[i]] + [s["values"][i] for s in series] + [sum(s["values"][i] for s in series)] for i in range(len(labels_keys))]
    cols = ["دسته"] + [s["label"] for s in series] + ["جمع"]
    drill = {f"{b}|{s}": [x.item_id for x in v] for k, v in cells.items() for b, s in [k.split("|")]}
    unique = {x.item_id: x for v in cells.values() for x in v}.values()
    totals = {"count": len(unique), "amount": sum(ctx.amt(x) for x in unique)}
    return _result(report, title, f, ctx, labels, series, cols, table_rows, drill, totals, "stack" if len(series) > 1 else "bar", keys=labels_keys), labels_keys


async def incoming_report(session, f, user, axis="time", report="incoming"):
    rows = await M.deals_created(session, f, user)
    r, _ = await _deal_family(session, f, user, axis, f.granularity, report, "معاملات ورودی", rows, "created_at", lambda x: x.status, {"won": "موفق", "open": "باز", "lost": "ناموفق"})
    return r


async def sales_report(session, f, user, axis="time", report="sales"):
    rows = await M.deals_won(session, f, user)
    r, _ = await _deal_family(session, f, user, axis, f.granularity, report, "گزارش کلی فروش", rows, "won_at", lambda x: "won", {"won": "موفق"})
    return r


async def lost_report(session, f, user, axis="time", report="lost"):
    rows = await M.deals_lost(session, f, user)
    r, _ = await _deal_family(session, f, user, axis, f.granularity, report, "معاملات ناموفق", rows, "lost_at", lambda x: "lost", {"lost": "ناموفق"})
    return r


async def stages_report(session, f, user, axis="time", report="by_stage"):
    """Open deals by their current stage (the pipeline funnel snapshot)."""
    ctx, nm = Ctx(user), await names(session)
    rows = (await session.execute(select(FactDeal).where(FactDeal.status == "open", *M.deal_conditions(f, user)))).scalars().all()
    from app.modules.pipelines.models import Stage
    order = {s.id: (s.pipeline_id, s.order) for s in (await session.execute(select(Stage))).scalars()}
    g: dict = defaultdict(list)
    for r in rows:
        g[r.stage_id].append(r)
    ks = sorted(g, key=lambda k: order.get(k, (None, 0)))
    labels = [f"{nm['pipeline'].get(order.get(k, (None,))[0], '')} / {nm['stage'].get(k, '؟')}" for k in ks]
    vals = [sum(_val(x, f.unit, ctx) for x in g[k]) for k in ks]
    cells = {f"{k}|open": [x.item_id for x in g[k]] for k in ks}
    return _result(report, "معاملات در مراحل کاریز", f, ctx, labels, [{"key": "open", "label": "باز", "values": vals}], ["مرحله", "مقدار"],
                   [[labels[i], vals[i]] for i in range(len(ks))], cells, {"count": len(rows), "amount": sum(ctx.amt(x) for x in rows)}, keys=ks)


async def conversion_report(session, f, user, axis="time", report="conversion"):
    ctx = Ctx(user)
    rows = await M.deals_created(session, f, user)
    bl = buckets(f.start, f.end, f.granularity)
    by: dict = defaultdict(list)
    for r in rows:
        by[bucket_key(r.created_at, f.granularity)].append(r)
    labels = [l for _, l in bl]
    created = [len(by.get(k, [])) for k, _ in bl]
    won = [sum(1 for x in by.get(k, []) if x.status == "won") for k, _ in bl]
    rate = [round(w / c * 100, 2) if c else 0 for w, c in zip(won, created)]
    cells = {f"{k}|{s}": [x.item_id for x in by.get(k, []) if s == "created" or x.status == "won"] for k, _ in bl for s in ("created", "won")}
    tot = await M.conversion_rate(session, f, user)
    return _result(report, "نرخ تبدیل", f, ctx, labels, [{"key": "created", "label": "ایجادشده", "values": created}, {"key": "won", "label": "موفق", "values": won}],
                   ["دوره", "ایجادشده", "موفق", "نرخ تبدیل ٪"], [[labels[i], created[i], won[i], rate[i]] for i in range(len(labels))], cells, {**tot, "rate_percent": round(tot["rate"] * 100, 2)}, "bar", keys=[k for k, _ in bl])


async def speed_report(session, f, user, axis="time", report="speed"):
    ctx = Ctx(user)
    rows = await M.deals_won(session, f, user)
    bl = buckets(f.start, f.end, f.granularity)
    by: dict = defaultdict(list)
    for r in rows:
        by[bucket_key(r.won_at, f.granularity)].append(r)
    labels, med, avg = [l for _, l in bl], [], []
    for k, _ in bl:
        s = M.speed_stats([x.cycle_days for x in by.get(k, []) if x.cycle_days is not None])
        med.append(round(s["median"], 2) if s["median"] is not None else 0)
        avg.append(round(s["mean"], 2) if s["mean"] is not None else 0)
    cells = {f"{k}|{s}": [x.item_id for x in by.get(k, [])] for k, _ in bl for s in ("median", "mean")}
    tot = M.speed_stats([x.cycle_days for x in rows if x.cycle_days is not None])
    return _result(report, "سرعت تبدیل (روز)", f, ctx, labels, [{"key": "median", "label": "میانه", "values": med}, {"key": "mean", "label": "میانگین", "values": avg}],
                   ["دوره", "میانه", "میانگین"], [[labels[i], med[i], avg[i]] for i in range(len(labels))], cells, tot, "line", keys=[k for k, _ in bl])


async def loss_reasons_report(session, f, user, axis="time", report="loss_reasons", incoming_only=False):
    ctx = Ctx(user)
    if incoming_only:                                    # reasons of deals created in the period that were lost
        rows = [r for r in await M.deals_created(session, f, user) if r.status == "lost"]
        from app.modules.pipelines.models import LostReason
        nm = {x.id: x.name for x in (await session.execute(select(LostReason))).scalars()}
        g: dict = defaultdict(list)
        for r in rows:
            g[r.lost_reason_id].append(r)
        data = sorted([{"reason_id": k, "reason": nm.get(k, "بدون دلیل"), "count": len(v), "amount": sum(ctx.amt(x) for x in v), "items": [x.item_id for x in v]} for k, v in g.items()], key=lambda x: -x["count"])
    else:
        data = await M.loss_reasons(session, f, user)
        ctx.hidden = any(Ctx(user).amt(r) == 0 and r.amount for r in await M.deals_lost(session, f, user)) if user else False
    labels = [d["reason"] for d in data]
    vals = [d["amount"] if f.unit == "amount" else d["count"] for d in data]
    cells = {f"{d['reason_id']}|lost": d["items"] for d in data}
    return _result(report, "دلایل شکست", f, ctx, labels, [{"key": "lost", "label": "ناموفق", "values": vals}], ["دلیل", "تعداد", "مبلغ"], [[d["reason"], d["count"], d["amount"]] for d in data], cells,
                   {"count": sum(d["count"] for d in data)}, keys=[d["reason_id"] for d in data])


async def source_report(session, f, user, axis="time", report="sources"):
    ctx = Ctx(user)
    data = await M.source_performance(session, f, user)
    labels = [d["source"] for d in data]
    cols = ["شیوه آشنایی", "ورودی", "موفق", "نرخ تبدیل ٪", "درآمد خالص", "هزینه", "ROI"]
    rows = [[d["source"], d["incoming"], d["won"], round(d["conversion"] * 100, 2), d["revenue"], d["cost"], None if d["roi"] is None else round(d["roi"], 4)] for d in data]
    vals = [d["revenue"] if f.unit == "amount" else d["won"] for d in data]
    cells = {f"{d['source_id']}|won": d["items"] for d in data}
    return _result(report, "شیوه آشنایی", f, ctx, labels, [{"key": "won", "label": "موفق", "values": vals}], cols, rows, cells, keys=[d["source_id"] for d in data])


async def channel_report(session, f, user, axis="time", report="channels"):
    ctx = Ctx(user)
    from app.modules.club.models import CHANNELS
    data = await M.channel_net_revenue(session, f, user)
    labels = [CHANNELS.get(d["channel"], d["channel"]) for d in data]
    cells = {f"{d['channel']}|{k}": d["items"] for d in data for k in ("profit", "net", "gross")}
    series = [{"key": "gross", "label": "ناخالص", "values": [d["gross"] for d in data]},
              {"key": "net", "label": "خالص", "values": [d["net"] for d in data]},
              {"key": "profit", "label": "سود", "values": [d["profit"] for d in data]}]
    rows = [[CHANNELS.get(d["channel"], d["channel"]), d["orders"], d["gross"], d["gross"] - d["net"], d["net"], d["cogs"], d["profit"],
             round(100 * d["profit"] / d["gross"], 1) if d["gross"] else None] for d in data]
    totals = {k: sum(d[k] for d in data) for k in ("orders", "gross", "net", "cogs", "profit")}
    out = _result(report, "سود هر کانال", f, ctx, labels, series,
                  ["کانال", "سفارش", "ناخالص", "کمیسیون", "خالص", "بهای کالا", "سود", "حاشیه سود"], rows, cells,
                  totals=totals, keys=[d["channel"] for d in data])
    out["table"].update(count_cols=[1], pct_cols=[7])
    out["additive"] = False
    return out


async def funnel_report(session, f, user, axis="time", report="funnel"):
    ctx = Ctx(user)
    st = await M.stage_stats(session, f, user)
    nm = await names(session)
    data = sorted(st.values(), key=lambda x: (str(x["pipeline_id"]), x["order"]))
    labels = [f"{nm['pipeline'].get(d['pipeline_id'], '')} / {d['stage']}" if len(f.pipeline_ids) != 1 else d["stage"] for d in data]
    cells = {f"{d['stage_id']}|entered": d["entered_items"] for d in data} | {f"{d['stage_id']}|left": d["left_items"] for d in data}
    rows = [[labels[i], d["entered"], d["left_forward"], None if d["conversion"] is None else round(d["conversion"] * 100, 2),
             None if d["conversion"] is None else round((1 - d["conversion"]) * 100, 2), d["avg_days"]] for i, d in enumerate(data)]
    return _result(report, "قیف و راکد ماندن", f, ctx, labels, [{"key": "entered", "label": "وارد شده", "values": [d["entered"] for d in data]}, {"key": "left", "label": "رفته به مرحله‌ی بعد", "values": [d["left_forward"] for d in data]}],
                   ["مرحله", "وارد شده", "رفته جلو", "تبدیل ٪", "ریزش ٪", "میانگین روز"], rows, cells, chart="funnel", keys=[d["stage_id"] for d in data])


async def _activity_rows(session, f, user):
    from app.core.visibility import can, visibility_clause
    from app.modules.analytics.models import FactActivity
    lo, hi = f.range_utc
    conds = [FactActivity.done.is_(True), FactActivity.done_at >= lo, FactActivity.done_at < hi]
    if f.user_ids:
        conds.append(FactActivity.owner_id.in_(f.user_ids))
    if user is not None and not can(user, "visibility.see_all"):
        vc = visibility_clause(user, "activity", FactActivity)
        if vc is not None:
            conds.append(vc)
    return (await session.execute(select(FactActivity).where(*conds))).scalars().all()


async def activities_time_report(session, f, user, report="activities"):
    """Done activities per period, one series per activity type (Didar: تحلیل فعالیت‌ها بر محور زمان)."""
    ctx, nm = Ctx(user), await names(session)
    rows = await _activity_rows(session, f, user)
    bl = buckets(f.start, f.end, f.granularity)
    types = sorted({r.type_id for r in rows}, key=lambda t: nm["type"].get(t, ""))
    cells: dict = defaultdict(list)
    for r in rows:
        cells[f"{bucket_key(r.done_at, f.granularity)}|{r.type_id}"].append(r.activity_id)
    labels = [l for _, l in bl]
    series = [{"key": str(t), "label": nm["type"].get(t, "؟"), "values": [len(cells.get(f"{k}|{t}", [])) for k, _ in bl]} for t in types]
    rows_t = [[labels[i]] + [s["values"][i] for s in series] + [sum(s["values"][i] for s in series)] for i in range(len(labels))]
    on_time = sum(1 for r in rows if r.on_time)
    return _result(report, "فعالیت‌های انجام شده", f, ctx, labels, series, ["دوره"] + [s["label"] for s in series] + ["جمع"], rows_t,
                   {k: v for k, v in cells.items()}, {"done": len(rows), "on_time_rate": (on_time / len(rows)) if rows else None},
                   "stack" if len(series) > 1 else "bar", keys=[k for k, _ in bl])


async def activities_report(session, f, user, axis="users", report="activities"):
    if axis == "time":
        return await activities_time_report(session, f, user, report)
    ctx = Ctx(user)
    nm = await names(session)
    data = await M.activity_done(session, f, user)
    by_user: dict = defaultdict(lambda: defaultdict(int))
    for c in data["cells"]:
        by_user[c["user_id"]][c["type_id"]] += c["done"]
    types = sorted({c["type_id"] for c in data["cells"]}, key=str)
    users = sorted(by_user, key=lambda u: -sum(by_user[u].values()))
    labels = [nm["user"].get(u, "؟") for u in users]
    series = [{"key": str(t), "label": nm["type"].get(t, "؟"), "values": [by_user[u].get(t, 0) for u in users]} for t in types]
    cells = {}
    for c in data["cells"]:
        cells.setdefault(f"{c['user_id']}|{c['type_id']}", []).extend(c["items"])
    rows = [[nm["user"].get(c["user_id"], "؟"), nm["type"].get(c["type_id"], "؟"), c["done"], round(c["on_time_rate"] * 100, 2)] for c in data["cells"]]
    return _result(report, "فعالیت‌های انجام شده", f, ctx, labels, series, ["کاربر", "نوع", "انجام‌شده", "به‌موقع ٪"], rows, cells,
                   {"done": data["done"], "on_time_rate": data["on_time_rate"]}, "stack", keys=users)


async def on_time_report(session, f, user, axis="time", report="on_time"):
    r = await activities_report(session, f, user, axis, report)
    nm = await names(session)
    data = await M.activity_done(session, f, user)
    byu: dict = defaultdict(lambda: [0, 0])
    for c in data["cells"]:
        byu[c["user_id"]][0] += c["done"]
        byu[c["user_id"]][1] += c["on_time"]
    us = sorted(byu, key=lambda u: -byu[u][1] / byu[u][0])
    r.update({"title": "انجام به‌موقع فعالیت‌ها", "labels": [nm["user"].get(u, "؟") for u in us], "series": [{"key": "rate", "label": "به‌موقع ٪", "values": [round(byu[u][1] / byu[u][0] * 100, 2) for u in us]}],
              "chart": "bar"})
    return r


async def cases_report(session, f, user, axis="time", report="cases", closed_only=False):
    import datetime as dt
    ctx = Ctx(user)
    lo, hi = f.range_utc
    rows = (await session.execute(select(FactCase).where(FactCase.created_at >= lo, FactCase.created_at < hi, *M.deal_conditions(f, user, FactCase)))).scalars().all()
    bl = buckets(f.start, f.end, f.granularity)
    by: dict = defaultdict(list)
    for r in rows:
        by[bucket_key(r.created_at, f.granularity)].append(r)
    labels = [l for _, l in bl]
    opened = [sum(1 for x in by.get(k, []) if x.status == "open") for k, _ in bl]
    closed = [sum(1 for x in by.get(k, []) if x.status != "open") for k, _ in bl]
    cells = {f"{k}|open": [x.item_id for x in by.get(k, []) if x.status == "open"] for k, _ in bl} | {f"{k}|closed": [x.item_id for x in by.get(k, []) if x.status != "open"] for k, _ in bl}
    return _result(report, "کارت‌های ورودی", f, ctx, labels, [{"key": "open", "label": "باز", "values": opened}, {"key": "closed", "label": "بسته‌شده", "values": closed}],
                   ["دوره", "باز", "بسته‌شده"], [[labels[i], opened[i], closed[i]] for i in range(len(labels))], cells, {"count": len(rows)}, "stack", keys=[k for k, _ in bl])


async def cases_overview_report(session, f, user, axis="time", report="cases_overview"):
    """Didar «گزارش کلی کارت‌ها»: every case pipeline / stage with open cases now and cases closed in the period."""
    ctx, nm = Ctx(user), await names(session)
    lo, hi = f.range_utc
    rows = (await session.execute(select(FactCase).where(*M.deal_conditions(f, user, FactCase)))).scalars().all()
    from app.modules.pipelines.models import Stage
    order = {s.id: (s.pipeline_id, s.order) for s in (await session.execute(select(Stage))).scalars()}
    g: dict = defaultdict(lambda: {"open": [], "closed": []})
    for r in rows:
        if r.status == "open":
            g[r.stage_id]["open"].append(r)
        elif r.closed_at is not None and lo <= r.closed_at < hi:
            g[r.stage_id]["closed"].append(r)
    ks = sorted([k for k in g if g[k]["open"] or g[k]["closed"]], key=lambda k: (str(order.get(k, (None, 0))[0]), order.get(k, (None, 0))[1]))
    labels = [f"{nm['pipeline'].get(order.get(k, (None,))[0], '')} / {nm['stage'].get(k, '؟')}" for k in ks]
    opened = [len(g[k]["open"]) for k in ks]
    closed = [len(g[k]["closed"]) for k in ks]
    cells = {f"{k}|open": [x.item_id for x in g[k]["open"]] for k in ks} | {f"{k}|closed": [x.item_id for x in g[k]["closed"]] for k in ks}
    return _result(report, "گزارش کلی کارت‌ها", f, ctx, labels, [{"key": "open", "label": "باز", "values": opened}, {"key": "closed", "label": "بسته‌شده در بازه", "values": closed}],
                   ["کاریز / مرحله", "باز", "بسته‌شده در بازه", "جمع"], [[labels[i], opened[i], closed[i], opened[i] + closed[i]] for i in range(len(ks))], cells,
                   {"open": sum(opened), "closed": sum(closed)}, "stack", keys=ks)


async def case_speed_report(session, f, user, axis="time", report="case_speed"):
    ctx, nm = Ctx(user), await names(session)
    data = await M.case_close_speed(session, f, user)
    labels = [nm["pipeline"].get(d["pipeline_id"], "؟") for d in data]
    cells = {f"{d['pipeline_id']}|median": d["items"] for d in data}
    return _result(report, "سرعت بسته شدن کارت‌ها (روز)", f, ctx, labels, [{"key": "median", "label": "میانه", "values": [round(d["median"], 2) for d in data]}, {"key": "mean", "label": "میانگین", "values": [round(d["mean"], 2) for d in data]}],
                   ["کاریز", "تعداد", "میانه", "میانگین"], [[labels[i], d["count"], d["median"], d["mean"]] for i, d in enumerate(data)], cells, keys=[d["pipeline_id"] for d in data])


async def team_report(session, f, user, axis="time", report="team"):
    ctx, nm = Ctx(user), await names(session)
    lo, hi = f.range_utc
    rows = (await session.execute(select(FactCase).where(FactCase.created_at >= lo, FactCase.created_at < hi, *M.deal_conditions(f, user, FactCase)))).scalars().all()
    g: dict = defaultdict(list)
    for r in rows:
        for t in (r.team_ids or [None]):
            g[t].append(r)
    ks = sorted(g, key=lambda k: -len(g[k]))
    labels = [nm["team"].get(k, "بدون تیم") for k in ks]
    cells = {f"{k}|cases": [x.item_id for x in g[k]] for k in ks}
    rws = [[labels[i], len(g[k]), sum(1 for x in g[k] if x.status != "open"), M.speed_stats([x.close_days for x in g[k] if x.close_days is not None])["median"]] for i, k in enumerate(ks)]
    return _result(report, "عملکرد تیم", f, ctx, labels, [{"key": "cases", "label": "کارت‌ها", "values": [len(g[k]) for k in ks]}], ["تیم", "کارت‌ها", "بسته‌شده", "میانه‌ی روز تا بستن"], rws, cells, keys=ks)


async def club_report(session, f, user, axis="time", report="club"):
    ctx = Ctx(user)
    rows = (await session.execute(select(FactClub).where(FactClub.day >= f.start, FactClub.day <= f.end).order_by(FactClub.day))).scalars().all()
    by: dict = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        a = by[bucket_key(r.day, f.granularity)]
        a[0] += r.points_issued
        a[1] += r.points_redeemed
        a[2] += r.points_expired
        a[3] += r.new_members
    bl = buckets(f.start, f.end, f.granularity)
    labels = [l for _, l in bl]
    ser = [{"key": k, "label": l, "values": [by[b][i] if b in by else 0 for b, _ in bl]} for i, (k, l) in enumerate([("issued", "صادرشده"), ("redeemed", "مصرف‌شده"), ("expired", "منقضی"), ("new", "عضو جدید")])]
    snap = next((r.members_by_tier for r in reversed(rows) if r.members_by_tier), None)
    return _result(report, "باشگاه مشتریان", f, ctx, labels, ser, ["دوره"] + [s["label"] for s in ser], [[labels[i]] + [s["values"][i] for s in ser] for i in range(len(labels))], {}, {"members_by_tier": snap or {}})


async def rfm_report(session, f, user, axis="time", report="rfm"):
    ctx = Ctx(user)
    dist = await rfm.distribution(session)
    mv = await rfm.movement(session, f.start, f.end)
    r = _result(report, "RFM", f, ctx, [d["segment"] for d in dist], [{"key": "people", "label": "تعداد", "values": [d["count"] for d in dist]}], ["سگمنت", "تعداد"], [[d["segment"], d["count"]] for d in dist], {}, {"moves": mv["moves"]})
    return r


REPORTS = {
    # Didar order: تحلیل معاملات / تحلیل فروش / تحلیل فعالیت‌ها / گزارشات کارت‌ها, then our extra analyses
    "incoming": ("تحلیل معاملات", "معاملات ورودی", incoming_report, AXES),
    "by_stage": ("تحلیل معاملات", "معاملات در مراحل کاریز", stages_report, ()),
    "conversion": ("تحلیل معاملات", "نرخ تبدیل", conversion_report, ("time",)),
    "speed": ("تحلیل معاملات", "سرعت تبدیل", speed_report, ("time",)),
    "incoming_sources": ("تحلیل معاملات", "شیوه آشنایی معاملات ورودی", source_report, ()),
    "incoming_loss": ("تحلیل معاملات", "دلایل شکست معاملات ورودی", lambda s, f, u, a="time", report="incoming_loss": loss_reasons_report(s, f, u, a, report, True), ()),
    "sales": ("تحلیل فروش", "گزارش کلی فروش", sales_report, AXES),
    "sales_loss": ("تحلیل فروش", "دلایل شکست فروش", loss_reasons_report, ()),
    "sales_sources": ("تحلیل فروش", "شیوه آشنایی", source_report, ()),
    "lost": ("تحلیل فروش", "معاملات ناموفق", lost_report, AXES),
    "activities": ("تحلیل فعالیت‌ها", "فعالیت‌های انجام شده", activities_report, ("users", "time")),
    "on_time": ("تحلیل فعالیت‌ها", "انجام به‌موقع", on_time_report, ()),
    "cases": ("گزارشات کارت‌ها", "کارت‌های ورودی", cases_report, ("time",)),
    "cases_overview": ("گزارشات کارت‌ها", "گزارش کلی کارت‌ها", cases_overview_report, ()),
    "case_speed": ("گزارشات کارت‌ها", "سرعت بسته شدن", case_speed_report, ()),
    "team": ("گزارشات کارت‌ها", "عملکرد تیم", team_report, ()),
    "funnel": ("تحلیل‌های بیشتر", "قیف و راکد ماندن", funnel_report, ()),
    "channels": ("تحلیل‌های بیشتر", "سود هر کانال", channel_report, ()),
    "club": ("تحلیل‌های بیشتر", "باشگاه مشتریان", club_report, ()),
    "rfm": ("تحلیل‌های بیشتر", "سگمنت‌بندی RFM", rfm_report, ()),
}


async def run_report(session, name: str, f: Filters, user=None, axis: str = "time") -> dict:
    if name not in REPORTS:
        raise KeyError(name)
    fn, axes = REPORTS[name][2], REPORTS[name][3]
    if axes and axis not in axes:
        axis = axes[0]
    return await fn(session, f, user, axis) if axes else await fn(session, f, user)


def to_xlsx(result: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = result["title"][:30]
    ws.sheet_view.rightToLeft = True
    ws.append(result["table"]["columns"])
    for r in result["table"]["rows"]:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
