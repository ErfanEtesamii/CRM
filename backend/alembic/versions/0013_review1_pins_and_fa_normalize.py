"""review 1 part A: Persian name normalization data fix + duplicate re-scan

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-13 00:00:00.000000
"""
import uuid

from alembic import op
import sqlalchemy as sa

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    # normalize existing Persian text columns (ي->ی, ك->ک, ZWNJ artefacts, trim) so duplicate detection
    # on names recognizes variants like "مریم احمدي" vs "مریم احمدی"
    conn = op.get_bind()
    REPL = [("ي", "ی"), ("ك", "ک"), ("‌‌", "‌")]
    for table, cols in (
        ("people", ["first_name", "last_name", "display_name"]),
        ("companies", ["name"]),
        ("products", ["title"]),
    ):
        for col in cols:
            sql = f"SELECT id, {col} FROM {table} WHERE {col} IS NOT NULL"
            rows = conn.execute(sa.text(sql)).fetchall()
            for rid, val in rows:
                new_val = val
                for a, b in REPL:
                    new_val = new_val.replace(a, b)
                new_val = new_val.strip()
                if new_val != val:
                    conn.execute(sa.text(f"UPDATE {table} SET {col} = :v WHERE id = :id"), {"v": new_val, "id": rid})

    # re-run duplicate detection on people names now that look-alike letters are unified, so a pair like
    # "مریم احمدي" / "مریم احمدی" (identical once normalized) gets a merge candidate it didn't have before
    pairs = conn.execute(sa.text("""
        SELECT p1.tenant_id, p1.id, p2.id FROM people p1 JOIN people p2
          ON p1.tenant_id = p2.tenant_id AND p1.id < p2.id
        WHERE p1.deleted_at IS NULL AND p2.deleted_at IS NULL AND p1.merged_into_id IS NULL AND p2.merged_into_id IS NULL
          AND lower(p1.display_name) = lower(p2.display_name) AND length(p1.display_name) > 0
    """)).fetchall()
    for tenant_id, a_id, b_id in pairs:
        exists = conn.execute(sa.text(
            "SELECT 1 FROM merge_candidates WHERE entity='person' AND a_id=:a AND b_id=:b"), {"a": a_id, "b": b_id}).first()
        if exists:
            continue
        conn.execute(sa.text("""
            INSERT INTO merge_candidates (id, tenant_id, entity, a_id, b_id, score, reasons, status, created_at)
            VALUES (:id, :tenant_id, 'person', :a, :b, 70, '["name"]'::jsonb, 'open', now())
        """), {"id": uuid.uuid4(), "tenant_id": tenant_id, "a": a_id, "b": b_id})


def downgrade():
    pass
