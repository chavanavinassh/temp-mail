"""Add verification_token to domains

Revision ID: 003_domain_verification_token
Revises: 002_stripe_billing
Create Date: 2026-11-21 23:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '003_domain_verification_token'
down_revision: Union[str, None] = '002_stripe_billing'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('domains', sa.Column('verification_token', sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column('domains', 'verification_token')
