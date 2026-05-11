"""
Finite State Machine for Agent Workflows
"""

from typing import Dict, Any, Optional, List
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class StepResult(str, Enum):
    """Step execution result"""
    SUCCESS = "success"
    RETRY = "retry"
    FAILED = "failed"
    SKIP = "skip"


class AgentStateMachine:
    """
    Manages agent workflow state transitions
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize state machine
        
        Args:
            config: Agent configuration with steps
        """
        self.steps = {step["id"]: step for step in config.get("steps", [])}
        self.current_step_id = None
        self.collected_data = {}
        self.retry_counts = {}
        
        # Find first step
        self.start_step_id = self._find_start_step()
    
    def _find_start_step(self) -> str:
        """Find the first step (no other step points to it)"""
        referenced_steps = set()
        for step in self.steps.values():
            if step.get("next_step"):
                referenced_steps.add(step["next_step"])
            if step.get("conditional_next"):
                referenced_steps.update(step["conditional_next"].values())
        
        # First step is one that's never referenced
        for step_id in self.steps.keys():
            if step_id not in referenced_steps:
                return step_id
        
        # Fallback: return first step
        return list(self.steps.keys())[0] if self.steps else None
    
    def get_current_step(self) -> Optional[Dict[str, Any]]:
        """Get current step configuration"""
        if not self.steps:
            logger.error("AgentStateMachine has no steps configured")
            return None

        if not self.current_step_id:
            self.current_step_id = self.start_step_id

        if not self.current_step_id:
            logger.error("No valid start_step_id found")
            return None

        return self.steps.get(self.current_step_id)
    
    def process_user_input(
        self,
        user_input: str,
        ai_extracted_value: Optional[Any] = None
    ) -> tuple[StepResult, Optional[str]]:
        """
        Process user input for current workflow step
        """

        step = self.get_current_step()

        if step is None:
            logger.error(
                "process_user_input: current step is None"
            )
            return StepResult.FAILED, "Workflow configuration error"

        field = step.get("field")

        if not field:
            logger.error(
                "Step missing required 'field': %s",
                step
            )
            return StepResult.FAILED, "Invalid workflow step"

        field_type = step.get("field_type", "text")

        # ==========================================
        # NORMALIZE RAW INPUT
        # ==========================================

        normalized_user_input = (
            str(user_input).strip()
            if user_input is not None
            else ""
        )

        # ==========================================
        # SELECT FINAL VALUE
        # ==========================================

        value = None

        # Use AI extracted value only if explicitly enabled
        if step.get("ai_extract", True):

            # IMPORTANT:
            # Allow valid falsy values like 0 or 0.0
            if ai_extracted_value is not None:
                value = ai_extracted_value

        # Fallback to raw user input
        if value is None:
            value = normalized_user_input

        # ==========================================
        # FINAL NORMALIZATION
        # ==========================================

        if isinstance(value, str):
            value = value.strip()

        logger.info(
            "PROCESS INPUT | step=%s | field=%s | field_type=%s | raw_input=%s | ai_value=%s | final_value=%s",
            step.get("id"),
            field,
            field_type,
            normalized_user_input,
            ai_extracted_value,
            value
        )

        # ==========================================
        # VALIDATION
        # ==========================================

        is_valid, error = self._validate_value(
            value,
            step
        )

        if not is_valid:

            retry_count = (
                self.retry_counts.get(step["id"], 0) + 1
            )

            self.retry_counts[step["id"]] = retry_count

            logger.warning(
                "Validation failed | step=%s | retry=%s | error=%s | value=%s",
                step["id"],
                retry_count,
                error,
                value
            )

            if retry_count >= 3:

                return (
                    StepResult.FAILED,
                    f"Too many retries: {error}"
                )

            return StepResult.RETRY, error

        # ==========================================
        # STORE VALUE
        # ==========================================

        self.collected_data[field] = value

        logger.info(
            "Stored collected data | field=%s | value=%s",
            field,
            value
        )

        # ==========================================
        # DETERMINE NEXT STEP
        # ==========================================

        next_step_id = self._determine_next_step(
            step,
            value
        )

        self.current_step_id = next_step_id

        logger.info(
            "Transitioning workflow | current=%s | next=%s",
            step["id"],
            next_step_id
        )

        return StepResult.SUCCESS, None
    
    def _validate_value(self, value: Any, step: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        Validate value against step validation rules

        Returns:
            (is_valid, error_message)
        """

        validation = step.get("validation") or {}

        # Required check
        if step.get("required") and not value:
            return False, "This field is required"

        field_type = step.get("field_type", "text")

        if field_type == "email":
            if not re.match(
                r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
                str(value)
            ):
                return False, "Please provide a valid email address"

        elif field_type == "phone":
            digits = re.sub(r'\D', '', str(value))
            if len(digits) < 10:
                return False, "Please provide a valid phone number"

        elif field_type == "number":
            try:
                num_value = float(value)

                if validation.get("min_value") and num_value < validation["min_value"]:
                    return False, f"Value must be at least {validation['min_value']}"

                if validation.get("max_value") and num_value > validation["max_value"]:
                    return False, f"Value must be at most {validation['max_value']}"

            except ValueError:
                return False, "Please provide a valid number"

        # Normalize string values
        normalized_value = str(value).strip() if value is not None else ""
        logger.info(
            "Validation value=%s type=%s",
            value,
            type(value)
        )
        # Required check
        if step.get("required") and not normalized_value:
            return False, "This field is required"

        if isinstance(value, (str, int, float)):

            if (
                validation.get("min_length") is not None
                and len(normalized_value) < validation["min_length"]
            ):
                return False, (
                    f"Must be at least "
                    f"{validation['min_length']} characters"
                )

            if (
                validation.get("max_length") is not None
                and len(normalized_value) > validation["max_length"]
            ):
                return False, (
                    f"Must be at most "
                    f"{validation['max_length']} characters"
                )

        if validation.get("pattern"):
            if not re.match(validation["pattern"], str(value)):
                return False, "Invalid format"

        if validation.get("options"):
            if value not in validation["options"]:
                return False, f"Please choose from: {', '.join(validation['options'])}"

        return True, None
    
    def _determine_next_step(self, current_step: Dict[str, Any], value: Any) -> Optional[str]:
        """Determine next step based on current step and value"""
        # Check conditional routing
        conditional_next = current_step.get("conditional_next", {})
        if conditional_next:
            next_step = conditional_next.get(str(value))
            if next_step:
                return next_step
        
        return current_step.get("next_step")
    
    def is_complete(self) -> bool:
        return self.current_step_id is None
    
    def get_progress(self) -> Dict[str, Any]:
        """Get current progress"""
        total_steps = len(self.steps)
        completed_steps = len(self.collected_data)
        
        return {
            "total_steps": total_steps,
            "completed_steps": completed_steps,
            "progress_percentage": (completed_steps / total_steps * 100) if total_steps > 0 else 0,
            "current_step": self.current_step_id,
            "collected_data": self.collected_data
        }