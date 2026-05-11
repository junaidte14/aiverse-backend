"""align_agent_ids

Revision ID: 400082e4300f
Revises: fce156afe805
Create Date: 2026-05-08 22:14:07.990049

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '400082e4300f'
down_revision: Union[str, None] = 'fce156afe805'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint('fk_agent_sessions_conversation_id_conversations', 'agent_sessions', type_='foreignkey')

    # 2. Change the type to String/VARCHAR to match RAG/Regular chat UUIDs
    op.alter_column('agent_sessions', 'conversation_id',
               existing_type=sa.INTEGER(),
               type_=sa.String(length=36),
               existing_nullable=True,
               # Add this line to handle the data conversion safely
               postgresql_using='conversation_id::text')


def downgrade() -> None:
    # To go back, we change type first, then re-add the constraint
    op.alter_column('agent_sessions', 'conversation_id',
               existing_type=sa.String(length=36),
               type_=sa.INTEGER(),
               existing_nullable=True,
               postgresql_using='conversation_id::integer')
    
    op.create_foreign_key(
        'fk_agent_sessions_conversation_id_conversations',
        'agent_sessions', 'conversations',
        ['conversation_id'], ['id']
    )