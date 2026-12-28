"""order automation: API panel connections, embedded Order Sync state, longer product codes

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-28 09:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def _base():
    return [sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)]


def upgrade():
    op.create_table('api_connections', *_base(),
                    sa.Column('provider', sa.String(30), nullable=False),
                    sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('config_enc', sa.Text()),
                    sa.UniqueConstraint('tenant_id', 'provider', name='uq_api_connections_provider'))
    op.create_table('order_sync_state', *_base(),
                    sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('config_enc', sa.Text()), sa.Column('token_enc', sa.Text()),
                    sa.Column('webhook_token_enc', sa.Text()),
                    sa.Column('restart_nonce', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('status', postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
                    sa.Column('heartbeat_at', sa.DateTime(timezone=True)), sa.Column('log_tail', sa.Text()),
                    sa.UniqueConstraint('tenant_id', name='uq_order_sync_state_tenant'))
    op.create_table('order_sync_contact_codes', *_base(),
                    sa.Column('code', sa.String(200), nullable=False),
                    sa.Column('person_id', postgresql.UUID(as_uuid=True),
                              sa.ForeignKey('people.id', ondelete='CASCADE'), nullable=False),
                    sa.UniqueConstraint('tenant_id', 'code', name='uq_order_sync_contact_code'))
    for table in ('api_connections', 'order_sync_state', 'order_sync_contact_codes'):
        op.create_index(f'ix_{table}_tenant_id', table, ['tenant_id'])
    op.create_index('ix_order_sync_contact_codes_person_id', 'order_sync_contact_codes', ['person_id'])
    op.alter_column('products', 'code', type_=sa.String(300), existing_type=sa.String(60), existing_nullable=False)


def downgrade():
    op.alter_column('products', 'code', type_=sa.String(60), existing_type=sa.String(300), existing_nullable=False)
    for table in ('order_sync_contact_codes', 'order_sync_state', 'api_connections'):
        op.drop_table(table)
