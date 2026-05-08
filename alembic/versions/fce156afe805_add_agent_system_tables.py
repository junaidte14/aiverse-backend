"""Add agent system tables

Revision ID: fce156afe805
Revises: 1b489abdb0b0
Create Date: 2026-05-08 17:30:42.542387

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'fce156afe805'
down_revision: Union[str, None] = '1b489abdb0b0'

def upgrade() -> None:
    # 1. Create the ENUM types using robust Postgres IF NOT EXISTS logic
    # This handles the DB side safely.
    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'agenttype') THEN
                CREATE TYPE agenttype AS ENUM (
                    'order_taking', 'appointment_booking', 'support_ticket', 
                    'lead_qualification', 'survey', 'custom'
                );
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'agentstatus') THEN
                CREATE TYPE agentstatus AS ENUM ('active', 'inactive', 'draft');
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'sessionstatus') THEN
                CREATE TYPE sessionstatus AS ENUM (
                    'in_progress', 'completed', 'abandoned', 'failed'
                );
            END IF;
        END $$;
    """)
    
    # 2. Create agents table
    op.create_table(
        'agents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        # CRITICAL: Use postgresql.ENUM with create_type=False
        sa.Column('agent_type', postgresql.ENUM('order_taking', 'appointment_booking', 'support_ticket', 'lead_qualification', 'survey', 'custom', name='agenttype', create_type=False), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', postgresql.ENUM('active', 'inactive', 'draft', name='agentstatus', create_type=False), nullable=False, server_default='draft'),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('welcome_message', sa.Text(), nullable=True),
        sa.Column('completion_message', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('max_retries', sa.Integer(), server_default='3'),
        sa.Column('timeout_minutes', sa.Integer(), server_default='30'),
        sa.Column('enable_fallback_human', sa.Boolean(), server_default='false'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )
    
    op.create_index('ix_agents_user_id', 'agents', ['user_id'])
    op.create_index('ix_agents_status', 'agents', ['status'])
    
    # 3. Create agent_sessions table
    op.create_table(
        'agent_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('agent_id', sa.Integer(), sa.ForeignKey('agents.id'), nullable=False),
        sa.Column('conversation_id', sa.Integer(), sa.ForeignKey('conversations.id'), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('status', postgresql.ENUM('in_progress', 'completed', 'abandoned', 'failed', name='sessionstatus', create_type=False), nullable=False, server_default='in_progress'),
        sa.Column('current_step', sa.String(100), nullable=True),
        sa.Column('collected_data', sa.JSON(), server_default='{}'),
        sa.Column('retry_count', sa.Integer(), server_default='0'),
        sa.Column('started_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('last_activity_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('metadata', sa.JSON(), server_default='{}'),
        sa.PrimaryKeyConstraint('id')
    )
    
    op.create_index('ix_agent_sessions_agent_id', 'agent_sessions', ['agent_id'])
    op.create_index('ix_agent_sessions_status', 'agent_sessions', ['status'])
    
    # 4. Create agent_action_logs table
    op.create_table(
        'agent_action_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), sa.ForeignKey('agent_sessions.id'), nullable=False),
        sa.Column('action_type', sa.String(100), nullable=False),
        sa.Column('action_config', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(50), nullable=False),
        sa.Column('response', sa.JSON(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('executed_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id')
    )
    
    op.create_index('ix_agent_action_logs_session_id', 'agent_action_logs', ['session_id'])


def downgrade() -> None:
    op.drop_table('agent_action_logs')
    op.drop_table('agent_sessions')
    op.drop_table('agents')
    
    op.execute('DROP TYPE IF EXISTS agenttype')
    op.execute('DROP TYPE IF EXISTS agentstatus')
    op.execute('DROP TYPE IF EXISTS sessionstatus')