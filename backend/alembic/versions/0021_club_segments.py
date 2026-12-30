"""club segments: per-segment tiers, member segment and 12-month order count

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-30 09:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('club_tiers', sa.Column('segment', sa.String(10)))
    op.add_column('club_tiers', sa.Column('min_orders', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('club_members', sa.Column('orders_12m', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('club_members', sa.Column('segment', sa.String(10), nullable=False, server_default='online'))
    op.add_column('club_members', sa.Column('segment_manual', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index('ix_club_members_segment', 'club_members', ['segment'])


def downgrade():
    op.drop_index('ix_club_members_segment', 'club_members')
    for table, column in (('club_members', 'segment_manual'), ('club_members', 'segment'), ('club_members', 'orders_12m'),
                          ('club_tiers', 'min_orders'), ('club_tiers', 'segment')):
        op.drop_column(table, column)
