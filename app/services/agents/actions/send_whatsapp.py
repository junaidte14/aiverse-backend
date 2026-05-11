"""
Send WhatsApp Action
"""

from typing import Dict, Any
import httpx
from app.services.agents.actions import ActionRegistry
import logging

logger = logging.getLogger(__name__)


@ActionRegistry.register("send_whatsapp")
async def send_whatsapp(session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send WhatsApp message via Twilio
    
    Config:
        to: Phone number (with country code)
        message: Message template
        
    Example:
    {
        "to": "{{phone}}",
        "message": "Hi {{customer_name}}, your order has been confirmed!"
    }
    """
    import os
    
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_number = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")
    
    if not account_sid or not auth_token:
        logger.warning("Twilio credentials not set, simulating WhatsApp send")
        return {"simulated": True}
    
    # Template substitution
    def replace_template(text: str, data: Dict[str, Any]) -> str:
        for key, value in data.items():
            text = text.replace(f"{{{{{key}}}}}", str(value))
        return text
    
    to_number = replace_template(config.get("to", ""), session_data)
    message = replace_template(config.get("message", ""), session_data)
    
    # Ensure WhatsApp format
    if not to_number.startswith("whatsapp:"):
        to_number = f"whatsapp:{to_number}"
    
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            auth=(account_sid, auth_token),
            data={
                "From": from_number,
                "To": to_number,
                "Body": message
            }
        )
        
        if response.status_code == 201:
            return {"sent": True, "provider": "twilio", "response": response.json()}
        else:
            raise Exception(f"Twilio API error: {response.text}")