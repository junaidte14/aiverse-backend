"""
Save to Google Sheets Action
"""

from typing import Dict, Any
from app.services.agents.actions import ActionRegistry
import logging

logger = logging.getLogger(__name__)


@ActionRegistry.register("save_to_sheets")
async def save_to_google_sheets(session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Save data to Google Sheets
    
    Config:
        spreadsheet_id: Google Sheets ID
        sheet_name: Sheet name (tab)
        columns: List of column names
        
    Example:
    {
        "spreadsheet_id": "1abc...",
        "sheet_name": "Orders",
        "columns": ["Name", "Email", "Phone", "Items"]
    }
    """
    from googleapiclient.discovery import build
    from google.oauth2 import service_account
    import os
    
    credentials_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
    if not credentials_file:
        logger.warning("Google credentials not set, simulating Sheets save")
        return {"simulated": True}
    
    spreadsheet_id = config.get("spreadsheet_id")
    sheet_name = config.get("sheet_name", "Sheet1")
    columns = config.get("columns", [])
    
    # Build row data
    row_data = [session_data.get(col.lower().replace(" ", "_"), "") for col in columns]
    
    # Authenticate and append
    credentials = service_account.Credentials.from_service_account_file(
        credentials_file,
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    
    service = build('sheets', 'v4', credentials=credentials)
    
    body = {"values": [row_data]}
    result = service.spreadsheets().values().append(
        spreadsheetId=spreadsheet_id,
        range=f"{sheet_name}!A:Z",
        valueInputOption="RAW",
        body=body
    ).execute()
    
    return {
        "saved": True,
        "spreadsheet_id": spreadsheet_id,
        "updates": result.get("updates")
    }