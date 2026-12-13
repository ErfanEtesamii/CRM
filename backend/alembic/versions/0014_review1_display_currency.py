"""review 1 part A, item 6: one display-currency setting for the whole app (default toman)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-13 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('billing_settings', sa.Column('display_currency', sa.String(length=6), nullable=False, server_default='toman'))


def downgrade():
    op.drop_column('billing_settings', 'display_currency')
