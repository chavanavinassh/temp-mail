"""Add email intelligence, smart OTP, inbox sharing, and business plan schema additions

Revision ID: 004_email_intelligence_and_business_plan
Revises: 003_domain_verification_token
Create Date: 2026-11-22 03:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = '004_email_intelligence_and_business_plan'
down_revision: Union[str, None] = '003_domain_verification_token'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Inboxes
    op.add_column('inboxes', sa.Column('share_token_hash', sa.String(64), nullable=True))
    op.add_column('inboxes', sa.Column('share_token_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_inboxes_share_token_hash', 'inboxes', ['share_token_hash'])

    # Messages
    op.add_column('messages', sa.Column('otp_code', sa.String(32), nullable=True))
    op.add_column('messages', sa.Column('otp_service', sa.String(50), nullable=True))
    op.add_column('messages', sa.Column('otp_expiry_hint', sa.String(50), nullable=True))
    op.add_column('messages', sa.Column('is_starred', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('messages', sa.Column('tags', sa.JSON().with_variant(JSONB, "postgresql"), server_default='[]', nullable=False))
    op.add_column('messages', sa.Column('spf_status', sa.String(20), server_default='none', nullable=True))
    op.add_column('messages', sa.Column('dkim_status', sa.String(20), server_default='none', nullable=True))
    op.add_column('messages', sa.Column('is_suspicious_phishing', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('messages', sa.Column('summary', sa.Text(), nullable=True))
    op.add_column('messages', sa.Column('category', sa.String(30), server_default='transactional', nullable=False))
    op.create_index('ix_messages_otp_code', 'messages', ['otp_code'])
    op.create_index('ix_messages_is_starred', 'messages', ['is_starred'])

    # Domains
    op.add_column('domains', sa.Column('is_disposable_risk', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('domains', sa.Column('blacklist_status', sa.String(20), server_default='clean', nullable=False))
    op.add_column('domains', sa.Column('blacklist_details', sa.JSON().with_variant(JSONB, "postgresql"), server_default='{}', nullable=False))
    op.add_column('domains', sa.Column('smtp_latency_ms', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('domains', 'smtp_latency_ms')
    op.drop_column('domains', 'blacklist_details')
    op.drop_column('domains', 'blacklist_status')
    op.drop_column('domains', 'is_disposable_risk')

    op.drop_index('ix_messages_is_starred', 'messages')
    op.drop_index('ix_messages_otp_code', 'messages')
    op.drop_column('messages', 'category')
    op.drop_column('messages', 'summary')
    op.drop_column('messages', 'is_suspicious_phishing')
    op.drop_column('messages', 'dkim_status')
    op.drop_column('messages', 'spf_status')
    op.drop_column('messages', 'tags')
    op.drop_column('messages', 'is_starred')
    op.drop_column('messages', 'otp_expiry_hint')
    op.drop_column('messages', 'otp_service')
    op.drop_column('messages', 'otp_code')

    op.drop_index('ix_inboxes_share_token_hash', 'inboxes')
    op.drop_column('inboxes', 'share_token_expires_at')
    op.drop_column('inboxes', 'share_token_hash')
