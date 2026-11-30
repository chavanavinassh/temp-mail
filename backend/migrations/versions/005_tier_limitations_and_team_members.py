"""Add tier limitations, team members, and message advanced auth signals

Revision ID: 005_tier_limitations_and_team_members
Revises: 004_email_intelligence_and_business_plan
Create Date: 2026-11-22 06:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers, used by Alembic.
revision: str = '005_tier_limitations_and_team_members'
down_revision: Union[str, None] = '004_email_intelligence_and_business_plan'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plans table updates
    op.add_column('plans', sa.Column('max_storage_bytes', sa.Integer(), server_default='1073741824', nullable=False))
    op.add_column('plans', sa.Column('max_custom_domains', sa.Integer(), server_default='0', nullable=False))
    op.add_column('plans', sa.Column('max_team_seats', sa.Integer(), server_default='1', nullable=False))
    op.add_column('plans', sa.Column('api_rate_limit_per_min', sa.Integer(), server_default='60', nullable=False))
    op.add_column('plans', sa.Column('otp_extraction_tier', sa.String(20), server_default='basic', nullable=False))
    op.add_column('plans', sa.Column('auth_signals_tier', sa.String(20), server_default='basic', nullable=False))
    op.add_column('plans', sa.Column('audit_logs_retention_days', sa.Integer(), server_default='0', nullable=False))
    op.add_column('plans', sa.Column('secure_sharing_configurable', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('plans', sa.Column('priority_support', sa.Boolean(), server_default='false', nullable=False))

    # Messages table updates
    op.add_column('messages', sa.Column('dmarc_status', sa.String(20), server_default='none', nullable=True))
    op.add_column('messages', sa.Column('auth_signatures_detail', sa.JSON().with_variant(JSONB, 'postgresql'), server_default='{}', nullable=False))

    # Team Members table
    op.create_table(
        'team_members',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('organization_user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('member_user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=True),
        sa.Column('invite_email', sa.String(254), nullable=False),
        sa.Column('invite_token', sa.String(64), nullable=True),
        sa.Column('role', sa.String(20), server_default='member', nullable=False),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_team_members_org_user', 'team_members', ['organization_user_id'])
    op.create_index('ix_team_members_member_user', 'team_members', ['member_user_id'])
    op.create_index('ix_team_members_invite_token', 'team_members', ['invite_token'])


def downgrade() -> None:
    op.drop_index('ix_team_members_invite_token', 'team_members')
    op.drop_index('ix_team_members_member_user', 'team_members')
    op.drop_index('ix_team_members_org_user', 'team_members')
    op.drop_table('team_members')

    op.drop_column('messages', 'auth_signatures_detail')
    op.drop_column('messages', 'dmarc_status')

    op.drop_column('plans', 'priority_support')
    op.drop_column('plans', 'secure_sharing_configurable')
    op.drop_column('plans', 'audit_logs_retention_days')
    op.drop_column('plans', 'auth_signals_tier')
    op.drop_column('plans', 'otp_extraction_tier')
    op.drop_column('plans', 'api_rate_limit_per_min')
    op.drop_column('plans', 'max_team_seats')
    op.drop_column('plans', 'max_custom_domains')
    op.drop_column('plans', 'max_storage_bytes')
