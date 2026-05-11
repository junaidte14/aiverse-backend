"""
Agent Service - Core orchestration for conversational agents
PRODUCTION-READY VERSION - COMPLETE FIX
"""

from typing import Dict, Any, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timedelta
import uuid
import logging

from app.db.models.agent import Agent, AgentSession, AgentActionLog, SessionStatus
from app.schemas.agent import AgentCreate
from app.db.models.user import User
from app.services.agents.state_machine import AgentStateMachine, StepResult
from app.services.agents.actions import ActionRegistry
from app.services.agents.ai_extractor import AIValueExtractor
from app.services.conversation_service import ConversationService

logger = logging.getLogger(__name__)


class AgentService:
    """
    Main service for agent operations with production-ready error handling
    """
    
    def __init__(self, db: AsyncSession, user: Optional[User] = None):
        """
        Initialize agent service
        
        Args:
            db: Database session
            user: Current user (optional for guest sessions)
        """
        self.db = db
        self.user = user
        self.user_id = user.id if user else None
        self.ai_extractor = AIValueExtractor()
        self.conv_service = ConversationService(db)
    
    async def create_agent(self, agent_data: Dict[str, Any]) -> Agent:
        """
        Create new agent with transaction safety
        """
        try:
            # Convert all nested Pydantic objects safely
            agent_data = AgentCreate(**agent_data).model_dump(mode="python")

            agent = Agent(
                user_id=self.user_id,
                **agent_data
            )

            self.db.add(agent)
            await self.db.commit()
            await self.db.refresh(agent)
            
            logger.info(f"Created agent: {agent.name} (ID: {agent.id})")
            return agent

        except Exception as e:
            await self.db.rollback()
            logger.exception(f"Failed to create agent: {str(e)}")
            raise ValueError(f"Failed to create agent: {str(e)}")

    async def update_agent(self, agent_id: int, update_data: Dict[str, Any]) -> Agent:
        """
        Update agent configuration with transaction safety
        """
        try:
            result = await self.db.execute(
                select(Agent).where(
                    Agent.id == agent_id,
                    Agent.user_id == self.user_id
                )
            )
            agent = result.scalar_one_or_none()
            
            if not agent:
                raise ValueError("Agent not found or access denied")
            
            for key, value in update_data.items():
                if hasattr(agent, key):
                    setattr(agent, key, value)
            
            await self.db.commit()
            await self.db.refresh(agent)
            
            logger.info(f"Updated agent: {agent.name} (ID: {agent.id})")
            return agent
            
        except ValueError:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.exception(f"Failed to update agent {agent_id}: {str(e)}")
            raise ValueError(f"Failed to update agent: {str(e)}")
    
    async def delete_agent(self, agent_id: int) -> None:
        """
        Delete agent and all sessions with transaction safety
        """
        try:
            result = await self.db.execute(
                select(Agent).where(
                    Agent.id == agent_id,
                    Agent.user_id == self.user_id
                )
            )
            agent = result.scalar_one_or_none()
            
            if not agent:
                raise ValueError("Agent not found or access denied")
            
            agent_name = agent.name
            await self.db.delete(agent)
            await self.db.commit()
            
            logger.info(f"Deleted agent: {agent_name} (ID: {agent_id})")
            
        except ValueError:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.exception(f"Failed to delete agent {agent_id}: {str(e)}")
            raise ValueError(f"Failed to delete agent: {str(e)}")
    
    async def get_agent(self, agent_id: int) -> Agent:
        """Get agent by ID"""
        result = await self.db.execute(
            select(Agent).where(Agent.id == agent_id)
        )
        agent = result.scalar_one_or_none()
        
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")
        
        return agent
    
    async def list_agents(
        self, 
        user_id: Optional[int] = None,
        status: Optional[str] = None
    ) -> List[Agent]:
        """List agents with optional filters"""
        query = select(Agent)
        
        if user_id:
            query = query.where(Agent.user_id == user_id)
        elif self.user_id:
            query = query.where(Agent.user_id == self.user_id)
        
        if status:
            # Handle both string "active" and Enum AgentStatus.ACTIVE
            status_val = status.value if hasattr(status, "value") else str(status).lower()
            query = query.where(Agent.status == status_val)
        
        query = query.order_by(Agent.created_at.desc())
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    # app/services/agents/agent_service.py

    async def start_session(self, agent_id: int, conversation_id: Optional[int] = None, model_name: str = "default") -> Dict[str, Any]:
        logger.info(f"🚀 Starting agent session: agent_id={agent_id}, conv_id={conversation_id}")
        try:
            # Trace 1: Fetch Agent
            agent = await self.get_agent(agent_id)
            if not agent:
                logger.error(f"❌ Agent {agent_id} not found")
                raise ValueError(f"Agent {agent_id} not found")

            existing_session = await self.db.execute(
                select(AgentSession).where(
                    AgentSession.agent_id == agent_id,
                    AgentSession.user_id == self.user.id if self.user else None,
                    AgentSession.status == SessionStatus.IN_PROGRESS
                )
            )

            existing_session = existing_session.scalar_one_or_none()

            if existing_session:
                logger.info(f"♻️ Reusing existing session: {existing_session.id}")

                return {
                    "session": existing_session,
                    "conversation_id": existing_session.conversation_id,
                    "welcome_message": agent.welcome_message or "Welcome back!",
                    "current_step": None,
                    "first_prompt": agent.welcome_message,
                    "progress": 0,
                    "is_completed": False
                }
            
            # Trace 2: Dynamic Conversation
            if not conversation_id:
                logger.info("📝 No conversation_id provided. Creating new conversation...")
                if not self.user:
                    raise ValueError("User required to create agent conversation")
                
                new_conv = await self.conv_service.create_conversation(
                    user_id=self.user.id,
                    title = f"{agent.name} • {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} • {str(uuid.uuid4())[:4]}",
                    model_name=model_name
                )
                await self.db.flush() 
                conversation_id = new_conv.id
                logger.info(f"✅ Created conversation: {conversation_id}")

            steps = agent.steps_config
            first_step = steps[0] if steps else None
            
            # Session Creation
            session = AgentSession(
                agent_id=agent_id,
                conversation_id=conversation_id,
                user_id=self.user.id if self.user else None,
                status=SessionStatus.IN_PROGRESS,
                current_step=first_step.get("id") if first_step else None, 
                collected_data={},
                session_metadata={}
            )
            self.db.add(session)
            await self.db.flush()
            logger.info(f"✅ Created agent session: {session.id}")

            # State Machine & Welcome Message
            state_machine = AgentStateMachine(agent.config)
            if first_step:
                state_machine.current_step_id = first_step["id"]

            current_step = state_machine.get_current_step()
            welcome_msg = current_step["prompt"] if current_step else "Hello! How can I help?"

            # Trace 5: Persistence
            await self.conv_service.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=welcome_msg,
                metadata={"agent_session_id": session.id, "is_initial": True}
            )

            await self.db.commit()
            logger.info("🏁 Session start transaction committed successfully")
            
            # Trace 6: Return Mapping (Crucial for FastAPI Schema)
            return {
                "session": session,
                "conversation_id": conversation_id,
                "welcome_message": welcome_msg,
                "current_step": first_step,
                "first_prompt": welcome_msg, # Mapping for schema compatibility
                "progress": 0,
                "is_completed": False
            }
        except Exception as e:
            await self.db.rollback()
            logger.exception(
                f"💥 Failed to start session | "
                f"agent_id={agent_id} "
                f"conversation_id={conversation_id}"
            )
            raise
            
    async def process_message(
        self,
        session_id: int,
        user_message: str
    ) -> Dict[str, Any]:
        """
        Process user message in agent session
        """
        try:
            # =========================
            # Load session
            # =========================
            result = await self.db.execute(
                select(AgentSession).where(AgentSession.id == session_id)
            )

            session = result.scalar_one_or_none()

            if not session:
                raise ValueError(f"Session {session_id} not found")

            if session.status != SessionStatus.IN_PROGRESS:
                raise ValueError(
                    f"Session is {session.status}, cannot process messages"
                )

            # =========================
            # Save USER message
            # =========================
            if session.conversation_id:
                await self.conv_service.add_message(
                    conversation_id=int(session.conversation_id),
                    role="user",
                    content=user_message
                )

            # =========================
            # Load agent
            # =========================
            agent = await self.get_agent(session.agent_id)

            # =========================
            # Restore state machine
            # =========================
            state_machine = AgentStateMachine(agent.config)

            state_machine.current_step_id = session.current_step
            state_machine.collected_data = session.collected_data or {}
            state_machine.retry_counts = {}

            current_step = state_machine.get_current_step()

            if not current_step:
                return await self._complete_session(
                    session,
                    agent,
                    state_machine
                )

            # =========================
            # AI extraction
            # =========================
            extracted_value = None

            if current_step.get("ai_extract", True):
                try:
                    extracted_value = await self.ai_extractor.extract_value(
                        user_message=user_message,
                        field_name=current_step["field"],
                        field_type=current_step.get("field_type", "text"),
                        validation=current_step.get("validation")
                    )

                except Exception as e:
                    logger.warning(
                        f"AI extraction failed, using raw input: {str(e)}"
                    )

            # =========================
            # Process input
            # =========================
            result, error = state_machine.process_user_input(
                user_message,
                extracted_value
            )

            # =========================
            # Update session state
            # =========================
            session.collected_data = state_machine.collected_data
            session.current_step = state_machine.current_step_id
            session.last_activity_at = datetime.utcnow()

            # =========================================================
            # RETRY
            # =========================================================
            if result == StepResult.RETRY:

                session.retry_count += 1

                agent_text_response = error or "Please try again."

                if session.conversation_id:
                    await self.conv_service.add_message(
                        conversation_id=int(session.conversation_id),
                        role="assistant",
                        content=agent_text_response,
                        metadata={
                            "agent_session_id": session.id,
                            "is_retry": True
                        }
                    )

                await self.db.commit()

                return {
                    "message": agent_text_response,
                    "current_step": current_step["id"],
                    "step_prompt": current_step["prompt"],
                    "is_completed": False,
                    "retry": True,
                    "collected_data": state_machine.collected_data,
                    "progress": state_machine.get_progress()
                }

            # =========================================================
            # FAILED
            # =========================================================
            elif result == StepResult.FAILED:

                session.status = SessionStatus.FAILED

                agent_text_response = f"Session failed: {error}"

                if session.conversation_id:
                    await self.conv_service.add_message(
                        conversation_id=int(session.conversation_id),
                        role="assistant",
                        content=agent_text_response,
                        metadata={
                            "agent_session_id": session.id,
                            "is_failed": True
                        }
                    )

                await self.db.commit()

                logger.warning(
                    f"Session {session_id} failed: {error}"
                )

                return {
                    "message": agent_text_response,
                    "current_step": current_step["id"],
                    "step_prompt": current_step["prompt"],
                    "is_completed": False,
                    "failed": True
                }

            # =========================================================
            # SUCCESS
            # =========================================================
            elif result == StepResult.SUCCESS:

                # WORKFLOW COMPLETE
                if not state_machine.current_step_id:

                    completion_response = await self._complete_session(
                        session,
                        agent,
                        state_machine
                    )

                    if session.conversation_id:
                        await self.conv_service.add_message(
                            conversation_id=int(session.conversation_id),
                            role="assistant",
                            content=completion_response["message"],
                            metadata={
                                "agent_session_id": session.id,
                                "is_completion": True
                            }
                        )

                    return completion_response

                # MOVE TO NEXT STEP
                next_step = state_machine.get_current_step()

                agent_text_response = (
                    f"Great! {next_step['prompt']}"
                )

                session.retry_count = 0

                if session.conversation_id:
                    await self.conv_service.add_message(
                        conversation_id=int(session.conversation_id),
                        role="assistant",
                        content=agent_text_response,
                        metadata={
                            "agent_session_id": session.id,
                            "is_agent_step": True
                        }
                    )

                await self.db.commit()

                return {
                    "message": agent_text_response,
                    "current_step": next_step["id"],
                    "step_prompt": next_step["prompt"],
                    "is_completed": False,
                    "collected_data": state_machine.collected_data,
                    "progress": state_machine.get_progress()
                }

            # =========================================================
            # FALLBACK
            # =========================================================
            await self.db.commit()

            return {
                "message": "Unexpected workflow state",
                "current_step": current_step["id"],
                "step_prompt": current_step["prompt"],
                "is_completed": False
            }

        except ValueError:
            raise

        except Exception as e:
            await self.db.rollback()

            logger.exception(
                f"Failed to process message for session {session_id}: {str(e)}"
            )

            raise ValueError(
                f"Failed to process message: {str(e)}"
            )
        
    async def _complete_session(
        self, 
        session: AgentSession, 
        agent: Agent, 
        state_machine: AgentStateMachine
    ) -> Dict[str, Any]:
        """
        Complete agent session and execute actions
        """
        try:
            session.status = SessionStatus.COMPLETED
            session.completed_at = datetime.utcnow()
            session.collected_data = state_machine.collected_data

            collected_data = state_machine.collected_data

            # ==============================
            # 1. EXECUTE COMPLETION ACTIONS
            # ==============================
            actions = agent.config.get("actions", [])
            action_results = []

            for action_config in actions:
                if action_config.get("trigger") == "on_completion" and action_config.get("enabled", True):
                    try:
                        result = await self._execute_action(
                            session=session,
                            action_type=action_config["type"],
                            action_config=action_config.get("config", {}),
                            session_data=collected_data
                        )
                        action_results.append(result)

                    except Exception as e:
                        logger.error(
                            f"Action {action_config['type']} failed for session {session.id}: {str(e)}",
                            exc_info=True
                        )
                        action_results.append({
                            "action": action_config["type"],
                            "success": False,
                            "error": str(e)
                        })

            # ==============================
            # 2. GENERATE AI SUMMARY (NEW)
            # ==============================
            summary = ""

            try:
                summary = await self.ai_extractor.generate_summary(
                    agent_type=agent.agent_type,
                    agent_name=agent.name,
                    collected_data=collected_data
                )
            except Exception as e:
                logger.warning(f"Summary generation failed: {str(e)}")

                # fallback safe summary (no hardcoding fields)
                summary = "Summary could not be generated, but your data has been saved successfully."

            # ==============================
            # 3. SAVE TO CHAT HISTORY
            # ==============================
            if session.conversation_id:
                # final assistant message
                await self.conv_service.add_message(
                    conversation_id=int(session.conversation_id),
                    role="assistant",
                    content=agent.completion_message or "Thank you! Your submission is complete.",
                    metadata={
                        "agent_session_id": session.id,
                        "is_completion": True
                    }
                )

                # system-style structured summary message
                await self.conv_service.add_message(
                    conversation_id=int(session.conversation_id),
                    role="system",
                    content=f"Final Summary:\n{summary}",
                    metadata={
                        "agent_session_id": session.id,
                        "is_summary": True,
                        "collected_data": collected_data
                    }
                )

            await self.db.commit()

            logger.info(
                f"Completed session {session.id} for agent '{agent.name}'",
                extra={
                    "session_id": session.id,
                    "agent_id": agent.id,
                    "actions_executed": len(action_results)
                }
            )

            # ==============================
            # 4. RESPONSE
            # ==============================
            return {
                "message": agent.completion_message or "Thank you! Your submission is complete.",
                "current_step": None,
                "step_prompt": None,
                "is_completed": True,
                "collected_data": collected_data,
                "actions_executed": action_results,
                "summary": summary,
                "session_id": session.id
            }

        except Exception as e:
            await self.db.rollback()
            logger.exception(f"Failed to complete session {session.id}: {str(e)}")
            raise ValueError(f"Failed to complete session: {str(e)}")
            
    async def _execute_action(
        self, 
        session: AgentSession,
        action_type: str, 
        action_config: Dict[str, Any],
        session_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute an action and log it
        
        Args:
            session: Agent session
            action_type: Type of action
            action_config: Action configuration
            session_data: Collected session data
            
        Returns:
            Action result
        """
        try:
            # Execute action
            result = await ActionRegistry.execute(
                action_type=action_type,
                session_data=session_data,
                config=action_config
            )
            
            # Log action
            action_log = AgentActionLog(
                session_id=session.id,
                action_type=action_type,
                action_config=action_config,
                status="success" if result.get("success") else "failed",
                response=result.get("result"),
                error=result.get("error")
            )
            
            self.db.add(action_log)
            await self.db.commit()
            
            logger.info(
                f"Executed action {action_type} for session {session.id}",
                extra={
                    "action_type": action_type,
                    "session_id": session.id,
                    "success": result.get("success")
                }
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Action execution failed: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    async def get_session(self, session_id: int) -> AgentSession:
        """Get session by ID"""
        result = await self.db.execute(
            select(AgentSession).where(AgentSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        
        if not session:
            raise ValueError(f"Session {session_id} not found")
        
        return session
    
    async def get_agent_stats(self, agent_id: int) -> Dict[str, Any]:
        """Get agent statistics"""
        # Total sessions
        total_result = await self.db.execute(
            select(func.count(AgentSession.id)).where(
                AgentSession.agent_id == agent_id
            )
        )
        total_sessions = total_result.scalar() or 0
        
        # Completed sessions
        completed_result = await self.db.execute(
            select(func.count(AgentSession.id)).where(
                AgentSession.agent_id == agent_id,
                AgentSession.status == SessionStatus.COMPLETED
            )
        )
        completed_sessions = completed_result.scalar() or 0
        
        # Completion rate
        completion_rate = (completed_sessions / total_sessions * 100) if total_sessions > 0 else 0
        
        # Average completion time
        avg_time_result = await self.db.execute(
            select(func.avg(
                func.extract('epoch', AgentSession.completed_at - AgentSession.started_at)
            )).where(
                AgentSession.agent_id == agent_id,
                AgentSession.status == SessionStatus.COMPLETED
            )
        )
        avg_completion_seconds = avg_time_result.scalar() or 0
        
        return {
            "total_sessions": total_sessions,
            "completed_sessions": completed_sessions,
            "abandoned_sessions": total_sessions - completed_sessions,
            "completion_rate": round(completion_rate, 2),
            "avg_completion_time_minutes": round(avg_completion_seconds / 60, 2)
        }
    
    async def cleanup_abandoned_sessions(self, hours: int = 24) -> int:
        """
        Cleanup abandoned sessions older than specified hours
        
        Args:
            hours: Hours threshold
            
        Returns:
            Number of cleaned up sessions
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            result = await self.db.execute(
                select(AgentSession).where(
                    AgentSession.status == SessionStatus.IN_PROGRESS,
                    AgentSession.last_activity_at < cutoff_time
                )
            )
            sessions = result.scalars().all()
            
            for session in sessions:
                session.status = SessionStatus.ABANDONED
            
            await self.db.commit()
            
            logger.info(f"Marked {len(sessions)} sessions as abandoned")
            return len(sessions)
            
        except Exception as e:
            await self.db.rollback()
            logger.exception(f"Failed to cleanup abandoned sessions: {str(e)}")
            raise ValueError(f"Failed to cleanup sessions: {str(e)}")