"""
Agent Actions Registry
Pluggable action system
"""

from typing import Dict, Any, Callable, Awaitable, List
import logging

logger = logging.getLogger(__name__)


class ActionRegistry:
    """
    Registry for agent actions
    Allows dynamic registration of custom actions
    """
    
    _actions: Dict[str, Callable[[Dict[str, Any], Dict[str, Any]], Awaitable[Dict[str, Any]]]] = {}
    
    @classmethod
    def register(cls, action_type: str):
        """Decorator to register an action"""
        def decorator(func):
            cls._actions[action_type] = func
            logger.info(f"Registered action: {action_type}")
            return func
        return decorator
    
    @classmethod
    def get_action(cls, action_type: str):
        """Get action by type"""
        return cls._actions.get(action_type)
    
    @classmethod
    def list_actions(cls) -> List[str]:
        """List all registered actions"""
        return list(cls._actions.keys())
    
    @classmethod
    async def execute(cls, action_type: str, session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute an action
        
        Args:
            action_type: Type of action
            session_data: Data collected in session
            config: Action configuration
            
        Returns:
            Dict with success status and response
        """
        action_func = cls.get_action(action_type)
        
        if not action_func:
            raise ValueError(f"Unknown action type: {action_type}")
        
        try:
            result = await action_func(session_data, config)
            return {
                "success": True,
                "action_type": action_type,
                "result": result
            }
        except Exception as e:
            logger.error(f"Action {action_type} failed: {str(e)}")
            return {
                "success": False,
                "action_type": action_type,
                "error": str(e)
            }