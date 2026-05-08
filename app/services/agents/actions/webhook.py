"""
Webhook Action
"""

from typing import Dict, Any
import httpx
from app.services.agents.actions import ActionRegistry
import logging

logger = logging.getLogger(__name__)


@ActionRegistry.register("webhook")
async def call_webhook(session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Call external webhook
    
    Config:
        url: Webhook URL
        method: HTTP method (POST, GET, PUT)
        headers: Custom headers
        body: Request body (can use templates)
        
    Example:
    {
        "url": "https://api.mycrm.com/leads",
        "method": "POST",
        "headers": {"Authorization": "Bearer xyz"},
        "body": {
            "name": "{{customer_name}}",
            "email": "{{email}}"
        }
    }
    """
    url = config.get("url")
    method = config.get("method", "POST").upper()
    headers = config.get("headers", {})
    body_template = config.get("body", {})
    
    # Template substitution in body
    def replace_in_dict(obj, data):
        if isinstance(obj, dict):
            return {k: replace_in_dict(v, data) for k, v in obj.items()}
        elif isinstance(obj, str):
            for key, value in data.items():
                obj = obj.replace(f"{{{{{key}}}}}", str(value))
            return obj
        return obj
    
    body = replace_in_dict(body_template, session_data)
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        if method == "POST":
            response = await client.post(url, json=body, headers=headers)
        elif method == "GET":
            response = await client.get(url, headers=headers)
        elif method == "PUT":
            response = await client.put(url, json=body, headers=headers)
        else:
            raise ValueError(f"Unsupported HTTP method: {method}")
        
        return {
            "success": response.status_code < 400,
            "status_code": response.status_code,
            "response": response.json() if response.headers.get("content-type") == "application/json" else response.text
        }