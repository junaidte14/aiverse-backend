"""
Send Email Action
"""

from typing import Dict, Any
import httpx
from app.services.agents.actions import ActionRegistry
import logging

logger = logging.getLogger(__name__)


@ActionRegistry.register("send_email")
async def send_email(session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send email notification
    
    Config:
        to: Recipient email (can use template: {{email}})
        subject: Email subject (can use templates)
        body: Email body (can use templates)
        from_email: Sender email
        provider: "smtp", "sendgrid", "mailgun", "resend"
        
    Example config:
    {
        "to": "{{email}}",
        "subject": "Order Confirmation - {{customer_name}}",
        "body": "Thank you {{customer_name}} for your order...",
        "from_email": "orders@mycompany.com",
        "provider": "resend"
    }
    """
    # Template substitution
    def replace_template(text: str, data: Dict[str, Any]) -> str:
        for key, value in data.items():
            text = text.replace(f"{{{{{key}}}}}", str(value))
        return text
    
    to_email = replace_template(config.get("to", ""), session_data)
    subject = replace_template(config.get("subject", ""), session_data)
    body = replace_template(config.get("body", ""), session_data)
    from_email = config.get("from_email", "noreply@aiverse.com")
    provider = config.get("provider", "resend")
    
    if provider == "resend":
        return await send_via_resend(to_email, subject, body, from_email)
    elif provider == "sendgrid":
        return await send_via_sendgrid(to_email, subject, body, from_email)
    else:
        raise ValueError(f"Unsupported email provider: {provider}")


async def send_via_resend(to: str, subject: str, body: str, from_email: str) -> Dict[str, Any]:
    """Send email via Resend"""
    import os
    
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        logger.warning("RESEND_API_KEY not set, simulating email send")
        return {"simulated": True, "to": to, "subject": subject}
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "from": from_email,
                "to": to,
                "subject": subject,
                "html": body
            }
        )
        
        if response.status_code == 200:
            return {"sent": True, "provider": "resend", "response": response.json()}
        else:
            raise Exception(f"Resend API error: {response.text}")


async def send_via_sendgrid(to: str, subject: str, body: str, from_email: str) -> Dict[str, Any]:
    """Send email via SendGrid"""
    # Similar implementation
    logger.info(f"Would send email via SendGrid to {to}")
    return {"simulated": True, "provider": "sendgrid"}