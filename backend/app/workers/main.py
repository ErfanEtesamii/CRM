"""arq worker: outbox dispatcher + cron jobs (SPEC 2.6).

Run: arq app.workers.main.WorkerSettings
Later modules append their cron jobs (health flags, RFM, club expiry, birthday SMS...).
"""
from datetime import timedelta
import logging

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import delete, text

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.db import sessionmaker
from app.core.events import dispatch_once
from app.core.logging import setup_logging
from app.models import load_all  # noqa: F401

log = logging.getLogger("worker")


async def dispatch_outbox(ctx):
    total = 0
    while True:
        n = await dispatch_once(sessionmaker(), redis=ctx.get("redis"))
        total += n
        if n == 0:
            break
    return total


async def ensure_audit_partitions(ctx):
    """Create next month's audit_logs partition ahead of time."""
    async with sessionmaker()() as s:
        await s.execute(text("SELECT ensure_audit_partition((now() + interval '1 month')::date)"))
        await s.execute(text("SELECT ensure_audit_partition(now()::date)"))
        await s.commit()


async def cleanup_auth(ctx):
    from app.modules.identity.models import LoginFailure, UserSession
    async with sessionmaker()() as s:
        await s.execute(delete(LoginFailure).where(LoginFailure.at < utcnow() - timedelta(days=1)))
        await s.execute(delete(UserSession).where(UserSession.expires_at < utcnow() - timedelta(days=30)))
        await s.commit()


# ---------------- Module 3 ----------------

def _tenant(tenant_id):
    import uuid
    from app.core.context import set_tenant
    if tenant_id:
        set_tenant(uuid.UUID(tenant_id))


async def import_job(ctx, job_id: str, tenant_id: str | None = None):
    import uuid
    from app.shared.io import run_import
    _tenant(tenant_id)
    return await run_import(sessionmaker(), uuid.UUID(job_id))


async def export_job(ctx, job_id: str, tenant_id: str | None = None):
    import uuid
    from app.shared.io import run_export
    _tenant(tenant_id)
    return await run_export(sessionmaker(), uuid.UUID(job_id))


async def _per_tenant(fn):
    from app.core.context import Actor, set_actor, set_tenant
    from app.modules.identity.models import Tenant
    from sqlalchemy import select
    async with sessionmaker()() as s:
        tids = (await s.execute(select(Tenant.id))).scalars().all()
    for tid in tids:
        set_tenant(tid)
        set_actor(Actor(type="system", name="سیستم"))
        async with sessionmaker()() as s:
            await fn(s)
            await s.commit()


async def nightly_people(ctx):
    """Duplicate scan (SPEC 3.3 step 2), customer-360 refresh (step 5), expired exports."""
    from app.modules.people.service import refresh_stats, scan_duplicates
    from app.shared.io import cleanup_exports

    async def run(s):
        await scan_duplicates(s, entity="person")
        await scan_duplicates(s, entity="company")
        await refresh_stats(s)
        await cleanup_exports(s)
    await _per_tenant(run)


async def nightly_health(ctx):
    """SPEC 5.6: next / overdue / stagnant / rotten flags and health score for every open
    deal and case (time passing alone changes them)."""
    from app.modules.pipelines.service import recompute_all_health

    async def run(s):
        await recompute_all_health(s)
    await _per_tenant(run)


async def send_reminders(ctx):
    """SPEC 5.3: every minute, deliver activity reminders that are due (each once)."""
    from app.modules.activities.service import send_reminders as run_reminders

    async def run(s):
        await run_reminders(s)
    await _per_tenant(run)


async def nightly_payments(ctx):
    """SPEC 6.3.7: reminder activities N days before due, overdue the day after, expired proformas."""
    from app.modules.billing.service import run_payment_automation

    async def run(s):
        await run_payment_automation(s)
    await _per_tenant(run)


async def sync_stock(ctx):
    """SPEC 6.3.5: every 15 minutes pull stock from WooCommerce when connected."""
    from app.modules.billing.service import sync_stock as run_sync

    async def run(s):
        await run_sync(s)
    await _per_tenant(run)


async def sms_tick(ctx):
    """Module 7: every few seconds each active line may send one due message (spacing is enforced per line)."""
    from app.modules.sms.service import run_all_lines

    async def run(s):
        await run_all_lines(s)
    await _per_tenant(run)


async def sms_delivery(ctx):
    """Module 7: poll the gateway for delivery status of recently sent messages."""
    from app.modules.sms.models import SmsLine
    from app.modules.sms.service import refresh_delivery
    from sqlalchemy import select as sel

    async def run(s):
        for line in (await s.execute(sel(SmsLine).where(SmsLine.active.is_(True)))).scalars().all():
            await refresh_delivery(s, line)
        await s.commit()
    await _per_tenant(run)


async def automation_tick(ctx):
    """Part 7: every minute — resume waiting automation runs, time-based triggers, deferred cadence steps."""
    from app.modules.automation.engine import tick

    async def run(s):
        await tick(s)
    await _per_tenant(run)


async def sync_tick(ctx):
    """Part 8: every minute — poll due order sources and send outage alerts."""
    from app.modules.sync.service import run_due

    async def run(s):
        await run_due(s)
    await _per_tenant(run)


async def analytics_nightly(ctx):
    """03:00 Tehran: full fact rebuild, RFM scoring, goal pace alerts."""
    from app.modules.analytics import facts, goals, rfm

    async def run(s):
        await facts.rebuild_all(s)
        await rfm.run(s)
        await goals.alerts(s)
    await _per_tenant(run)


async def club_nightly(ctx):
    """02:00 Tehran: release pending points, expire, remind, tiers, birthdays, campaigns, Woo retries, balance verification."""
    from app.modules.club import service as club

    async def run(s):
        await club.release_pending(s)
        await club.expire_points(s)
        await club.expiry_reminders(s)
        await club.nightly_tiers(s)
        await club.birthday_job(s)
        await club.run_due_campaigns(s)
        await club.retry_woo_pushes(s)
        bad = await club.verify_balances(s)
        if bad:
            from app.modules.bots import service as bots
            await bots.broadcast(s, "sync_alerts", f"⚠️ مغایرت موجودی باشگاه در {len(bad)} عضو؛ دفتر ملاک است و اصلاح شد")
    await _per_tenant(run)


async def bot_morning_digest(ctx):
    from app.modules.bots.service import send_morning_digests

    async def run(s):
        await send_morning_digests(s)
    await _per_tenant(run)


async def bot_manager_summary(ctx):
    from app.modules.bots.service import send_manager_summary

    async def run(s):
        await send_manager_summary(s)
    await _per_tenant(run)


async def ticket_sla_tick(ctx):
    """SPEC 12.3: 80% warning, breach flags and the 3-day auto close of resolved tickets."""
    from app.modules.tickets.service import sla_tick

    async def run(s):
        await sla_tick(s)
    await _per_tenant(run)


async def webhook_tick(ctx):
    """SPEC 12.7: deliver due webhooks (retries with exponential backoff for 24 h)."""
    from app.modules.integrations.service import delivery_tick

    async def run(s):
        await delivery_tick(s)
    await _per_tenant(run)


async def integrations_nightly(ctx):
    from app.modules.integrations.service import purge_deliveries, purge_idempotency

    async def run(s):
        await purge_idempotency(s)
        await purge_deliveries(s)
    await _per_tenant(run)


async def occasions_daily(ctx):
    """B2B occasion reminders: one follow-up activity per corporate contact, N days before Nowruz, Yalda..."""
    from app.modules.acquisition.service import run_occasions

    async def run(s):
        await run_occasions(s)
    await _per_tenant(run)


async def startup(ctx):
    setup_logging()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    functions = [dispatch_outbox, import_job, export_job]
    cron_jobs = [
        cron(dispatch_outbox, second={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}, run_at_startup=True),
        cron(ensure_audit_partitions, hour={1}, minute={10}, run_at_startup=True),
        cron(cleanup_auth, hour={3}, minute={30}),
        cron(nightly_people, hour={2}, minute={15}),
        cron(nightly_health, hour={2}, minute={45}),
        cron(send_reminders, second={20}),
        cron(nightly_payments, hour={3}, minute={5}),
        cron(sms_tick, second={2, 7, 12, 17, 22, 27, 32, 37, 42, 47, 52, 57}),
        cron(sms_delivery, minute={1, 6, 11, 16, 21, 26, 31, 36, 41, 46, 51, 56}, second={30}),
        cron(automation_tick, second={10}),
        # no sync_tick: orders come from the embedded Order Sync engine (app/modules/ordersync); polling both would duplicate
        cron(club_nightly, hour={22}, minute={30}),              # 02:00 Tehran
        cron(analytics_nightly, hour={23}, minute={30}),         # 03:00 Tehran
        cron(bot_morning_digest, hour={5}, minute={0}),          # 08:30 Tehran (UTC+3:30)
        cron(bot_manager_summary, hour={17}, minute={30}),       # 21:00 Tehran
        cron(ticket_sla_tick, second={25}),
        cron(webhook_tick, second={5, 15, 25, 35, 45, 55}),
        cron(integrations_nightly, hour={23}, minute={50}),
        cron(sync_stock, minute={0, 15, 30, 45}, second={40}),
        cron(occasions_daily, hour={4}, minute={0}),             # 07:30 Tehran
    ]
