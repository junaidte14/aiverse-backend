"""change_conversation_id_to_int_and_add_relationship

Revision ID: 182d311c1308
Revises: 36d3b0279270
Create Date: 2026-05-09 14:42:10.382508

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '182d311c1308'
down_revision: Union[str, None] = '36d3b0279270'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Convert the column type with an explicit cast
    op.alter_column('agent_sessions', 'conversation_id',
               existing_type=sa.VARCHAR(length=36),
               type_=sa.Integer(),
               existing_nullable=True,
               postgresql_using='conversation_id::integer')

    # 2. CLEANUP ORPHANS: Set conversation_id to NULL for any row where the ID 
    # doesn't exist in the conversations table.
    op.execute(
        "UPDATE agent_sessions SET conversation_id = NULL "
        "WHERE conversation_id NOT IN (SELECT id FROM conversations)"
    )

    # 3. DROP INDEX IF EXISTS: This prevents the 'DuplicateTable/relation already exists' error
    op.execute("DROP INDEX IF EXISTS ix_agent_sessions_conversation_id")

    # 4. Create the index fresh
    op.create_index(op.f('ix_agent_sessions_conversation_id'), 'agent_sessions', ['conversation_id'], unique=False)

    # 5. Create the foreign key constraint
    op.create_foreign_key(
        op.f('fk_agent_sessions_conversation_id_conversations'), 
        'agent_sessions', 
        'conversations', 
        ['conversation_id'], 
        ['id']
    )
            
def downgrade() -> None:
    op.drop_constraint(op.f('fk_agent_sessions_conversation_id_conversations'), 'agent_sessions', type_='foreignkey')
    op.create_index('ix_agent_sessions_conversation_id', 'agent_sessions', ['conversation_id'], unique=False)
    op.alter_column('agent_sessions', 'conversation_id',
               existing_type=sa.Integer(),
               type_=sa.VARCHAR(length=36),
               existing_nullable=True)