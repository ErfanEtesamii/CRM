"""Per-tenant key/value settings for the 12.x modules, and small notification helpers shared by them."""
from sqlalchemy import select

from app.core.context import current_tenant_id
from app.modules.integrations.models import ModuleSetting

DEFAULTS: dict[str, dict] = {
    "tickets": {"portal_sms": "پاسخ جدید برای درخواست شماره {number} ثبت شد: {link}", "auto_close_days": 3,
                "opened_sms": "درخواست شما با شماره {number} ثبت شد. پیگیری: {link}"},
    "warranty": {"welcome_points": 100, "default_months": 12, "confirm_sms": "گارانتی محصول شما تا {expires} فعال شد. باشگاه مشتریان فرازهنر",
                 "pipeline_name": "فعال‌سازی گارانتی"},
    "ai": {"enabled": False, "provider": "fake", "base_url": "", "model": "", "api_key_enc": "", "disabled_user_ids": [],
           "cost_per_1k_in": 0.0, "cost_per_1k_out": 0.0},
}


async def get(session, key: str) -> dict:
    row = (await session.execute(select(ModuleSetting).where(ModuleSetting.tenant_id == current_tenant_id(),
                                                              ModuleSetting.key == key))).scalar_one_or_none()
    return {**DEFAULTS.get(key, {}), **((row.value if row else None) or {})}


async def put(session, key: str, value: dict) -> dict:
    row = (await session.execute(select(ModuleSetting).where(ModuleSetting.tenant_id == current_tenant_id(),
                                                              ModuleSetting.key == key))).scalar_one_or_none()
    if row is None:
        row = ModuleSetting(key=key, value={})
        session.add(row)
    row.value = {**(row.value or {}), **value}
    await session.flush()
    return {**DEFAULTS.get(key, {}), **row.value}


async def notify_users(session, user_ids, title: str, body: str | None = None, link: str | None = None, category: str = "system",
                       important: bool | None = None):
    from app.modules.identity.models import User
    from app.shared.notifications import notify
    seen = set()
    for uid in user_ids or []:
        if uid is None or uid in seen:
            continue
        seen.add(uid)
        u = await session.get(User, uid)
        if u is not None and u.is_active:
            await notify(session, u, category, title, body, link, important)


async def manager_of(session, user_id):
    """Manager of the first team the user belongs to (used for SLA and low-score escalation)."""
    from app.modules.identity.models import Team, TeamMember
    if user_id is None:
        return None
    return (await session.execute(select(Team.manager_user_id).join(TeamMember, TeamMember.team_id == Team.id)
                                  .where(TeamMember.user_id == user_id, Team.manager_user_id.is_not(None)).limit(1))).scalar_one_or_none()
