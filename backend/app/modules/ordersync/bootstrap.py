"""Everything the engine expects to already exist in "Didar": the سفارشات pipeline and its stages, the
checklist activity types, one deal label per source, the default product group and the warehouse person."""
import secrets

from sqlalchemy import select

from app.core.context import current_tenant_id
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.activities.models import ActivityType
from app.modules.billing.models import ProductGroup
from app.modules.identity.models import Role, User
from app.modules.ordersync.models import OrderSyncState
from app.modules.people import service as people_svc
from app.modules.pipelines.models import Pipeline, Stage, Tag
from app.shared.search import normalize_fa

PIPELINE = "سفارشات"
FIRST_STAGE = "مشتری جدید"
EXPRESS_STAGE = "اکسپرس"
STAGES = [FIRST_STAGE, EXPRESS_STAGE, "ارسال", "تحویل"]
LABELS = [("تپسی", "#f97316"), ("دیجی کالا", "#ef4444"), ("دیجی کالا سریع", "#e11d48"), ("با سلام", "#f59e0b"),
          ("اسنپ", "#16a34a"), ("سایت فرازهنر", "#2563eb")]
# engine env suffix -> activity type name (matched after digit normalisation, so «پیامک 1» == «پیامک ۱»)
ACTIVITY_TYPES = [("NEW_CALL", "تماس جدید"), ("SMS1", "پیامک ۱"), ("SMS2", "پیامک ۲"), ("SHIP", "ارسال محصول"),
                  ("SMS3", "پیامک ۳"), ("SATISFACTION_CALL", "تماس رضایت")]
PRODUCT_GROUP = "سایر"


async def state_row(session) -> OrderSyncState:
    row = (await session.execute(select(OrderSyncState).where(
        OrderSyncState.tenant_id == current_tenant_id()))).scalar_one_or_none()
    if row is None:
        row = OrderSyncState(enabled=False, status={})
        session.add(row)
        await session.flush()
    for attr in ("token_enc", "webhook_token_enc"):
        if not decrypt_json(getattr(row, attr)).get("t"):
            setattr(row, attr, encrypt_json({"t": secrets.token_urlsafe(32)}))
    await session.flush()
    return row


async def default_owner(session, preferred=None) -> User | None:
    if preferred:
        u = await session.get(User, preferred)
        if u is not None and u.is_active and u.deleted_at is None and u.tenant_id == current_tenant_id():
            return u
    q = select(User).where(User.tenant_id == current_tenant_id(), User.is_active.is_(True), User.deleted_at.is_(None))
    owner = (await session.execute(q.join(Role, Role.id == User.role_id).where(Role.key == "owner")
                                   .order_by(User.created_at).limit(1))).scalar_one_or_none()
    return owner or (await session.execute(q.order_by(User.created_at).limit(1))).scalar_one_or_none()


async def ensure(session) -> dict[str, str]:
    """Idempotent. Returns the ids the engine is configured with."""
    tid = current_tenant_id()
    pipe = (await session.execute(select(Pipeline).where(
        Pipeline.tenant_id == tid, Pipeline.name == PIPELINE, Pipeline.kind == "deal"))).scalars().first()
    new_pipe = pipe is None
    if new_pipe:
        pipe = Pipeline(kind="deal", name=PIPELINE, order=0)
        session.add(pipe)
        await session.flush()
    elif pipe.archived:
        pipe.archived = False
    stages = {s.name: s for s in (await session.execute(select(Stage).where(
        Stage.pipeline_id == pipe.id, Stage.deleted_at.is_(None)))).scalars()}
    order = max((s.order for s in stages.values()), default=-1)
    for name in (STAGES if new_pipe else [FIRST_STAGE, EXPRESS_STAGE]):
        if name not in stages:
            order += 1
            stages[name] = Stage(pipeline_id=pipe.id, name=name, order=order)
            session.add(stages[name])

    types = {normalize_fa(t.name): t for t in (await session.execute(
        select(ActivityType).where(ActivityType.tenant_id == tid))).scalars()}
    ids: dict[str, object] = {}
    for suffix, name in ACTIVITY_TYPES:
        t = types.get(normalize_fa(name))
        if t is None:
            contact = name.startswith("تماس")
            t = ActivityType(name=name, icon="phone" if contact else "message-square", is_contact=contact)
            session.add(t)
        ids[suffix] = t

    have = set((await session.execute(select(Tag.name).where(Tag.tenant_id == tid))).scalars())
    for name, color in LABELS:
        if name not in have:
            session.add(Tag(name=name, color=color))

    group = (await session.execute(select(ProductGroup).where(
        ProductGroup.tenant_id == tid, ProductGroup.name == PRODUCT_GROUP))).scalars().first()
    if group is None:
        group = ProductGroup(name=PRODUCT_GROUP)
        session.add(group)
    person = await people_svc.get_system_person(session, "digikala_fbd")
    await session.flush()
    out = {"DIDAR_PIPELINE_ID": str(pipe.id), "DIDAR_PIPELINE_STAGE_ID": str(stages[FIRST_STAGE].id),
           "DIDAR_DEFAULT_PRODUCT_CATEGORY_ID": str(group.id),
           "DIDAR_WAREHOUSE_PLACEHOLDER_PERSON_ID": str(person.id)}
    out.update({f"DIDAR_ACTIVITY_TYPE_{suffix}_ID": str(t.id) for suffix, t in ids.items()})
    return out
