"""
Vector Store Service using pgvector
Updated for 1536-dimension Cloud Embeddings
"""

from typing import List, Dict, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, select, delete, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import String, Text, DateTime
from pgvector.sqlalchemy import Vector
from datetime import datetime
import asyncio


class Base(DeclarativeBase):
    pass


class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    collection_name: Mapped[str] = mapped_column(String(255), index=True)
    document: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Vector] = mapped_column(Vector(1024), nullable=False)
    metadata_: Mapped[Dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class PgVectorStore:
    def __init__(self, db_session: AsyncSession, embedding_function=None):
        self.db = db_session
        self.embedding_function = embedding_function

    async def initialize(self):
        """Cleaned up initialization to avoid transaction conflicts."""
        await self.db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

        # Use run_sync on the bind directly to avoid session transaction issues
        conn = await self.db.connection()
        await conn.run_sync(Base.metadata.create_all)

        # Use text-based indexing for pgvector 0.5.0+ compatibility
        await self.db.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_embedding_hnsw ON document_embeddings USING hnsw (embedding vector_cosine_ops)"
            )
        )
        await self.db.commit()

    async def list_collections(self) -> List[str]:
        """Fetch distinct collection names from the database."""
        stmt = select(func.distinct(DocumentEmbedding.collection_name))
        result = await self.db.execute(stmt)
        return [row[0] for row in result.all()]

    async def delete_collection(self, collection_name: str) -> None:
        """Remove all embeddings associated with a collection."""
        stmt = delete(DocumentEmbedding).where(
            DocumentEmbedding.collection_name == collection_name
        )
        await self.db.execute(stmt)
        await self.db.commit()

    async def get_collection_count(self, collection_name: str) -> int:
        """Get the number of chunks in a specific collection."""
        stmt = (
            select(func.count())
            .select_from(DocumentEmbedding)
            .where(DocumentEmbedding.collection_name == collection_name)
        )
        result = await self.db.execute(stmt)
        return result.scalar() or 0

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
    ) -> None:
        if not self.embedding_function:
            raise RuntimeError("Embedding function not initialized")

        print(f"🔄 Generating embeddings for {len(documents)} documents...")
        try:
            # FIX: Run the heavy CPU encoding in a separate thread to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            embeddings = await loop.run_in_executor(
                None, self.embedding_function.encode, documents
            )
            print(f"✅ Generated {len(embeddings)} embeddings.")
        except Exception as e:
            print(f"❌ Embedding generation failed: {str(e)}")
            raise

        print(f"💾 Inserting {len(documents)} documents into database...")
        doc_objs = []
        for i in range(len(documents)):
            try:
                # Use the ORM Model instead of raw SQL text
                # pgvector-python handles the conversion from list/ndarray to vector automatically
                doc_obj = DocumentEmbedding(
                    id=ids[i],
                    collection_name=collection_name,
                    document=documents[i],
                    embedding=embeddings[i].tolist(),  # Convert numpy array to list
                    metadata_=metadatas[i],
                    created_at=datetime.utcnow(),
                )
                doc_objs.append(doc_obj)

                if (i + 1) % 100 == 0:
                    print(f"  📝 Processed {i + 1}/{len(documents)} documents")
            except Exception as e:
                print(f"❌ Failed to process document {i}: {str(e)}")
                raise

        self.db.add_all(doc_objs)
        await self.db.commit()
        print(f"✅ Successfully committed {len(documents)} documents to database")

    async def search(
        self,
        collection_name: str,
        query: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.embedding_function:
            raise RuntimeError("Embedding function not initialized")

        loop = asyncio.get_event_loop()
        query_embedding_raw = await loop.run_in_executor(
            None, self.embedding_function.encode_single, query
        )
        query_embedding = query_embedding_raw.tolist()

        stmt = select(
            DocumentEmbedding,
            DocumentEmbedding.embedding.cosine_distance(query_embedding).label(
                "distance"
            ),
        ).filter(DocumentEmbedding.collection_name == collection_name)

        if where:
            stmt = stmt.filter(DocumentEmbedding.metadata_.contains(where))

        stmt = stmt.order_by("distance").limit(n_results)
        result = await self.db.execute(stmt)
        rows = result.all()

        documents, metadatas, distances = [], [], []
        for doc_obj, distance in rows:
            documents.append(doc_obj.document)
            metadatas.append(doc_obj.metadata_)
            distances.append(float(distance))

        return {
            "documents": [documents],
            "metadatas": [metadatas],
            "distances": [distances],
        }
