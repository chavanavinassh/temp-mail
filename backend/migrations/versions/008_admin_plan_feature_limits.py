"""Add configurable per-feature numeric limits JSON map on plans table

Revision ID: 008_admin_plan_feature_limits
Revises: 007_admin_plan_feature_matrix
Create Date: 2026-11-29 21:52:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "008_admin_plan_feature_limits"
down_revision: Union[str, None] = "007_admin_plan_feature_matrix"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "plans",
        sa.Column("feature_limits", sa.JSON().with_variant(JSONB, "postgresql"), server_default="{}", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("plans", "feature_limits")
