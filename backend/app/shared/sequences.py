"""Per-tenant human-readable numbers (SPEC 2.5). Gap-free inside the business transaction:
the UPDATE ... RETURNING row lock is held until the caller commits."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import current_tenant_id

# key -> (prefix, start value). deal starts after Didar's last number.
DEFAULT_SEQUENCES = {
    "deal": ("", 7465), "case": ("", 1), "person": ("", 10146), "company": ("", 1),
    "invoice": ("", 103), "proforma": ("Q-", 24), "ticket": ("", 1), "club_member": ("FH-", 100001),
    "user": ("", 1001),
}


async def ensure_sequences(session: AsyncSession, tenant_id=None):
    tid = tenant_id or current_tenant_id()
    for key, (prefix, start) in DEFAULT_SEQUENCES.items():
        await session.execute(text(
            "INSERT INTO sequences (tenant_id, key, prefix, next_value) VALUES (:t, :k, :p, :v) "
            "ON CONFLICT (tenant_id, key) DO NOTHING"), {"t": tid, "k": key, "p": prefix, "v": start})


async def next_number(session: AsyncSession, key: str) -> int:
    row = (await session.execute(text(
        "UPDATE sequences SET next_value = next_value + 1 WHERE tenant_id = :t AND key = :k "
        "RETURNING next_value - 1"), {"t": current_tenant_id(), "k": key})).first()
    if row is None:
        raise LookupError(f"sequence {key!r} is not configured")
    return row[0]


async def next_code(session: AsyncSession, key: str) -> str:
    """Number with its prefix, e.g. 'Q-24' or 'FH-100001'."""
    n = await next_number(session, key)
    prefix = (await session.execute(text("SELECT prefix FROM sequences WHERE tenant_id=:t AND key=:k"),
                                    {"t": current_tenant_id(), "k": key})).scalar_one()
    return f"{prefix}{n}"


async def set_floor(session: AsyncSession, key: str, minimum_next: int):
    """Migration helper: make sure the next number is above imported data."""
    await session.execute(text(
        "UPDATE sequences SET next_value = GREATEST(next_value, :v) WHERE tenant_id=:t AND key=:k"),
        {"v": minimum_next, "t": current_tenant_id(), "k": key})
