"""Add dynamic per-plan features JSON map and max_wildcard_aliases column for Admin capability management

Revision ID: 007_admin_plan_feature_matrix
Revises: 006_tiered_roadmap_features
Create Date: 2026-11-29 21:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "007_admin_plan_feature_matrix"
down_revision: Union[str, None] = "006_tiered_roadmap_features"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "plans",
        sa.Column("max_wildcard_aliases", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "plans",
        sa.Column("features", sa.JSON().with_variant(JSONB, "postgresql"), server_default="{}", nullable=False),
    )
    op.execute("UPDATE plans SET max_wildcard_aliases = 100 WHERE name = 'personal'")
    op.execute("UPDATE plans SET max_wildcard_aliases = 500 WHERE name = 'plus'")
    op.execute("UPDATE plans SET max_wildcard_aliases = -1 WHERE name = 'pro'")


def downgrade() -> None:
    op.drop_column("plans", "features")
    op.drop_column("plans", "max_wildcard_aliases")
