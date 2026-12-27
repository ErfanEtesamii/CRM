"""users.deleted_at: remove a departed colleague without losing their history

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-27 21:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('users', 'deleted_at')
