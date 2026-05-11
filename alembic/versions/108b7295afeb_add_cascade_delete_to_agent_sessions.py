"""add cascade delete to agent_sessions conversation FK

Revision ID: 108b7295afeb
Revises: 182d311c1308
Create Date: 2026-05-09

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers
revision: str = "108b7295afeb"
down_revision: Union[str, None] = "182d311c1308"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop old FK
    op.drop_constraint(
        "fk_agent_sessions_conversation_id_conversations",
        "agent_sessions",
        type_="foreignkey",
    )

    # Recreate with CASCADE
    op.create_foreign_key(
        "fk_agent_sessions_conversation_id_conversations",
        "agent_sessions",
        "conversations",
        ["conversation_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    # Drop cascade FK
    op.drop_constraint(
        "fk_agent_sessions_conversation_id_conversations",
        "agent_sessions",
        type_="foreignkey",
    )

    # Restore original FK
    op.create_foreign_key(
        "fk_agent_sessions_conversation_id_conversations",
        "agent_sessions",
        "conversations",
        ["conversation_id"],
        ["id"],
    )