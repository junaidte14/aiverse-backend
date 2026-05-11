"""removed relation

Revision ID: 36d3b0279270
Revises: 400082e4300f
Create Date: 2026-05-08 22:30:41.100311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '36d3b0279270'
down_revision: Union[str, None] = '400082e4300f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(op.f('ix_agent_sessions_conversation_id'), 'agent_sessions', ['conversation_id'], unique=False)
    

def downgrade() -> None:
    op.drop_index(op.f('ix_agent_sessions_conversation_id'), table_name='agent_sessions')
    