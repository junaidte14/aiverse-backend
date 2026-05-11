"""
Enhanced RAG API with Server-Sent Events (SSE) for Real-Time Progress
Production-ready with proper async session handling
"""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, AsyncGenerator
from pydantic import BaseModel
import os
import shutil
import uuid
import json
import asyncio
from pathlib import Path

from app.core.auth_dependencies import get_current_active_user, get_db
from app.db.models.user import User
from app.services.rag.rag_service import RAGService, progress_tracker
from app.services.conversation_service import ConversationService
from app.services.rag.source_manager import RAGSourceManager
from app.schemas.rag_source import RAGSourceResponse
from app.db.session import async_session_maker  # Import your session factory

router = APIRouter(prefix="/rag", tags=["rag"])

# ==================== SCHEMAS ====================


class RAGQueryRequest(BaseModel):
    """RAG query request"""

    question: str
    collection_name: str = "default"
    conversation_id: int | None = None
    provider: str = "groq"
    model: str = "llama-3.3-70b-versatile"
    n_context_docs: int = 5
    include_sources: bool = True
    temperature: float = 0.7
    max_tokens: int = 1000


class RAGQueryResponse(BaseModel):
    """RAG query response"""

    answer: str
    context_used: bool
    conversation_id: Optional[int] = None
    sources: Optional[List[dict]] = None
    tokens_used: Optional[int] = None
    cost: Optional[float] = None


class IngestDirectoryRequest(BaseModel):
    """Ingest directory request"""

    directory_path: str
    collection_name: str = "default"
    file_extensions: Optional[List[str]] = None
    exclude_patterns: Optional[List[str]] = None
    metadata: Optional[dict] = None


class CollectionStats(BaseModel):
    """Collection statistics"""

    collection_name: str
    document_count: int
    status: str


class GitHubSourceCreate(BaseModel):
    """Create GitHub source schema"""

    repo_url: str
    collection_name: str
    display_name: Optional[str] = None
    branch: Optional[str] = None
    file_extensions: Optional[List[str]] = None
    auto_sync: bool = False
    sync_interval_hours: int = 24


class RAGSourceUpdate(BaseModel):
    """Update RAG source schema"""

    display_name: Optional[str] = None
    auto_sync: Optional[bool] = None
    sync_interval_hours: Optional[int] = None
    config: Optional[dict] = None


class SyncResult(BaseModel):
    """Sync result schema"""

    source_id: int
    operation_id: str
    status: str
    files_processed: Optional[int] = None
    chunks_created: Optional[int] = None
    commit_sha: Optional[str] = None
    error: Optional[str] = None


class SyncInitResponse(BaseModel):
    """Initial sync response"""

    operation_id: str
    source_id: int
    message: str


# ==================== HELPER FUNCTIONS ====================


async def run_sync_operation(source_id: int, user: User, operation_id: str):
    """
    Background task for syncing with dedicated DB session.
    """
    async with async_session_maker() as db:
        try:
            manager = RAGSourceManager(db, user)
            await manager.sync_source_with_progress(
                source_id=source_id, operation_id=operation_id, db_session=db
            )
            print(f"✅ Sync completed for source {source_id}, operation {operation_id}")

        except Exception as e:
            print(f"❌ Sync failed for source {source_id}: {str(e)}")
            import traceback

            traceback.print_exc()


async def progress_event_generator(operation_id: str) -> AsyncGenerator[str, None]:
    """
    SSE generator that streams progress updates to the client.
    """
    last_step = -1

    # Send initial connection message
    yield f"data: {json.dumps({'type': 'connected', 'operation_id': operation_id})}\n\n"

    while True:
        operation = await progress_tracker.get_operation(operation_id)

        if not operation:
            # Operation not found yet, wait
            await asyncio.sleep(0.5)
            continue

        # Send new messages
        if operation["messages"]:
            for msg in operation["messages"]:
                if operation["messages"].index(msg) > last_step:
                    event_data = {
                        "type": "progress",
                        "operation_id": operation_id,
                        "step": operation["current_step"],
                        "total_steps": operation["total_steps"],
                        "message": msg["message"],
                        "data": msg.get("data", {}),
                        "timestamp": msg["timestamp"],
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
                    last_step = operation["messages"].index(msg)
        else:
            # SEND HEARTBEAT: Keep the connection active during slow tasks
            # SSE comments start with a colon and are ignored by the client
            yield ": heartbeat\n\n"

        # Check if operation is complete
        if operation["status"] in ["completed", "failed"]:
            final_event = {
                "type": "complete" if operation["status"] == "completed" else "error",
                "operation_id": operation_id,
                "status": operation["status"],
                "error": operation.get("error"),
                "completed_at": operation.get("completed_at"),
            }
            yield f"data: {json.dumps(final_event)}\n\n"

            # Schedule cleanup
            asyncio.create_task(progress_tracker.cleanup_operation(operation_id))
            break

        # Wait before next check
        await asyncio.sleep(1.0)


# ==================== ENDPOINTS ====================


@router.post("/query", response_model=RAGQueryResponse)
async def query_rag(
    request: RAGQueryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    
    from app.services.ai.base_provider import ChatMessage

    """Execute RAG query with context retrieval and LLM generation."""
    rag_service = RAGService(
        db=db, user=current_user, collection_name=request.collection_name
    )
    conv_service = ConversationService(db)

    # 1. CONVERSATION SETUP
    if not request.conversation_id:
        conv = await conv_service.create_conversation(
            user_id=current_user.id,
            title=request.question[:50],
            model_name=f"RAG: {request.model}",
        )
        conversation_id = conv.id
    else:
        conversation_id = request.conversation_id

    # 2. SAVE USER MESSAGE
    await conv_service.add_message(
        conversation_id=conversation_id,
        role="user",
        content=request.question,
    )

    db_messages = await conv_service.get_conversation_messages(conversation_id, limit=10)
    # Convert DB models to ChatMessage objects compatible with your AI service
    # (Filter out the message we just saved in Step 2 to avoid duplication)
    history = [
        ChatMessage(role=m.role, content=m.content) 
        for m in db_messages if m.role in ["user", "assistant"]
    ]

    # 3. EXECUTE RAG QUERY
    result = await rag_service.query(
        question=request.question,
        collection_override=request.collection_name,
        history=history,
        provider=request.provider,
        model=request.model,
        n_context_docs=request.n_context_docs,
        include_sources=request.include_sources,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )

    # 4. SAVE ASSISTANT RESPONSE
    await conv_service.add_message(
        conversation_id=conversation_id,
        role="assistant",
        content=result["answer"],
        metadata={"sources": result.get("sources", [])},
    )

    result["conversation_id"] = conversation_id
    return result


@router.post("/ingest/file")
async def ingest_file(
    file: UploadFile = File(...),
    collection_name: str = "default",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Upload and ingest a single file into the vector store"""
    upload_dir = Path("./data/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)

    file_path = upload_dir / file.filename

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        rag_service = RAGService(
            db=db, user=current_user, collection_name=collection_name
        )

        chunks_created = await rag_service.ingest_file(str(file_path))

        return {
            "message": "File ingested successfully",
            "filename": file.filename,
            "collection_name": collection_name,
            "chunks_created": chunks_created,
        }

    finally:
        if file_path.exists():
            os.remove(file_path)


@router.post("/ingest/directory")
async def ingest_directory(
    request: IngestDirectoryRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Ingest entire directory into vector store (background task)"""
    if not os.path.exists(request.directory_path):
        raise HTTPException(status_code=404, detail="Directory not found")

    async def ingest_task():
        rag_service = RAGService(
            db=db, user=current_user, collection_name=request.collection_name
        )

        await rag_service.ingest_directory(
            directory=request.directory_path,
            file_extensions=request.file_extensions,
            exclude_patterns=request.exclude_patterns,
            metadata=request.metadata,
        )

    background_tasks.add_task(ingest_task)

    return {
        "message": "Directory ingestion started in background",
        "directory": request.directory_path,
        "collection_name": request.collection_name,
    }


@router.get("/collections", response_model=List[str])
async def list_collections(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all available RAG collections"""
    rag_service = RAGService(db=db, user=current_user)
    collections = await rag_service.vector_store.list_collections(db_session=db)
    return collections


@router.get("/collections/{collection_name}/stats", response_model=CollectionStats)
async def get_collection_stats(
    collection_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get statistics about a collection"""
    rag_service = RAGService(db=db, user=current_user, collection_name=collection_name)

    count = await rag_service.vector_store.get_collection_count(
        name=collection_name, db_session=db
    )

    return {
        "collection_name": collection_name,
        "document_count": count,
        "status": "active" if count > 0 else "empty",
    }


@router.delete("/collections/{collection_name}")
async def delete_collection(
    collection_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Delete a collection and all its documents"""
    rag_service = RAGService(db=db, user=current_user, collection_name=collection_name)

    await rag_service.vector_store.delete_collection(
        name=collection_name, db_session=db
    )

    return {"message": f"Collection '{collection_name}' deleted successfully"}


@router.post("/search")
async def search_documents(
    query: str,
    collection_name: str = "default",
    n_results: int = 5,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Search for relevant documents without generating an answer"""
    rag_service = RAGService(db=db, user=current_user, collection_name=collection_name)

    results = await rag_service.vector_store.search(
        collection_name=collection_name,
        query=query,
        n_results=n_results,
        db_session=db,
    )

    formatted_results = []
    if results.get("documents") and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            formatted_results.append(
                {
                    "text": doc,
                    "metadata": (
                        results["metadatas"][0][i] if results.get("metadatas") else {}
                    ),
                    "distance": (
                        results["distances"][0][i] if results.get("distances") else None
                    ),
                }
            )

    return {
        "query": query,
        "results": formatted_results,
        "count": len(formatted_results),
    }


@router.post("/sources/github", response_model=RAGSourceResponse)
async def add_github_source(
    source_data: GitHubSourceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Add a new GitHub source (does not trigger sync)"""
    manager = RAGSourceManager(db, current_user)
    try:
        source = await manager.add_github_source(source_data)
        await db.refresh(source)
        return source
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Source creation failed: {str(e)}")


@router.get("/sources", response_model=List[RAGSourceResponse])
async def list_sources(
    collection_name: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all RAG sources for the current user"""
    manager = RAGSourceManager(db, current_user)
    sources = await manager.list_sources(collection_name)
    return sources


@router.get("/sources/{source_id}", response_model=RAGSourceResponse)
async def get_source(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get details of a specific source"""
    from sqlalchemy.future import select
    from app.db.models.rag_source import RAGSource

    result = await db.execute(
        select(RAGSource).where(
            RAGSource.id == source_id, RAGSource.user_id == current_user.id
        )
    )
    source = result.scalar_one_or_none()

    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    return source


@router.put("/sources/{source_id}", response_model=RAGSourceResponse)
async def update_source(
    source_id: int,
    update_data: RAGSourceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Update source configuration"""
    from sqlalchemy.future import select
    from app.db.models.rag_source import RAGSource

    result = await db.execute(
        select(RAGSource).where(
            RAGSource.id == source_id, RAGSource.user_id == current_user.id
        )
    )
    source = result.scalar_one_or_none()

    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    update_dict = update_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(source, field, value)

    await db.commit()
    await db.refresh(source)

    return source


@router.post("/sources/{source_id}/sync", response_model=SyncInitResponse)
async def sync_source(
    source_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Initiate source sync and return operation ID for progress tracking.
    Client should then connect to /rag/sources/{source_id}/sync/progress/{operation_id}
    """
    from app.db.models.rag_source import RAGSource
    from sqlalchemy.future import select

    # Verify source exists
    result = await db.execute(
        select(RAGSource).where(
            RAGSource.id == source_id, RAGSource.user_id == current_user.id
        )
    )
    source = result.scalar_one_or_none()

    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    # Generate operation ID
    operation_id = str(uuid.uuid4())

    # Initialize progress tracker
    await progress_tracker.start_operation(
        operation_id=operation_id,
        total_steps=100,  # We'll use percentage-based progress
        description=f"Syncing source: {source.display_name}",
    )

    # Start background sync
    background_tasks.add_task(run_sync_operation, source_id, current_user, operation_id)

    return SyncInitResponse(
        operation_id=operation_id,
        source_id=source_id,
        message="Sync started. Connect to SSE endpoint for progress updates.",
    )


@router.get("/sources/{source_id}/sync/progress/{operation_id}")
async def get_sync_progress(
    source_id: int,
    operation_id: str,
    current_user: User = Depends(get_current_active_user),
):
    """
    Server-Sent Events (SSE) endpoint for real-time sync progress.
    Streams progress updates to the client.
    """
    return StreamingResponse(
        progress_event_generator(operation_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
            "Connection": "keep-alive",
        },
    )


@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Delete a RAG source and all associated embeddings"""
    manager = RAGSourceManager(db, current_user)

    try:
        await manager.delete_source(source_id)
        return {"message": "Source deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/operations/{operation_id}/status")
async def get_operation_status(
    operation_id: str,
    current_user: User = Depends(get_current_active_user),
):
    """Get current status of an operation (polling alternative to SSE)"""
    operation = await progress_tracker.get_operation(operation_id)

    if not operation:
        raise HTTPException(status_code=404, detail="Operation not found")

    return operation
