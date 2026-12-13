"""Part 12 load test. Fills a database with production-size data (~10k people, 20k deals of which 2,000 open in one pipeline,
100k activities, 3.7k products), then times the screens that SPEC 13.1 sets targets for.

Usage (never against production; use a scratch database):
  createdb crm_load && DATABASE_URL=postgresql+asyncpg://.../crm_load alembic upgrade head
  DATABASE_URL=... JWT_SECRET=... python scripts/loadtest.py            # generate + measure
  DATABASE_URL=... JWT_SECRET=... python scripts/loadtest.py --measure  # measure only
"""
import asyncio
import random
import statistics
import sys
import time
from datetime import date, datetime, time as dtime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, insert, select

from app.bootstrap import bootstrap
from app.core.base import utcnow
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.db import sessionmaker
from app.main import app
from app.modules.activities.models import Activity, ActivityType
from app.modules.billing.models import Product
from app.modules.identity.models import User
from app.modules.people.models import ContactPhone, Person
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem, Stage
from app.shared.search import build_search_text, normalize_phone

N_PEOPLE, N_DEALS, N_OPEN, N_ACT, N_PROD = 10_000, 20_000, 2_000, 100_000, 3_700
FIRST = ["علی", "محمد", "سارا", "مریم", "رضا", "زهرا", "حسین", "فاطمه", "امیر", "نرگس", "مهدی", "الهام"]
LAST = ["احمدی", "رضایی", "کریمی", "محمدی", "حسینی", "نوری", "اکبری", "صادقی", "جعفری", "موسوی", "کاظمی", "یوسفی"]
GOODS = ["قاب خاتم", "ساعت مینا", "آینه نقره‌کوب", "پک هدیه", "سینی مسی", "گلدان فیروزه", "شمعدان", "جعبه خاتم"]
TARGETS = {"board_2000_open_deals": 1.5, "global_search": 0.3, "item_page": 1.0}


async def chunked(session, model, rows, size=2000):
    for i in range(0, len(rows), size):
        await session.execute(insert(model), rows[i:i + size])


async def generate():
    random.seed(7)
    await bootstrap()
    set_actor(Actor(type="system", name="loadtest"))
    async with sessionmaker()() as s:
        owner = (await s.execute(select(User).limit(1))).scalar_one()
        if (await s.execute(select(func.count()).select_from(Person))).scalar_one() > 5000:
            print("data already present"); return
        pl = await pv.save_pipeline(s, kind="deal", name="فروش", stages_in=[pv.StageIn(name=n) for n in ("جدید", "پیگیری", "پیشنهاد", "مذاکره", "پرداخت")])
        stages = (await s.execute(select(Stage).where(Stage.pipeline_id == pl.id).order_by(Stage.order))).scalars().all()
        people, phones = [], []
        for i in range(N_PEOPLE):
            f, l = random.choice(FIRST), random.choice(LAST)
            mob = f"0912{random.randint(0, 9999999):07d}"
            pid = __import__("uuid").uuid4()
            people.append(dict(id=pid, auto_code=100000 + i, first_name=f, last_name=l, display_name=f"{f} {l}", owner_id=owner.id, search_name=f"{f} {l}",
                               search_text=build_search_text(f, l, mob)))
            phones.append(dict(owner_type="person", owner_id=pid, kind="mobile", number_raw=mob, number_norm=normalize_phone(mob), is_primary=True))
        await chunked(s, Person, people); await chunked(s, ContactPhone, phones)
        ids = [p["id"] for p in people]
        now = utcnow()
        deals = []
        for i in range(N_DEALS):
            op = i < N_OPEN
            st = random.choice(stages) if op else stages[-1]
            status = "open" if op else random.choice(["won", "won", "lost"])
            deals.append(dict(kind="deal", number=200000 + i, title=f"{random.choice(GOODS)} — سفارش {i}", pipeline_id=pl.id, stage_id=st.id, status=status, owner_id=owner.id,
                              person_id=random.choice(ids), amount=random.randint(1, 500) * 100_000, stage_entered_at=now - timedelta(hours=random.randint(0, 3000)),
                              won_at=now - timedelta(days=random.randint(0, 400)) if status == "won" else None, created_by=owner.id,
                              search_text=build_search_text(f"سفارش {i}")) if False else
                         dict(kind="deal", number=200000 + i, title=f"{random.choice(GOODS)} — سفارش {i}", pipeline_id=pl.id, stage_id=st.id, status=status, owner_id=owner.id,
                              person_id=random.choice(ids), amount=random.randint(1, 500) * 100_000, stage_entered_at=now - timedelta(hours=random.randint(0, 3000)),
                              won_at=now - timedelta(days=random.randint(0, 400)) if status == "won" else None, created_by=owner.id))
        await chunked(s, PipelineItem, deals)
        item_ids = [r for r in (await s.execute(select(PipelineItem.id))).scalars()]
        at = (await s.execute(select(ActivityType).limit(1))).scalar_one()
        acts = []
        today = date.today()
        for i in range(N_ACT):
            d = today + timedelta(days=random.randint(-300, 30))
            done = d < today and random.random() < 0.9
            acts.append(dict(type_id=at.id, title=f"پیگیری {i}", due_date=d, due_at=datetime.combine(d, dtime(10, 0), timezone.utc), owner_id=owner.id, done=done,
                             done_at=now - timedelta(days=(today - d).days) if done else None, person_id=random.choice(ids), item_id=random.choice(item_ids)))
        await chunked(s, Activity, acts)
        await chunked(s, Product, [dict(code=f"P{i:05d}", title=f"{random.choice(GOODS)} مدل {i}", price=random.randint(1, 900) * 100_000) for i in range(N_PROD)])
        await s.commit()
    from app.modules.analytics.facts import rebuild_all
    async with sessionmaker()() as s:
        t = time.perf_counter(); await rebuild_all(s); await s.commit()
        print(f"analytics facts rebuilt in {time.perf_counter() - t:.1f}s (the nightly job does this)")
    print(f"generated: {N_PEOPLE} people, {N_DEALS} deals ({N_OPEN} open), {N_ACT} activities, {N_PROD} products")


async def measure():
    out = {}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t", timeout=60) as c:
        import os
        r = await c.post("/api/v1/auth/login", json={"email": os.environ.get("SEED_OWNER_EMAIL", "owner@farazhonar.com"), "password": os.environ.get("SEED_OWNER_PASSWORD", "ChangeMe!2026")})
        h = {"Authorization": "Bearer " + r.json()["access_token"]}
        pls = (await c.get("/api/v1/pipelines?kind=deal", headers=h)).json()["items"]
        pid = next(p["id"] for p in pls if p["name"] == "فروش")
        async with sessionmaker()() as s:
            one = (await s.execute(select(PipelineItem.id).where(PipelineItem.status == "open").limit(1))).scalar_one()
        cases = {
            "board_2000_open_deals": ("POST", "/api/v1/items/board", {"kind": "deal", "pipeline_id": pid}),
            "global_search": ("GET", "/api/v1/search?q=" + "علی احمدی", None),
            "global_search_phone": ("GET", "/api/v1/search?q=09121", None),
            "item_page": ("GET", f"/api/v1/items/{one}", None),
            "people_list": ("POST", "/api/v1/people/query", {"page": 1, "page_size": 50}),
            "my_day": ("GET", "/api/v1/my-day", None),
            "analytics_dashboard": ("GET", "/api/v1/analytics/dashboard?period=this_year", None),
            "report_incoming_year": ("GET", "/api/v1/analytics/reports/incoming", None),
            "report_funnel": ("GET", "/api/v1/analytics/reports/funnel", None),
            "report_sales_by_users": ("GET", "/api/v1/analytics/reports/sales?axis=users", None),
        }
        for name, spec in cases.items():
            if spec is None:
                continue
            m, path, body = spec
            ts = []
            for _ in range(7):
                t = time.perf_counter()
                resp = await (c.post(path, json=body, headers=h) if m == "POST" else c.get(path, headers=h))
                ts.append(time.perf_counter() - t)
                assert resp.status_code == 200, (name, resp.status_code, resp.text[:200])
            out[name] = (statistics.median(ts), max(ts))
    print(f"{'screen':28s} {'median s':>9s} {'worst s':>9s} {'target':>8s}")
    bad = 0
    for k, (med, worst) in out.items():
        tgt = TARGETS.get(k) or TARGETS.get(k.replace("_phone", ""))
        flag = "" if tgt is None else ("OK" if med <= tgt else "SLOW"); bad += flag == "SLOW"
        print(f"{k:28s} {med:9.3f} {worst:9.3f} {str(tgt or '-'):>8s} {flag}")
    return bad


if __name__ == "__main__":
    async def main():
        if "--measure" not in sys.argv:
            await generate()
        sys.exit(1 if await measure() else 0)
    asyncio.run(main())
