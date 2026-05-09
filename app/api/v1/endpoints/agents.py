"""
Agent API Endpoints - PRODUCTION READY
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional

from app.core.auth_dependencies import get_current_active_user, get_db, require_admin
from app.db.models.user import User
from app.services.agents.agent_service import AgentService
from app.schemas.agent import (
    AgentCreate,
    AgentUpdate,
    AgentResponse,
    SessionCreate,
    SessionResponse,
    AgentMessage,
    AgentMessageResponse
)

router = APIRouter(prefix="/agents", tags=["agents"])


# ==================== AGENT CRUD ====================

@router.post("", response_model=AgentResponse)
async def create_agent(
    agent_data: AgentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Create new agent
    
    Requires authentication. Only the owner can manage the agent.
    """
    service = AgentService(db, current_user)
    
    try:
        agent = await service.create_agent(agent_data.model_dump())
        
        # Get stats
        stats = await service.get_agent_stats(agent.id)
        
        return AgentResponse(
            **agent.__dict__,
            total_sessions=stats["total_sessions"],
            completed_sessions=stats["completed_sessions"],
            completion_rate=stats["completion_rate"]
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[AgentResponse])
async def list_agents(
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """List all agents for current user"""
    service = AgentService(db, current_user)
    agents = await service.list_agents(status=status)
    
    # Enrich with stats
    result = []
    for agent in agents:
        stats = await service.get_agent_stats(agent.id)
        result.append(AgentResponse(
            **agent.__dict__,
            total_sessions=stats["total_sessions"],
            completed_sessions=stats["completed_sessions"],
            completion_rate=stats["completion_rate"]
        ))
    
    return result


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get agent by ID"""
    service = AgentService(db, current_user)
    
    try:
        agent = await service.get_agent(agent_id)
        stats = await service.get_agent_stats(agent.id)
        
        return AgentResponse(
            **agent.__dict__,
            total_sessions=stats["total_sessions"],
            completed_sessions=stats["completed_sessions"],
            completion_rate=stats["completion_rate"]
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: int,
    agent_data: AgentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Update agent configuration"""
    service = AgentService(db, current_user)
    
    try:
        agent = await service.update_agent(
            agent_id, 
            agent_data.model_dump(exclude_unset=True)
        )
        
        stats = await service.get_agent_stats(agent.id)
        
        return AgentResponse(
            **agent.__dict__,
            total_sessions=stats["total_sessions"],
            completed_sessions=stats["completed_sessions"],
            completion_rate=stats["completion_rate"]
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{agent_id}")
async def delete_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Delete agent"""
    service = AgentService(db, current_user)
    
    try:
        await service.delete_agent(agent_id)
        return {"message": "Agent deleted successfully"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ==================== AGENT SESSIONS ====================

@router.post("/sessions", response_model=SessionResponse)
async def start_session(
    session_data: SessionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_active_user)
):
    """
    Start a new agent session
    
    Creates a new session and returns the welcome message with first prompt
    """
    service = AgentService(db, user=current_user)

    try:
        # Call start_session with correct parameters
        session_result = await service.start_session(
            agent_id=session_data.agent_id,
            conversation_id=str(session_data.conversation_id) if session_data.conversation_id else None,
            user_id=current_user.id if current_user else None
        )

        # Extract session object and metadata
        session = session_result["session"]

        return SessionResponse(
            id=session.id,
            agent_id=session.agent_id,
            conversation_id=session.conversation_id,
            status=session.status,
            current_step=session_result["current_step"],
            collected_data=session.collected_data,
            retry_count=session.retry_count,
            started_at=session.started_at,
            completed_at=session.completed_at,
            welcome_message=session_result["welcome_message"],
            first_prompt=session_result["first_prompt"],
            progress=session_result["progress"],
            is_completed=session_result["is_completed"]
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")
          
@router.post("/sessions/{session_id}/message", response_model=AgentMessageResponse)
async def process_message(
    session_id: int,
    message: AgentMessage,
    db: AsyncSession = Depends(get_db)
):
    """
    Process user message in agent session
    
    No authentication required for guest sessions
    """
    service = AgentService(db)
    
    try:
        response = await service.process_message(
            session_id=session_id,
            user_message=message.user_message
        )
        
        return AgentMessageResponse(**response)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get session details"""
    service = AgentService(db)
    
    try:
        session = await service.get_session(session_id)
        return SessionResponse(
            id=session.id,
            agent_id=session.agent_id,
            conversation_id=session.conversation_id,
            status=session.status,
            current_step=session.current_step,
            collected_data=session.collected_data,
            retry_count=session.retry_count,
            started_at=session.started_at,
            completed_at=session.completed_at
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ==================== AGENT STATISTICS ====================

@router.get("/{agent_id}/stats")
async def get_agent_statistics(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Get detailed agent statistics"""
    service = AgentService(db, current_user)
    
    try:
        stats = await service.get_agent_stats(agent_id)
        return stats
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ==================== ADMIN ENDPOINTS ====================

@router.post("/cleanup-abandoned", dependencies=[Depends(require_admin)])
async def cleanup_abandoned_sessions(
    hours: int = 24,
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """
    Cleanup abandoned sessions (Admin only)
    
    Marks sessions as abandoned if no activity for specified hours
    """
    service = AgentService(db, current_user)
    
    count = await service.cleanup_abandoned_sessions(hours)
    
    return {
        "message": f"Cleaned up {count} abandoned sessions",
        "count": count
    }


@router.get("/templates/list")
async def list_agent_templates():
    """
    Get pre-built agent templates
    
    Public endpoint - no authentication required
    """
    from app.services.agents.templates import get_all_templates
    
    templates = get_all_templates()
    return {"templates": templates}


@router.get("/actions/list")
async def list_available_actions(
    current_user: User = Depends(get_current_active_user)
):
    """List all available actions that can be used in agents"""
    from app.services.agents.actions import ActionRegistry
    
    actions = ActionRegistry.list_actions()
    
    return {
        "actions": actions,
        "descriptions": {
            "save_to_db": "Save collected data to database",
            "send_email": "Send email notification",
            "send_whatsapp": "Send WhatsApp message via Twilio",
            "save_to_sheets": "Save to Google Sheets",
            "webhook": "Call external webhook",
        }
    }