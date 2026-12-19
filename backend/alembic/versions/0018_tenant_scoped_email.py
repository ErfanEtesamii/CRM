"""users.email unique per tenant (company switcher)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-19 13:30:00.000000
"""
from alembic import op


revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint('uq_users_email', 'users', type_='unique')
    op.create_unique_constraint('uq_users_tenant_email', 'users', ['tenant_id', 'email'])


def downgrade():
    op.drop_constraint('uq_users_tenant_email', 'users', type_='unique')
    op.create_unique_constraint('uq_users_email', 'users', ['email'])
