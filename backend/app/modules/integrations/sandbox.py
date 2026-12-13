"""Sandbox tenant for integrators and n8n: separate tenant, fake data, test tokens (SPEC 12.7)."""
import uuid

from sqlalchemy import select

from app.core.context import set_tenant, current_tenant_id
from app.modules.identity import service as idsvc
from app.modules.identity.models import Role, Tenant, User
from app.modules.integrations import service as svc
from app.shared.sequences import ensure_sequences

SANDBOX_TENANT_ID = uuid.UUID("018f0000-0000-7000-8000-0000000005b0")
SANDBOX_EMAIL = "sandbox@sandbox.invalid"


async def ensure_sandbox(session) -> uuid.UUID:
    """Creates (once) the sandbox tenant with an owner user and demo records. Returns the acting user id."""
    from app.modules.people import service as people_svc
    from app.modules.pipelines import service as pipe_svc
    prev = current_tenant_id()
    tok = set_tenant(SANDBOX_TENANT_ID)
    try:
        if await session.get(Tenant, SANDBOX_TENANT_ID) is None:
            session.add(Tenant(id=SANDBOX_TENANT_ID, name="سندباکس (داده‌ی آزمایشی)"))
            await session.flush()
            await ensure_sequences(session, SANDBOX_TENANT_ID)
            roles = await idsvc.seed_roles(session)
            await idsvc.get_security(session)
            owner = roles["owner"] if isinstance(roles, dict) else (await session.execute(select(Role).where(Role.key == "owner", Role.tenant_id == SANDBOX_TENANT_ID))).scalar_one()
            import secrets
            u = await idsvc.create_user(session, SANDBOX_EMAIL, "کاربر سندباکس", secrets.token_urlsafe(24), owner)
            sales = await pipe_svc.save_pipeline(session, kind="deal", name="فروش نمونه", stages_in=[pipe_svc.StageIn(name="جدید", default_probability=10),
                                                                                                    pipe_svc.StageIn(name="پیشنهاد", default_probability=50)])
            await pipe_svc.save_pipeline(session, kind="case", name="درخواست‌های نمونه", stages_in=[pipe_svc.StageIn(name="جدید")])
            for first, last, mobile in (("آزمون", "یک", "09100000001"), ("آزمون", "دو", "09100000002"), ("آزمون", "سه", "09100000003")):
                p, _, _ = await people_svc.create_person(session, first_name=first, last_name=last, phones=[people_svc.PhoneIn(mobile, "mobile", True, False)],
                                                         owner_id=u.id, created_by=u.id, source="api")
                await pipe_svc.create_item(session, kind="deal", title=f"سفارش نمونه {last}", pipeline_id=sales.id, user=None, owner_id=u.id, person_id=p.id, amount=1_000_000)
            await session.flush()
        uid = (await session.execute(select(User.id).where(User.email == SANDBOX_EMAIL))).scalar_one()
        return uid
    finally:
        tok.var.reset(tok)


async def create_sandbox_token(session, created_by) -> tuple[object, str]:
    uid = await ensure_sandbox(session)
    tok = set_tenant(SANDBOX_TENANT_ID)
    try:
        return await svc.create_token(session, name="توکن آزمایشی سندباکس", scopes=["*:write"], user_id=uid, rate_limit=60, sandbox=True, created_by=created_by)
    finally:
        tok.var.reset(tok)
