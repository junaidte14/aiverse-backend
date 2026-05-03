"""
RAG API endpoints
"""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from pydantic import BaseModel
import os
import shutil
from pathlib import Path

from app.core.auth_dependencies import get_current_active_user, get_db
from app.db.models.user import User
from app.services.rag.rag_service import RAGService
from app.services.conversation_service import ConversationService

from app.services.rag.source_manager import RAGSourceManager
from app.schemas.rag_source import RAGSourceResponse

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
    status: str
    files_processed: Optional[int] = None
    chunks_created: Optional[int] = None
    commit_sha: Optional[str] = None
    error: Optional[str] = None


# ==================== ENDPOINTS ====================


@router.post("/query", response_model=RAGQueryResponse)
async def query_rag(
    request: RAGQueryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Execute RAG query with context retrieval and LLM generation.
    """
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

    # 3. EXECUTE RAG QUERY
    result = await rag_service.query(
        question=request.question,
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

    # Ensure the conversation ID is returned to the frontend
    result["conversation_id"] = conversation_id

    return result


@router.post("/ingest/file")
async def ingest_file(
    file: UploadFile = File(...),
    collection_name: str = "default",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Upload and ingest a single file into the vector store
    """
    # Save uploaded file temporarily
    upload_dir = Path("./data/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)

    file_path = upload_dir / file.filename

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Ingest file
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
        # Clean up uploaded file
        if file_path.exists():
            os.remove(file_path)


@router.post("/ingest/directory")
async def ingest_directory(
    request: IngestDirectoryRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Ingest entire directory into vector store

    This can be a long-running operation, so it runs in the background.
    """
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
    """
    Search for relevant documents without generating an answer

    Useful for debugging or seeing what context would be retrieved
    """
    rag_service = RAGService(db=db, user=current_user, collection_name=collection_name)

    results = await rag_service.vector_store.search(
        collection_name=collection_name,
        query=query,
        n_results=n_results,
        db_session=db,
    )

    # Format results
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
    manager = RAGSourceManager(db, current_user)
    try:
        # FIX: Pass the Pydantic model to the manager method
        source = await manager.add_github_source(source_data)

        # FIX: Refresh to ensure the JSONB 'config' and timestamps are loaded[cite: 18]
        await db.refresh(source)

        # FastAPI will now successfully validate using RAGSourceResponse[cite: 11]
        return source
    except Exception as e:
        # Catching both Metadata errors and DB errors[cite: 11]
        raise HTTPException(status_code=400, detail=f"Source creation failed: {str(e)}")


@router.get("/sources", response_model=List[RAGSourceResponse])
async def list_sources(
    collection_name: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    List all RAG sources for the current user

    Optionally filter by collection name
    """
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

    # Update fields
    update_dict = update_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(source, field, value)

    await db.commit()
    await db.refresh(source)

    return source


from app.db.session import AsyncSession  # Import your session factory


async def run_background_sync(source_id: int, user: User):
    """
    Creates a dedicated DB session for the long-running sync process.
    """
    async with AsyncSession() as db:
        try:
            # Re-initialize the manager with the NEW background session
            manager = RAGSourceManager(db, user)
            await manager.sync_source(source_id)
            print(f"✅ Background sync completed for source {source_id}")
        except Exception as e:
            print(f"❌ Background sync failed for source {source_id}: {str(e)}")
            # Optional: Update DB status to 'error' here


@router.post("/sources/{source_id}/sync", response_model=SyncResult)
async def sync_source(
    source_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Verify source exists using the current request's session
    from app.db.models.rag_source import RAGSource
    from sqlalchemy.future import select

    result = await db.execute(
        select(RAGSource).where(
            RAGSource.id == source_id, RAGSource.user_id == current_user.id
        )
    )
    source = result.scalar_one_or_none()

    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    # Start the background task
    # Note: We do NOT pass 'manager' here because it's tied to the request's 'db'
    background_tasks.add_task(run_background_sync, source_id, current_user)

    return SyncResult(
        source_id=source_id,
        status="processing",
        files_processed=0,
        chunks_created=0,
        commit_sha=source.last_commit if source else None,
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
