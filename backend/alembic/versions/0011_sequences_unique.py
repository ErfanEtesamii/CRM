"""sequences: unique (tenant_id, key)

Without the constraint, ON CONFLICT DO NOTHING never fired and every seed run added
duplicate rows, which made next_code() fail with MultipleResultsFound.
Duplicates are collapsed keeping the highest next_value (no number is ever reused).

Revision ID: 0011
Revises: 0010
"""
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE sequences s SET next_value = m.mx
        FROM (SELECT tenant_id, key, MAX(next_value) AS mx FROM sequences GROUP BY tenant_id, key) m
        WHERE s.tenant_id = m.tenant_id AND s.key = m.key
    """)
    op.execute("""
        DELETE FROM sequences a USING sequences b
        WHERE a.tenant_id = b.tenant_id AND a.key = b.key AND a.ctid > b.ctid
    """)
    op.create_unique_constraint('uq_sequences_tenant_key', 'sequences', ['tenant_id', 'key'])


def downgrade():
    op.drop_constraint('uq_sequences_tenant_key', 'sequences', type_='unique')
