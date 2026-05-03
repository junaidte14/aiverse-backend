"""
Vector Store Service using pgvector
"""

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
        NOTE: No embeddings needed here.
        """
        store = PgVectorStore(db_session)
        await store.initialize()

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        db_session: AsyncSession,
    ) -> None:
        """Add documents using cloud-generated embeddings."""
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
