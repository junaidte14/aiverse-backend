"""
Agent Schemas
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, validator

from app.db.models.agent import AgentType, AgentStatus, SessionStatus


# ==================== STEP SCHEMAS ====================

class StepValidation(BaseModel):
    """Validation rules for a step"""
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    pattern: Optional[str] = None  # Regex pattern
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    options: Optional[List[str]] = None  # For select fields
    custom: Optional[Dict[str, Any]] = None


class AgentStep(BaseModel):
    """Single step in agent flow"""
    id: str = Field(..., description="Unique step identifier")
    name: str = Field(..., description="Step name")
    prompt: str = Field(..., description="Question/prompt to user")
    field: str = Field(..., description="Field name to store collected data")
    field_type: str = Field("text", description="text, number, email, phone, select, multiselect, date, file")
    required: bool = True
    validation: Optional[StepValidation] = None
    next_step: Optional[str] = None  # Next step ID, null if last step
    conditional_next: Optional[Dict[str, str]] = None  # Conditional routing: {"value": "next_step_id"}
    ai_extract: bool = True  # Use AI to extract value from natural language


class ActionConfig(BaseModel):
    """Configuration for an action"""
    trigger: str = Field(..., description="on_completion, on_step, on_error")
    trigger_step: Optional[str] = None  # Specific step ID if trigger is 'on_step'
    type: str = Field(..., description="Action type: save_to_db, send_email, etc.")
    config: Dict[str, Any] = Field(..., description="Action-specific configuration")
    enabled: bool = True


class AgentConfig(BaseModel):
    """Complete agent configuration"""
    steps: List[AgentStep]
    actions: List[ActionConfig]
    settings: Optional[Dict[str, Any]] = {}


# ==================== AGENT SCHEMAS ====================

class AgentCreate(BaseModel):
    """Create new agent"""
    name: str
    agent_type: AgentType
    description: Optional[str] = None
    config: AgentConfig
    welcome_message: Optional[str] = None
    completion_message: Optional[str] = "Thank you! We've received your information."
    error_message: Optional[str] = "I'm sorry, I didn't understand. Could you please try again?"
    max_retries: int = 3
    timeout_minutes: int = 30
    enable_fallback_human: bool = False


class AgentUpdate(BaseModel):
    """Update agent"""
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[AgentStatus] = None
    config: Optional[AgentConfig] = None
    welcome_message: Optional[str] = None
    completion_message: Optional[str] = None
    error_message: Optional[str] = None
    max_retries: Optional[int] = None
    timeout_minutes: Optional[int] = None
    enable_fallback_human: Optional[bool] = None


class AgentResponse(BaseModel):
    """Agent response"""
    id: int
    name: str
    agent_type: AgentType
    description: Optional[str]
    status: AgentStatus
    config: Dict[str, Any]
    welcome_message: Optional[str]
    completion_message: Optional[str]
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    # Statistics
    total_sessions: int = 0
    completed_sessions: int = 0
    completion_rate: float = 0.0

    class Config:
        from_attributes = True


# ==================== SESSION SCHEMAS ====================

class SessionCreate(BaseModel):
    """Create agent session"""
    agent_id: int
    conversation_id: Optional[int] = None
    user_id: Optional[int] = None


class SessionResponse(BaseModel):
    id: int
    agent_id: int
    conversation_id: Optional[int]
    status: SessionStatus
    current_step: Optional[str]
    collected_data: Dict[str, Any] = Field(default_factory=dict)
    retry_count: int
    started_at: datetime
    completed_at: Optional[datetime]
    welcome_message: Optional[str] = None
    first_prompt: Optional[str] = None
    progress: Optional[int] = None
    is_completed: bool = False

    class Config:
        from_attributes = True

class SessionUpdate(BaseModel):
    """Update session"""
    status: Optional[SessionStatus] = None
    current_step: Optional[str] = None
    collected_data: Optional[Dict[str, Any]] = None


# ==================== INTERACTION SCHEMAS ====================

class AgentMessage(BaseModel):
    """Message to/from agent"""
    session_id: int
    user_message: str
    agent_id: Optional[int] = None


class AgentMessageResponse(BaseModel):
    """Agent's response to user"""

    message: str

    current_step: Optional[str] = None
    step_prompt: Optional[str] = None

    is_completed: bool

    collected_data: Optional[Dict[str, Any]] = None
    next_action: Optional[str] = None

    retry: Optional[bool] = None
    failed: Optional[bool] = None
    progress: Optional[Dict[str, Any]] = None

    actions_executed: Optional[List[Dict[str, Any]]] = None
    session_id: Optional[int] = None