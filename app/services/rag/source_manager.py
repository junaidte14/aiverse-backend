"""
RAG Source Manager - Unified interface for all source types
Optimized for pgvector JSONB and Versana ecosystem synchronization
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import delete as sql_delete
from datetime import datetime, timedelta

from app.db.models.rag_source import (
    RAGSource,
    SourceType,
    SyncStatus,
)
from app.schemas.rag_source import GitHubSourceCreate
from app.db.models.user import User
from app.services.rag.vector_store import VectorStoreService
from app.services.rag.github_integration import GitHubRAGIntegration


class RAGSourceManager:
    """
    Manage RAG sources and synchronization.
    Orchestrates metadata-aware indexing for the Versana codebase.
    """

    def __init__(self, db: AsyncSession, user: User):
        """
        Initialize source manager with the current user context.
        """
        self.db = db
        self.user = user
        self.vector_store = VectorStoreService()
        self.github_integration = GitHubRAGIntegration()

    async def initialize_infrastructure(self):
        """
        Ensure pgvector extension and HNSW indexes are ready before sync.
        """
        await self.vector_store.initialize(self.db)

    async def list_sources(
        self, collection_name: Optional[str] = None
    ) -> List[RAGSource]:
        """
        List all RAG sources for the current user, optionally filtered by collection.
        """
        query = select(RAGSource).where(RAGSource.user_id == self.user.id)

        if collection_name:
            query = query.where(RAGSource.collection_name == collection_name)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def add_github_source(self, data: GitHubSourceCreate):
        """Add GitHub source and trigger initial sync."""
        # Validate repo first
        repo_info = self.github_integration.get_repo_info(data.repo_url)

        new_source = RAGSource(
            user_id=self.user.id,
            source_type=SourceType.GITHUB,
            source_identifier=data.repo_url,
            display_name=data.display_name or repo_info.get("full_name"),
            collection_name=data.collection_name,
            auto_sync=data.auto_sync,
            sync_interval_hours=data.sync_interval_hours,
            config={
                "branch": data.branch or repo_info.get("default_branch"),
                "file_extensions": data.file_extensions or [],
            },
            last_commit_sha=repo_info.get("last_commit_sha"),
        )

        self.db.add(new_source)
        await self.db.commit()
        await self.db.refresh(new_source)

        # Trigger initial sync immediately
        try:
            await self.sync_source(new_source.id)
        except Exception as e:
            # If sync fails, update the source status but don't delete it
            new_source.last_sync_status = SyncStatus.FAILED
            new_source.last_sync_error = str(e)[:1000]
            await self.db.commit()
            # Re-raise to let the API endpoint handle it
            raise

        return new_source

    async def sync_source(self, source_id: int) -> Dict[str, Any]:
        """
        Synchronize source and update vector store embeddings.
        """
        # Ensure the underlying database is ready
        await self.initialize_infrastructure()

        result = await self.db.execute(
            select(RAGSource).where(RAGSource.id == source_id)
        )
        source = result.scalar_one_or_none()

        if not source:
            raise ValueError(f"Source {source_id} not found")

        # Verify user owns this source
        if source.user_id != self.user.id:
            raise ValueError(f"Unauthorized access to source {source_id}")

        source.last_sync_status = SyncStatus.IN_PROGRESS
        await self.db.commit()

        try:
            if source.source_type == SourceType.GITHUB:
                results = await self._sync_github(source)
            else:
                raise ValueError(f"Unsupported source type: {source.source_type}")

            # Update source telemetry
            source.last_sync_status = SyncStatus.COMPLETED
            source.last_sync_at = datetime.utcnow()
            source.last_sync_error = None
            source.total_files = results["files_processed"]
            source.total_chunks = results["chunks_created"]

            if "commit_sha" in results:
                source.last_commit_sha = results["commit_sha"]

            await self.db.commit()
            return results

        except Exception as e:
            source.last_sync_status = SyncStatus.FAILED
            source.last_sync_error = self.safe_error_message(e)
            await self.db.commit()
            raise

    @staticmethod
    def safe_error_message(e: Exception, max_length: int = 1000) -> str:
        """Safely truncate error messages for database storage."""
        msg = str(e)
        return msg[:max_length]

    async def _sync_github(self, source: RAGSource) -> Dict[str, Any]:
        """
        Perform GitHub sync and feed data to the vector store.
        """
        config = source.config or {}

        try:
            # Before adding new documents, delete old ones from this source
            await self._delete_source_documents(source)
            print(f"✅ Deleted old documents for source {source.id}")

            # Process repository for chunking
            print(f"📥 Cloning/updating repository: {source.source_identifier}")
            repo_path, documents = self.github_integration.process_repository(
                repo_url=source.source_identifier,
                branch=config.get("branch"),
                file_extensions=config.get("file_extensions"),
                metadata={
                    "source_id": source.id,
                    "repository": source.display_name,
                    "ecosystem": "versana",
                    "user_id": self.user.id,
                },
            )
            print(f"✅ Processed {len(documents)} chunks from repository")

            # Batch ingestion into pgvector
            if documents:
                print(f"💾 Storing {len(documents)} chunks in vector store...")
                await self.vector_store.add_documents(
                    collection_name=source.collection_name,
                    documents=[doc["text"] for doc in documents],
                    metadatas=[doc["metadata"] for doc in documents],
                    ids=[doc["id"] for doc in documents],
                    db_session=self.db,
                )
                print(f"✅ Successfully stored embeddings")
            else:
                print(f"⚠️  No documents to store")

            commit_sha = self.github_integration.get_last_commit_sha(repo_path)

            return {
                "files_processed": len(
                    set(doc["metadata"]["source"] for doc in documents)
                ),
                "chunks_created": len(documents),
                "commit_sha": commit_sha,
            }
        except Exception as e:
            print(f"❌ Sync error: {str(e)}")
            import traceback

            traceback.print_exc()
            raise

    async def _delete_source_documents(self, source: RAGSource) -> None:
        """
        Delete all vector embeddings associated with a specific source.
        This is called before re-syncing to ensure fresh data.
        """
        from sqlalchemy import delete
        from app.services.rag.pgvector_store import DocumentEmbedding

        stmt = delete(DocumentEmbedding).where(
            DocumentEmbedding.collection_name == source.collection_name,
            DocumentEmbedding.metadata_.contains({"source_id": source.id}),
        )
        await self.db.execute(stmt)
        await self.db.commit()

    async def delete_source(self, source_id: int) -> None:
        """
        Delete source record and all associated embeddings.
        """
        result = await self.db.execute(
            select(RAGSource).where(
                RAGSource.id == source_id, RAGSource.user_id == self.user.id
            )
        )
        source = result.scalar_one_or_none()

        if not source:
            raise ValueError(f"Source {source_id} not found")

        # Delete all vector embeddings for this source
        await self._delete_source_documents(source)

        # Delete the source record
        await self.db.delete(source)
        await self.db.commit()

    async def get_sources_needing_sync(self) -> List[RAGSource]:
        """
        Get all sources that have auto_sync enabled and are due for sync.
        This can be called by a background job.
        """
        query = select(RAGSource).where(
            RAGSource.user_id == self.user.id,
            RAGSource.auto_sync == True,
        )

        result = await self.db.execute(query)
        all_sources = result.scalars().all()

        # Filter sources that need syncing
        sources_to_sync = []
        for source in all_sources:
            if self._should_sync(source):
                sources_to_sync.append(source)

        return sources_to_sync

    def _should_sync(self, source: RAGSource) -> bool:
        """
        Determine if a source should be synced based on interval and last sync time.
        """
        if not source.last_sync_at:
            return True  # Never synced before

        sync_interval = timedelta(hours=source.sync_interval_hours)
        time_since_sync = datetime.utcnow() - source.last_sync_at

        return time_since_sync >= sync_interval
