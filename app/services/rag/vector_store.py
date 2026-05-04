"""
Enhanced Vector Store with Progress Tracking
Optimized for async operations and real-time updates
"""

import asyncio
from typing import List, Dict, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.rag.pgvector_store import PgVectorStore
from app.services.rag.lightweight_embeddings import get_embedding_function


class VectorStoreService:
    def __init__(self):
        # Lazy-loaded embedding function
        self._embedding_function = None

    def _get_embeddings(self):
        """Lazily initialize embedding function only when needed."""
        if self._embedding_function is None:
            self._embedding_function = get_embedding_function()
        return self._embedding_function

    async def initialize(self, db_session: AsyncSession) -> None:
        """
        Ensures pgvector extension and tables exist.
        """
        store = PgVectorStore(db_session)
        await store.initialize()

    async def add_documents_with_progress(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        db_session: AsyncSession,
        operation_id: str,
    ) -> None:
        """
        Add documents with real-time progress tracking.
        Uses batching to provide incremental updates.
        """
        from app.services.rag.rag_service import progress_tracker

        embeddings = self._get_embeddings()
        store = PgVectorStore(db_session, embeddings)

        total_docs = len(documents)
        batch_size = 50  # Process in smaller batches for progress updates

        await progress_tracker.update_progress(
            operation_id,
            5,
            f"Generating embeddings for {total_docs} documents...",
            {"total": total_docs, "batch_size": batch_size},
        )

        # Process in batches
        for batch_start in range(0, total_docs, batch_size):
            batch_end = min(batch_start + batch_size, total_docs)
            batch_docs = documents[batch_start:batch_end]
            batch_metas = metadatas[batch_start:batch_end]
            batch_ids = ids[batch_start:batch_end]

            progress_percentage = int((batch_start / total_docs) * 100)

            await progress_tracker.update_progress(
                operation_id,
                5 + (batch_start // batch_size),
                f"Processing batch {batch_start // batch_size + 1}/{(total_docs + batch_size - 1) // batch_size} "
                f"({progress_percentage}% complete)",
                {
                    "batch_start": batch_start,
                    "batch_end": batch_end,
                    "total": total_docs,
                    "percentage": progress_percentage,
                },
            )

            # Add this batch to the database
            await store.add_documents(
                collection_name=collection_name,
                documents=batch_docs,
                metadatas=batch_metas,
                ids=batch_ids,
            )

            # Small delay to allow other operations
            await asyncio.sleep(0.1)

        await progress_tracker.update_progress(
            operation_id,
            100,
            f"Successfully stored all {total_docs} documents",
            {"total": total_docs, "status": "complete"},
        )

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        db_session: AsyncSession,
    ) -> None:
        """Add documents (legacy method without progress tracking)."""
        embeddings = self._get_embeddings()
        store = PgVectorStore(db_session, embeddings)

        await store.add_documents(
            collection_name=collection_name,
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )

    async def search(
        self,
        collection_name: str,
        query: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        db_session: Optional[AsyncSession] = None,
    ) -> Dict[str, Any]:
        """Search using cloud-based query encoding."""
        if not db_session:
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

        embeddings = self._get_embeddings()
        store = PgVectorStore(db_session, embeddings)

        return await store.search(
            collection_name=collection_name,
            query=query,
            n_results=n_results,
            where=where,
        )

    async def delete_collection(
        self, name: str, db_session: Optional[AsyncSession] = None
    ) -> None:
        """Delete a collection (no embeddings needed)."""
        if not db_session:
            return

        store = PgVectorStore(db_session)
        await store.delete_collection(name)

    async def list_collections(
        self, db_session: Optional[AsyncSession] = None
    ) -> List[str]:
        """List all collections (no embeddings needed)."""
        if not db_session:
            return []

        store = PgVectorStore(db_session)
        return await store.list_collections()

    async def get_collection_count(
        self, name: str, db_session: Optional[AsyncSession] = None
    ) -> int:
        """Get number of documents in a collection."""
        if not db_session:
            return 0

        store = PgVectorStore(db_session)
        return await store.get_collection_count(name)
