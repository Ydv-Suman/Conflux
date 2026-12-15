"""Stage 2: assistants, conversations, messages, share_previews

Revision ID: V002
Revises: V001
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID, ARRAY

revision = "V002"
down_revision = "V001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Enums ---
    assistant_type = sa.Enum("personal", "shared", name="assistant_type")
    assistant_type.create(op.get_bind(), checkfirst=True)

    conversation_visibility = sa.Enum("private", "shared", name="conversation_visibility")
    conversation_visibility.create(op.get_bind(), checkfirst=True)

    conversation_status = sa.Enum("active", "tombstoned", "purged", name="conversation_status")
    conversation_status.create(op.get_bind(), checkfirst=True)

    message_role = sa.Enum("user", "assistant", "system", name="message_role")
    message_role.create(op.get_bind(), checkfirst=True)

    # --- assistants ---
    op.create_table(
        "assistants",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("type", sa.Enum("personal", "shared", name="assistant_type", create_type=False), nullable=False),
        sa.Column("team_id", UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("configuration", JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_assistants_team", "assistants", ["team_id"])
    op.create_unique_constraint("uq_personal_per_user_team", "assistants", ["team_id", "user_id", "type"])

    # Partial unique index: one shared per team
    op.execute(
        "CREATE UNIQUE INDEX uq_shared_per_team ON assistants (team_id) WHERE type = 'shared'"
    )

    # --- conversations ---
    op.create_table(
        "conversations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("assistant_id", UUID(as_uuid=True), sa.ForeignKey("assistants.id"), nullable=False),
        sa.Column("team_id", UUID(as_uuid=True), nullable=False),
        sa.Column("workstream_id", UUID(as_uuid=True), nullable=True),
        sa.Column("visibility", sa.Enum("private", "shared", name="conversation_visibility", create_type=False), nullable=False, server_default="private"),
        sa.Column("status", sa.Enum("active", "tombstoned", "purged", name="conversation_status", create_type=False), nullable=False, server_default="active"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_by", UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("tombstoned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_conversations_assistant", "conversations", ["assistant_id"])
    op.create_index("ix_conversations_team", "conversations", ["team_id"])

    # --- messages ---
    op.create_table(
        "messages",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("conversation_id", UUID(as_uuid=True), sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("author_id", UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.Enum("user", "assistant", "system", name="message_role", create_type=False), nullable=False),
        sa.Column("body", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_messages_conversation", "messages", ["conversation_id", "created_at"])

    # --- share_previews ---
    op.create_table(
        "share_previews",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("conversation_id", UUID(as_uuid=True), sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("created_by", UUID(as_uuid=True), nullable=False),
        sa.Column("selected_message_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.Column("content_snapshot", JSONB, nullable=False),
        sa.Column("consumed", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("share_previews")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.execute("DROP INDEX IF EXISTS uq_shared_per_team")
    op.drop_table("assistants")
    sa.Enum(name="message_role").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="conversation_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="conversation_visibility").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="assistant_type").drop(op.get_bind(), checkfirst=True)
