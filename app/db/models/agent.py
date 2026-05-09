"""
Agent System Models
"""

from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    JSON,
    ForeignKey,
    Text,
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship
import enum
from sqlalchemy.dialects import postgresql

from app.db.base import Base


class AgentType(str, enum.Enum):
    """Agent types"""
    ORDER_TAKING = "order_taking"
    APPOINTMENT_BOOKING = "appointment_booking"
    SUPPORT_TICKET = "support_ticket"
    LEAD_QUALIFICATION = "lead_qualification"
    SURVEY = "survey"
    CUSTOM = "custom"


class AgentStatus(str, enum.Enum):
    """Agent status"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DRAFT = "draft"


class SessionStatus(str, enum.Enum):
    """Session status"""
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
    FAILED = "failed"


class Agent(Base):
    """
    Agent Configuration
    Defines the behavior, steps, and actions of a conversational agent
    """
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, index=True)
    
    # Basic Info
    name = Column(String(255), nullable=False)
    agent_type = Column(
        SQLEnum(
            AgentType,
            values_callable=lambda x: [e.value for e in x],
            name="agenttype",
            create_type=False,
        ),
        nullable=False
    )

    description = Column(Text, nullable=True)
    
    status = Column(
        SQLEnum(
            AgentStatus,
            values_callable=lambda x: [e.value for e in x],
            name="agentstatus",
            create_type=False,
        ),
        default=AgentStatus.DRAFT
    )
    
    # Owner
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Configuration
    config = Column(JSON, nullable=False)

    @property
    def steps_config(self):
        """Helper to access steps directly from config dict"""
        return self.config.get("steps", [])
    
    # Example config structure:
    # {
    #     "steps": [
    #         {
    #             "id": "step_1",
    #             "name": "collect_name",
    #             "prompt": "What's your name?",
    #             "field": "customer_name",
    #             "field_type": "text",
    #             "required": true,
    #             "validation": {"min_length": 2, "max_length": 100},
    #             "next_step": "step_2"
    #         }
    #     ],
    #     "actions": [
    #         {
    #             "trigger": "on_completion",
    #             "type": "save_to_db",
    #             "config": {"table": "orders"}
    #         }
    #     ]
    # }
    
    # Prompts
    welcome_message = Column(Text, nullable=True)
    completion_message = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Settings
    max_retries = Column(Integer, default=3)
    timeout_minutes = Column(Integer, default=30)
    enable_fallback_human = Column(Boolean, default=False)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="agents")
    sessions = relationship("AgentSession", back_populates="agent", cascade="all, delete-orphan")


class AgentSession(Base):
    """
    Agent Session - Tracks individual user interactions with agents
    """
    __tablename__ = "agent_sessions"

    id = Column(Integer, primary_key=True, index=True)
    
    # References
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False)
    conversation_id = Column(Integer, ForeignKey(
        "conversations.id",
        ondelete="CASCADE"
    ), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # For logged-in users
    
    # Session State
    status = Column(
        SQLEnum(
            SessionStatus,
            values_callable=lambda x: [e.value for e in x],
            name="sessionstatus",
            create_type=False,
        ),
        default=SessionStatus.IN_PROGRESS
    )
    current_step = Column(String(100), nullable=True)
    collected_data = Column(JSON, default=dict)
    # Example: {"customer_name": "John", "email": "john@example.com", "order_items": [...]}
    
    # Tracking
    retry_count = Column(Integer, default=0)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    last_activity_at = Column(DateTime, default=datetime.utcnow)
    
    # Metadata
    session_metadata = Column("metadata", JSON, default=dict)  # Additional tracking info
    
    # Relationships
    agent = relationship("Agent", back_populates="sessions")
    conversation = relationship(
        "Conversation",
        back_populates="agent_sessions"
    )
    actions = relationship("AgentActionLog", back_populates="session", cascade="all, delete-orphan")


class AgentActionLog(Base):
    """
    Log of actions executed by agents
    """
    __tablename__ = "agent_action_logs"

    id = Column(Integer, primary_key=True, index=True)
    
    session_id = Column(Integer, ForeignKey("agent_sessions.id"), nullable=False)
    
    # Action details
    action_type = Column(String(100), nullable=False)  # send_email, save_to_db, etc.
    action_config = Column(JSON, nullable=False)
    
    # Result
    status = Column(String(50), nullable=False)  # success, failed, pending
    response = Column(JSON, nullable=True)  # Action response data
    error = Column(Text, nullable=True)
    
    # Timing
    executed_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    session = relationship("AgentSession", back_populates="actions")