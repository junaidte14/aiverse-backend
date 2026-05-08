from typing import Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.services.agents.actions import ActionRegistry
import logging

logger = logging.getLogger(__name__)

@ActionRegistry.register("save_to_db")
async def save_to_database(session_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Save collected data to database table using SQLAlchemy AsyncSession.
    
    Config:
        table: Table name
        mapping: Dict mapping session_data keys to table columns
        
    Example config:
    {
        "table": "orders",
        "mapping": {
            "customer_name": "name",
            "email": "email",
            "items": "order_items"
        }
    }
    """
    table = config.get("table")
    mapping = config.get("mapping", {})
    
    # 1. Validation
    if not table:
        raise ValueError("Table name is required")
    
    # Extract the database session from session_data
    # This assumes your orchestrator injects the DB session into the action call
    db_session: AsyncSession = session_data.get("db_session")
    if not db_session:
        raise RuntimeError("No database session found in action context")

    # 2. Data Preparation
    insert_data = {}
    for session_key, db_column in mapping.items():
        if session_key in session_data:
            insert_data[db_column] = session_data[session_key]
    
    if not insert_data:
        logger.warning(f"Save to DB skipped: No data found for mapping in table {table}")
        return {"status": "skipped", "reason": "no_data"}

    # 3. SQL Construction
    # We use SQLAlchemy's text() and bind parameters to prevent SQL Injection
    columns = ", ".join(insert_data.keys())
    placeholders = ", ".join([f":{key}" for key in insert_data.keys()])
    
    # Note: Ensure the table name is validated or comes from a trusted config 
    # as table names cannot be parameterized in standard SQL.
    sql_query = text(f"INSERT INTO {table} ({columns}) VALUES ({placeholders}) RETURNING id")

    try:
        # 4. Execution
        result = await db_session.execute(sql_query, insert_data)
        record_id = result.scalar_one_or_none()
        
        # We do not commit here if this action is part of a larger transaction; 
        # however, if it's a standalone action, the caller handles the commit.
        
        logger.info(f"Successfully inserted record into {table} with ID: {record_id}")

        return {
            "table": table,
            "inserted": insert_data,
            "record_id": record_id
        }

    except Exception as e:
        logger.error(f"Failed to insert into {table}: {str(e)}", exc_info=True)
        # Re-raise to let the agent/orchestrator handle the failure state
        raise