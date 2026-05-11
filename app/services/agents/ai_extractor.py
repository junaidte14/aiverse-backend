"""
AI-powered value extraction from natural language
Uses Groq for fast, efficient extraction
"""

from typing import Dict, Any, Optional
import json
import re
from app.services.ai.unified_service import UnifiedAIService
from app.services.ai.base_provider import ChatMessage
import logging

logger = logging.getLogger(__name__)

EXCLUDED_SUMMARY_FIELDS = {
    "session_id",
    "conversation_id",
    "internal_notes",
    "debug_info",
    "metadata",
    "raw_response",
    "system_prompt",
    "token_usage",
    "created_at",
    "updated_at",
}

class AIValueExtractor:
    """
    Extract structured values from natural language using AI
    """
    
    def __init__(self):
        """Initialize extractor"""
        self.provider = "groq"
        self.model = "llama-3.1-8b-instant"  # Fast model for extraction
    
    async def extract_value(
        self,
        user_message: str,
        field_name: str,
        field_type: str,
        validation: Optional[Dict[str, Any]] = None
    ) -> Optional[Any]:
        """
        Extract structured value from natural language
        
        Args:
            user_message: User's natural language input
            field_name: Name of field to extract
            field_type: Type of field (text, email, phone, number, etc.)
            validation: Validation rules
            
        Returns:
            Extracted value or None
        """
        # For simple types, try direct extraction first
        if field_type == "email":
            email = self._extract_email(user_message)
            if email:
                return email
        
        elif field_type == "phone":
            phone = self._extract_phone(user_message)
            if phone:
                return phone
        
        elif field_type == "number":
            number = self._extract_number(user_message)
            if number is not None:
                return number
        
        # Use AI for complex extraction
        return await self._ai_extract(user_message, field_name, field_type, validation)
    
    def _extract_email(self, text: str) -> Optional[str]:
        """Extract email using regex"""
        pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        match = re.search(pattern, text)
        return match.group(0) if match else None
    
    def _extract_phone(self, text: str) -> Optional[str]:
        """Extract phone number"""
        # Remove all non-digits
        digits = re.sub(r'\D', '', text)
        
        # Check if we have enough digits
        if len(digits) >= 10:
            # Format as (XXX) XXX-XXXX
            if len(digits) == 10:
                return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
            elif len(digits) == 11 and digits[0] == '1':
                return f"+1 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
            else:
                return digits
        
        return None
    
    def _extract_number(self, text: str) -> Optional[float]:
        """Extract number from text"""
        # Try to find any number
        pattern = r'-?\d+\.?\d*'
        match = re.search(pattern, text)
        
        if match:
            try:
                return float(match.group(0))
            except ValueError:
                return None
        
        return None
    
    def _clean_summary_data(self, data: dict) -> dict:
        """
        Remove empty/internal fields before summary generation
        """

        cleaned = {}

        for key, value in data.items():

            if key in EXCLUDED_SUMMARY_FIELDS:
                continue

            if value in [None, "", [], {}, "null"]:
                continue

            cleaned[key] = value

        return cleaned

    async def generate_summary(
        self,
        agent_type: str,
        agent_name: str,
        collected_data: dict
    ) -> str:
        """
        Generate dynamic AI summary based on agent type
        """

        try:

            import json

            from app.services.agents.summary_prompts import SUMMARY_PROMPTS
            from app.services.ai.groq_provider import GroqProvider
            from app.services.ai.base_provider import ChatMessage

            # =========================
            # CLEAN DATA
            # =========================

            cleaned_data = self._clean_summary_data(collected_data)

            if not cleaned_data:
                return "Submission completed successfully."

            # =========================
            # GET AGENT PROMPT STRATEGY
            # =========================

            prompt_config = SUMMARY_PROMPTS.get(
                agent_type,
                SUMMARY_PROMPTS["default"]
            )

            # =========================
            # BUILD PROMPT
            # =========================

            prompt = f"""
    Agent Name: {agent_name}

    Instruction:
    {prompt_config["instruction"]}

    Structured Data:
    {json.dumps(cleaned_data, indent=2)}

    STRICT RULES:
    - Return ONLY the final summary
    - No introductions
    - No headings
    - No bullet points
    - No JSON
    - No field names repetition
    - No placeholder text
    - Sound natural and professional
    - Keep response between 2-5 sentences
    """

            provider = GroqProvider()

            response = await provider.chat(
                model=self.model,
                messages=[
                    ChatMessage(
                        role="system",
                        content=prompt_config["system"]
                    ),
                    ChatMessage(
                        role="user",
                        content=prompt
                    )
                ],
                temperature=0.2,
                max_tokens=180
            )

            if not response or not response.content:
                raise ValueError("Empty summary response")

            summary = response.content.strip()

            # =========================
            # CLEAN COMMON AI PREFIXES
            # =========================

            cleanup_prefixes = [
                "Here is",
                "Here's",
                "Summary:",
                "Final Summary:",
                "Below is",
            ]

            for prefix in cleanup_prefixes:
                if summary.startswith(prefix):
                    summary = summary.split("\n", 1)[-1].strip()

            # =========================
            # FORMAT COLLECTED DATA
            # =========================

            formatted_items = []

            for key, value in cleaned_data.items():

                if value in [None, "", [], {}]:
                    continue

                # Convert snake_case to readable labels
                label = key.replace("_", " ").title()

                # Handle lists
                if isinstance(value, list):
                    value = ", ".join(str(v) for v in value)

                # Handle nested dicts
                elif isinstance(value, dict):
                    value = ", ".join(
                        f"{k}: {v}" for k, v in value.items()
                    )

                formatted_items.append(f"{label}: {value}")

            collected_info = "\n".join(formatted_items)

            # =========================
            # FINAL RESPONSE
            # =========================

            final_response = (
                f"{summary}\n\n"
                f"Collected Information:\n"
                f"{collected_info}"
            )

            return final_response

        except Exception:
            logger.exception("Summary generation failed")
            raise

    async def _ai_extract(
        self,
        user_message: str,
        field_name: str,
        field_type: str,
        validation: Optional[Dict[str, Any]] = None
    ) -> Optional[Any]:
        """
        AI-assisted structured extraction with validation-safe handling.
        """

        import json
        import re

        validation = validation or {}

        try:

            # =========================
            # NORMALIZE INPUT
            # =========================

            raw_message = str(user_message or "").strip()

            if not raw_message:
                return None

            logger.info(
                "AI extraction started | field=%s | type=%s | message=%s",
                field_name,
                field_type,
                raw_message
            )

            # =========================
            # FAST REGEX EXTRACTION
            # =========================

            if field_type == "email":

                match = re.search(
                    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
                    raw_message
                )

                if match:
                    return match.group(0)

            elif field_type == "phone":

                digits = re.sub(r"\D", "", raw_message)

                if len(digits) >= 10:
                    return digits

            elif field_type == "number":
                # Prevent extracting numbers from natural language
                # like food orders, descriptions, sentences, etc.
                if re.search(r"[a-zA-Z]", raw_message):

                    logger.info(
                        "Skipping numeric extraction due to mixed text | message=%s",
                        raw_message
                    )

                    return None

                cleaned = raw_message.replace(",", "").strip()

                if re.fullmatch(r"-?\d+(\.\d+)?", cleaned):

                    try:
                        return float(cleaned)

                    except ValueError:
                        logger.warning(
                            "Failed numeric conversion | value=%s",
                            cleaned
                        )
                        return None

                return None

            # =========================
            # TEXT FIELDS
            # =========================

            if field_type in [
                "text",
                "textarea",
                "message",
                "description",
                "notes",
                "order"
            ]:
                return raw_message

            # =========================
            # AI FALLBACK
            # =========================

            from app.services.ai.groq_provider import GroqProvider
            from app.services.ai.base_provider import ChatMessage

            system_prompt = f"""
    You are a strict structured data extraction engine.

    Your task:
    Extract the value for the field: "{field_name}"

    Field Type:
    {field_type}

    Validation Rules:
    {json.dumps(validation, indent=2)}

    STRICT RULES:
    1. Return ONLY the extracted value
    2. Never explain anything
    3. Never add labels
    4. Never return sentences unless field type is text
    5. If value does not exist return exactly: NOT_FOUND
    6. Preserve original formatting when possible
    7. Do not guess or hallucinate values
    8. For text/order/message fields return the FULL relevant text
    9. For number fields return ONLY a valid numeric value
    """

            messages = [
                ChatMessage(
                    role="system",
                    content=system_prompt
                ),
                ChatMessage(
                    role="user",
                    content=raw_message
                )
            ]

            provider = GroqProvider()

            response = await provider.chat(
                model=self.model,
                messages=messages,
                temperature=0.0,
                max_tokens=80
            )

            if not response or not getattr(response, "content", None):
                logger.warning("AI extraction returned empty response")
                return None

            extracted = response.content.strip()

            logger.info(
                "AI extracted value | field=%s | extracted=%s",
                field_name,
                extracted
            )

            # =========================
            # EMPTY / NOT FOUND
            # =========================

            if (
                not extracted
                or extracted.upper() == "NOT_FOUND"
            ):
                return None

            # =========================
            # NORMALIZATION
            # =========================

            extracted = extracted.strip()

            # Remove accidental quotes
            extracted = extracted.strip('"').strip("'")

            # =========================
            # TYPE CONVERSION
            # =========================

            if field_type == "number":

                try:
                    return float(extracted)
                except ValueError:
                    logger.warning(
                        "Invalid numeric extraction: %s",
                        extracted
                    )
                    return None

            if field_type == "phone":
                return re.sub(r"\D", "", extracted)

            return extracted

        except Exception as e:
            logger.exception(
                "AI extraction failed | field=%s | error=%s",
                field_name,
                str(e)
            )
            return None