"""Add tiered roadmap tables and hardening columns across Free, Personal, Plus Family, and Pro Developer

Revision ID: 006_tiered_roadmap_features
Revises: 005_tier_limitations_and_team_members
Create Date: 2026-11-28 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers, used by Alembic.
revision: str = "006_tiered_roadmap_features"
down_revision: Union[str, None] = "005_tier_limitations_and_team_members"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "alias_merchant_ledger",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("inbox_id", UUID(as_uuid=True), sa.ForeignKey("inboxes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alias_address", sa.String(254), nullable=False),
        sa.Column("sender_domain", sa.String(253), nullable=False),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_muted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("inbox_id", "sender_domain", name="uq_ledger_inbox_sender_domain"),
    )
    op.create_index("ix_alias_merchant_ledger_user_id", "alias_merchant_ledger", ["user_id"])
    op.create_index("ix_alias_merchant_ledger_inbox_id", "alias_merchant_ledger", ["inbox_id"])

    op.create_table(
        "inbound_rules",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("match_field", sa.String(20), nullable=False, server_default="from"),
        sa.Column("match_value", sa.String(255), nullable=False),
        sa.Column("action", sa.String(20), nullable=False, server_default="auto_tag"),
        sa.Column("action_tag", sa.String(30), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_inbound_rules_user_id", "inbound_rules", ["user_id"])

    op.create_table(
        "family_folders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("icon", sa.String(16), nullable=False, server_default="📁"),
        sa.Column("is_shared", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("allowed_member_ids", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_family_folders_owner_user_id", "family_folders", ["owner_user_id"])

    op.create_table(
        "chat_bridges",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("webhook_url_encrypted", sa.Text(), nullable=False),
        sa.Column("redact_sensitive", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("otp_only", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("folder_id", UUID(as_uuid=True), sa.ForeignKey("family_folders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chat_bridges_user_id", "chat_bridges", ["user_id"])

    op.create_table(
        "sms_webhook_bridges",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("bridge_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("bridge_prefix", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_sms_webhook_bridges_user_id", "sms_webhook_bridges", ["user_id"])

    op.create_table(
        "sms_otp_entries",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bridge_id", UUID(as_uuid=True), sa.ForeignKey("sms_webhook_bridges.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender", sa.String(100), nullable=False),
        sa.Column("body_preview", sa.String(255), nullable=False),
        sa.Column("otp_code", sa.String(32), nullable=True),
        sa.Column("otp_service", sa.String(50), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_sms_otp_entries_user_id", "sms_otp_entries", ["user_id"])
    op.create_index("ix_sms_otp_entries_received_at", "sms_otp_entries", ["received_at"])

    op.create_table(
        "extraction_schemas",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("fields_spec", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_extraction_schemas_user_id", "extraction_schemas", ["user_id"])

    op.create_table(
        "qa_portals",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("portal_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("passcode_hash", sa.String(64), nullable=True),
        sa.Column("inbox_ids", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False, server_default="[]"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_qa_portals_user_id", "qa_portals", ["user_id"])

    op.create_table(
        "support_tickets",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic", sa.String(150), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False, server_default="standard"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("sla_target_hours", sa.Integer(), nullable=False, server_default="48"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])

    op.add_column("inboxes", sa.Column("share_password_hash", sa.String(64), nullable=True))
    op.add_column("inboxes", sa.Column("grace_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("inboxes", sa.Column("folder_id", UUID(as_uuid=True), sa.ForeignKey("family_folders.id", ondelete="SET NULL"), nullable=True))
    op.add_column("inboxes", sa.Column("is_shared_with_team", sa.Boolean(), server_default="false", nullable=False))
    op.create_index("ix_inboxes_grace_expires_at", "inboxes", ["grace_expires_at"])

    op.add_column("messages", sa.Column("is_pinned", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("messages", sa.Column("structured_cards", sa.JSON().with_variant(JSONB, "postgresql"), server_default="{}", nullable=False))
    op.add_column("messages", sa.Column("raw_headers", sa.JSON().with_variant(JSONB, "postgresql"), server_default="{}", nullable=False))
    op.create_index("ix_messages_is_pinned", "messages", ["is_pinned"])

    op.add_column("attachments", sa.Column("extracted_text", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("attachments", "extracted_text")

    op.drop_index("ix_messages_is_pinned", "messages")
    op.drop_column("messages", "raw_headers")
    op.drop_column("messages", "structured_cards")
    op.drop_column("messages", "is_pinned")

    op.drop_index("ix_inboxes_grace_expires_at", "inboxes")
    op.drop_column("inboxes", "is_shared_with_team")
    op.drop_column("inboxes", "folder_id")
    op.drop_column("inboxes", "grace_expires_at")
    op.drop_column("inboxes", "share_password_hash")

    op.drop_index("ix_support_tickets_user_id", "support_tickets")
    op.drop_table("support_tickets")
    op.drop_index("ix_qa_portals_user_id", "qa_portals")
    op.drop_table("qa_portals")
    op.drop_index("ix_extraction_schemas_user_id", "extraction_schemas")
    op.drop_table("extraction_schemas")
    op.drop_index("ix_sms_otp_entries_received_at", "sms_otp_entries")
    op.drop_index("ix_sms_otp_entries_user_id", "sms_otp_entries")
    op.drop_table("sms_otp_entries")
    op.drop_index("ix_sms_webhook_bridges_user_id", "sms_webhook_bridges")
    op.drop_table("sms_webhook_bridges")
    op.drop_index("ix_chat_bridges_user_id", "chat_bridges")
    op.drop_table("chat_bridges")
    op.drop_index("ix_family_folders_owner_user_id", "family_folders")
    op.drop_table("family_folders")
    op.drop_index("ix_inbound_rules_user_id", "inbound_rules")
    op.drop_table("inbound_rules")
    op.drop_index("ix_alias_merchant_ledger_inbox_id", "alias_merchant_ledger")
    op.drop_index("ix_alias_merchant_ledger_user_id", "alias_merchant_ledger")
    op.drop_table("alias_merchant_ledger")
