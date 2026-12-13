"""SPEC 11.3 dashboard (نشانگر): one call returns every widget for the chosen period / pipeline / user."""
from collections import defaultdict

from sqlalchemy import func, select

from app.core.base import utcnow
from app.modules.analytics import goals as goals_mod
from app.modules.analytics import metrics as M
from app.modules.analytics.metrics import Ctx
from app.modules.analytics.models import FactActivity, FactClub, FactDeal, Goal
from app.modules.analytics.reports import names

WIDGETS = [
    ("incoming", "معاملات ورودی", "incoming", "تعداد و مبلغ معاملاتی که در بازه ساخته شده‌اند و چند تا از آن‌ها تا امروز موفق شده‌اند."),
    ("incoming_by_owner", "ورودی به تفکیک مسئول", "incoming", "توزیع معاملات ورودی بین مسئول‌ها."),
    ("incoming_by_stage", "ورودی به تفکیک مرحله‌ی فعلی", "by_stage", "مرحله‌ی فعلی معاملاتی که در بازه ساخته شده‌اند."),
    ("activities_by_type", "فعالیت‌های انجام‌شده", "activities", "تعداد فعالیت‌های انجام‌شده در بازه به تفکیک نوع."),
    ("active_users", "فعال‌ترین کاربران", "activities", "کاربران با بیشترین فعالیت انجام‌شده."),
    ("won", "فروش موفق", "sales", "معاملاتی که در بازه موفق شده‌اند (بر اساس تاریخ موفقیت)."),
    ("best_sellers", "بهترین فروشنده‌ها", "sales", "فروشنده‌ها بر اساس معاملات موفق بازه."),
    ("conversion", "نرخ و سرعت تبدیل", "conversion", "نرخ: سهم معاملات ساخته‌شده در بازه که تا امروز موفق شده‌اند. سرعت: میانه و میانگین روز از ساخت تا موفقیت."),
    ("best_sources", "بهترین شیوه‌های آشنایی", "sales_sources", "سهم و نرخ تبدیل هر شیوه‌ی آشنایی."),
    ("lost", "معاملات ناموفق", "lost", "معاملاتی که در بازه ناموفق شده‌اند."),
    ("loss_reasons", "دلایل اصلی شکست", "sales_loss", "پرتکرارترین دلایل شکست."),
    ("unhappy", "مشتریان ناراضی از کارکنان", "incoming", "تعداد پاسخ‌های نظرسنجی با امتیاز ۲ یا کمتر به همکار، به تفکیک همکار."),
    ("health", "وضعیت سلامت معاملات باز", "by_stage", "تعداد معاملات باز به تفکیک رنگ سلامت."),
    ("overdue", "فعالیت‌های عقب‌افتاده", "activities", "فعالیت‌های انجام‌نشده‌ی گذشته به تفکیک کاربر."),
    ("club", "شاخص‌های باشگاه", "club", "امتیاز صادرشده، مصرف‌شده و منقضی و اعضای جدید در بازه."),
    ("channels", "درآمد خالص کانال‌ها", "channels", "فروش هر کانال پس از کسر کمیسیون."),
    ("goals", "پیشرفت اهداف", "goals", "درصد تحقق هدف‌های فعال و خط پیمایش مورد انتظار."),
]


from app.modules.surveys.service import unhappy_by_staff  # noqa: E402


async def build(session, f: M.Filters, user=None) -> dict:
    ctx, nm = Ctx(user), await names(session)
    created, won, lost = await M.deals_created(session, f, user), await M.deals_won(session, f, user), await M.deals_lost(session, f, user)
    inc = await M.incoming(session, f, user)
    by_owner: dict = defaultdict(lambda: [0, 0])
    for r in created:
        by_owner[r.owner_id][0] += 1
        by_owner[r.owner_id][1] += ctx.amt(r)
    by_stage: dict = defaultdict(int)
    for r in created:
        by_stage[nm["stage"].get(r.stage_id, "؟")] += 1
    acts = await M.activity_done(session, f, user)
    by_type: dict = defaultdict(int)
    by_user: dict = defaultdict(int)
    for c in acts["cells"]:
        by_type[nm["type"].get(c["type_id"], "؟")] += c["done"]
        by_user[nm["user"].get(c["user_id"], "؟")] += c["done"]
    sellers: dict = defaultdict(lambda: [0, 0])
    for r in won:
        sellers[nm["user"].get(r.owner_id, "بدون مسئول")][0] += 1
        sellers[nm["user"].get(r.owner_id, "بدون مسئول")][1] += ctx.amt(r)
    srcs = await M.source_performance(session, f, user)
    tot_won = sum(s["won"] for s in srcs) or 1
    health: dict = defaultdict(int)
    for r in (await session.execute(select(FactDeal).where(FactDeal.status == "open", *M.deal_conditions(f, user)))).scalars():
        health[r.health or "unknown"] += 1
    now = utcnow()
    od = (await session.execute(select(FactActivity.owner_id, func.count()).where(FactActivity.done.is_(False), FactActivity.due_at < now).group_by(FactActivity.owner_id))).all()
    lo, hi = f.range_utc
    club = (await session.execute(select(func.coalesce(func.sum(FactClub.points_issued), 0), func.coalesce(func.sum(FactClub.points_redeemed), 0),
                                         func.coalesce(func.sum(FactClub.points_expired), 0), func.coalesce(func.sum(FactClub.new_members), 0)).where(FactClub.day >= f.start, FactClub.day <= f.end))).one()
    goals = [await goals_mod.progress(session, g) for g in (await session.execute(select(Goal).where(Goal.active.is_(True)))).scalars().all()]
    speed = await M.conversion_speed(session, f, user)
    conv = await M.conversion_rate(session, f, user)
    top = lambda d, n=5: sorted(d.items(), key=lambda kv: -(kv[1][0] if isinstance(kv[1], list) else kv[1]))[:n]
    return {
        "amount_hidden": ctx.hidden,
        "incoming": inc,
        "incoming_by_owner": [{"user": nm["user"].get(k, "بدون مسئول"), "count": v[0], "amount": v[1]} for k, v in top(by_owner, 20)],
        "incoming_by_stage": [{"stage": k, "count": v} for k, v in sorted(by_stage.items(), key=lambda kv: -kv[1])],
        "activities_by_type": [{"type": k, "done": v} for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])],
        "active_users": [{"user": k, "done": v} for k, v in top(by_user)],
        "won": M.total(won, ctx),
        "best_sellers": [{"user": k, "count": v[0], "amount": v[1]} for k, v in top(sellers)],
        "conversion": {**conv, "speed_median": speed["median"], "speed_mean": speed["mean"]},
        "best_sources": [{"source": s["source"], "share": s["won"] / tot_won, "conversion": s["conversion"], "won": s["won"]} for s in srcs[:5]],
        "lost": M.total(lost, ctx),
        "loss_reasons": [{"reason": r["reason"], "count": r["count"]} for r in (await M.loss_reasons(session, f, user))[:5]],
        "unhappy": {"available": True, "items": await unhappy_by_staff(session, f.start, f.end)},
        "health": dict(health),
        "overdue": [{"user": nm["user"].get(u, "؟"), "count": n} for u, n in sorted(od, key=lambda x: -x[1])],
        "club": {"issued": int(club[0]), "redeemed": int(club[1]), "expired": int(club[2]), "new_members": int(club[3])},
        "channels": [{"channel": c["channel"], "net": c["net"], "orders": c["orders"]} for c in await M.channel_net_revenue(session, f, user)],
        "goals": goals,
    }
