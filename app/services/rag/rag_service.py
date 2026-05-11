"""
Enhanced RAG Service with Real-Time Progress Tracking
Production-ready with SSE support and proper async handling
"""

import uuid
import asyncio
from typing import List, Dict, Any, Optional, AsyncGenerator
from datetime import datetime
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.services.rag.vector_store import VectorStoreService
from app.services.rag.document_processor import DocumentProcessor
from app.services.ai.unified_service import UnifiedAIService
from app.services.ai.base_provider import ChatMessage
from app.services.rag.prompts import COLLECTION_PROMPTS

class ProgressTracker:
    """Thread-safe progress tracking for RAG operations"""

    def __init__(self):
        self._operations: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def start_operation(
        self, operation_id: str, total_steps: int, description: str
    ):
        """Initialize a new operation"""
        async with self._lock:
            self._operations[operation_id] = {
                "id": operation_id,
                "description": description,
                "total_steps": total_steps,
                "current_step": 0,
                "status": "running",
                "messages": [],
                "started_at": datetime.utcnow().isoformat(),
                "completed_at": None,
                "error": None,
            }

    async def update_progress(
        self,
        operation_id: str,
        step: int,
        message: str,
        data: Optional[Dict[str, Any]] = None,
    ):
        """Update operation progress"""
        async with self._lock:
            if operation_id in self._operations:
                op = self._operations[operation_id]
                op["current_step"] = step
                op["messages"].append(
                    {
                        "timestamp": datetime.utcnow().isoformat(),
                        "message": message,
                        "data": data or {},
                    }
                )

    async def complete_operation(
        self, operation_id: str, success: bool = True, error: str = None
    ):
        """Mark operation as complete"""
        async with self._lock:
            if operation_id in self._operations:
                op = self._operations[operation_id]
                op["status"] = "completed" if success else "failed"
                op["completed_at"] = datetime.utcnow().isoformat()
                if error:
                    op["error"] = error

    async def get_operation(self, operation_id: str) -> Optional[Dict[str, Any]]:
        """Get operation status"""
        async with self._lock:
            return self._operations.get(operation_id)

    async def cleanup_operation(self, operation_id: str, delay: int = 300):
        """Remove operation after delay (5 minutes default)"""
        await asyncio.sleep(delay)
        async with self._lock:
            self._operations.pop(operation_id, None)


# Global progress tracker instance
progress_tracker = ProgressTracker()

class RAGService:
    def __init__(self, db, user, collection_name="default"):
        self.db = db
        self.user = user
        self.collection_name = collection_name
        self.vector_store = VectorStoreService()
        self.processor = DocumentProcessor()
        self.ai_service = UnifiedAIService(db, user)
        self.prompts = COLLECTION_PROMPTS.get(collection_name, COLLECTION_PROMPTS["default"])

        # Initialize text splitter for direct text processing
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    async def process_and_store_document_with_progress(
        self,
        content: str,
        collection_name: str,
        metadata: Dict[str, Any],
        db_session,
        operation_id: str,
    ) -> bool:
        """
        Process and store document with real-time progress updates.
        """
        try:
            # Step 1: Text splitting
            await progress_tracker.update_progress(
                operation_id,
                1,
                f"Splitting document into chunks...",
                {"collection": collection_name},
            )

            chunks = self.text_splitter.split_text(content)

            await progress_tracker.update_progress(
                operation_id,
                2,
                f"Created {len(chunks)} chunks",
                {"chunk_count": len(chunks)},
            )

            # Step 2: Prepare for storage
            ids = [str(uuid.uuid4()) for _ in chunks]
            metadatas = [metadata.copy() for _ in chunks]

            # Step 3: Store with progress
            await progress_tracker.update_progress(
                operation_id,
                3,
                f"Storing {len(chunks)} chunks in vector database...",
                {"chunk_count": len(chunks)},
            )

            await self.vector_store.add_documents_with_progress(
                collection_name=collection_name,
                documents=chunks,
                metadatas=metadatas,
                ids=ids,
                db_session=db_session,
                operation_id=operation_id,
            )

            await progress_tracker.update_progress(
                operation_id,
                4,
                f"Successfully stored {len(chunks)} chunks",
                {"chunk_count": len(chunks), "status": "success"},
            )

            return True

        except Exception as e:
            await progress_tracker.update_progress(
                operation_id,
                -1,
                f"Error: {str(e)}",
                {"error": str(e), "status": "error"},
            )
            raise

    async def search_documents(
        self, query: str, n_results: int = 5, filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant documents

        Args:
            query: Search query
            n_results: Number of results
            filters: Metadata filters

        Returns:
            List of relevant documents with metadata
        """
        results = await self.vector_store.search(
            collection_name=self.collection_name,
            query=query,
            n_results=n_results,
            where=filters,
            db_session=self.db,
        )

        documents = []
        if results["documents"] and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                documents.append(
                    {
                        "content": doc,
                        "metadata": (
                            results["metadatas"][0][i] if results["metadatas"] else {}
                        ),
                        "distance": (
                            results["distances"][0][i] if results["distances"] else 0
                        ),
                    }
                )

        return documents

    async def _condense_question(
        self, question: str, history: List[ChatMessage], provider: str, model: str
    ) -> str:
        """Converts a follow-up question into a standalone search query."""
        if not history:
            return question

        history_text = "\n".join([f"{m.role}: {m.content}" for m in history[-5:]]) # Last 5 for context
        
        rewrite_prompt = f"""Given the following conversation and a follow-up question, 
        rephrase the follow-up into a standalone search query.
        
        HISTORY:
        {history_text}
        
        FOLLOW-UP: {question}
        
        Standalone query:"""

        try:
            response = await self.ai_service.chat(
                provider=provider,
                model=model,
                messages=[ChatMessage(role="user", content=rewrite_prompt)],
                temperature=0, # Keep it deterministic
                max_tokens=100,
            )
            return response.content.strip()
        except Exception:
            return question # Fallback to original if rewriting fails
        
    async def query(
        self,
        question: str,
        collection_override: str = None,
        history: List[ChatMessage] = [],
        provider: str = "groq",
        model: str = "llama-3.3-70b-versatile",
        n_context_docs: int = 5,
        include_sources: bool = True,
        temperature: float = 0.5,
        max_tokens: int = 1500,
    ) -> Dict[str, Any]:
        """
        Execute RAG query with improved structured prompting.
        """

        current_collection = collection_override or self.collection_name
        self.prompts = COLLECTION_PROMPTS.get(current_collection, COLLECTION_PROMPTS["default"])

        search_query = await self._condense_question(question, history, provider, model)

        # Retrieve relevant documents
        relevant_docs = await self.search_documents(search_query, n_results=n_context_docs)

        if not relevant_docs:
            return {
                "answer": "I couldn't find any relevant information in the knowledge base to answer your question.",
                "sources": [],
                "context_used": False,
            }

        context = self._build_context(relevant_docs)
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(question, context)

        # 3. Get LLM response
        messages = [
            ChatMessage(role="system", content=system_prompt),
            *history,
            ChatMessage(role="user", content=user_prompt),
        ]

        try:
            response = await self.ai_service.chat(
                provider=provider,
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            # 4. Format response
            result = {
                "answer": response.content,
                "context_used": True,
                "tokens_used": response.tokens_used,
                "cost": response.cost,
            }

            if include_sources:
                result["sources"] = self._format_sources(relevant_docs)

            return result

        except Exception as e:
            return {
                "answer": f"⚠️ Error generating response: {str(e)}",
                "context_used": False,
                "sources": [],
            }

    def _build_context(self, documents: List[Dict[str, Any]]) -> str:
        """Build context string from documents"""
        context_parts = []

        for i, doc in enumerate(documents, 1):
            source = doc["metadata"].get("source", "Unknown")
            content = doc["content"]

            context_parts.append(f"[Source {i}: {source}]\n{content}\n")

        return "\n".join(context_parts)

    def _build_system_prompt(self) -> str:
        return self.prompts["system"]

    def _build_user_prompt(self, question: str, context: str) -> str:
        """Structured user prompt to enforce context adherence"""
        header = self.prompts["user_header"]
        return f"""### {header}

### CONTEXT DOCUMENTS:
{context}

### USER QUESTION:
{question}

---
Please provide a detailed technical answer based ONLY on the context above. If you use information from a specific document, cite it as [index]."""

    def _format_sources(self, documents: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """Format sources for response"""
        sources = []

        for i, doc in enumerate(documents, 1):
            metadata = doc["metadata"]
            sources.append(
                {
                    "source_number": i,
                    "filename": metadata.get("filename", "Unknown"),
                    "source": metadata.get("source", "Unknown"),
                    "chunk_index": metadata.get("chunk_index", 0),
                    "distance": round(doc.get("distance", 0), 4),
                }
            )

        return sources

    async def ingest_file(self, file_path: str) -> int:
        """Process manual upload and save to pgvector."""
        documents = self.processor.process_file(
            file_path, metadata={"user_id": self.user.id, "source": "manual_upload"}
        )

        if documents:
            await self.vector_store.add_documents(
                collection_name=self.collection_name,
                documents=[doc["text"] for doc in documents],
                metadatas=[doc["metadata"] for doc in documents],
                ids=[doc["id"] for doc in documents],
                db_session=self.db,
            )
        return len(documents)

    async def ingest_directory(
        self,
        directory: str,
        file_extensions: Optional[List[str]] = None,
        exclude_patterns: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Process entire directory and save to pgvector.
        """
        base_metadata = {
            "user_id": self.user.id,
            "source": "directory_upload",
            **(metadata or {}),
        }

        documents = self.processor.process_directory(
            directory=directory,
            file_extensions=file_extensions,
            exclude_patterns=exclude_patterns,
            metadata=base_metadata,
        )

        if documents:
            await self.vector_store.add_documents(
                collection_name=self.collection_name,
                documents=[doc["text"] for doc in documents],
                metadatas=[doc["metadata"] for doc in documents],
                ids=[doc["id"] for doc in documents],
                db_session=self.db,
            )

        return len(documents)

    async def list_all_collections(self) -> List[str]:
        return await self.vector_store.list_collections(db_session=self.db)

    async def get_collection_stats(self) -> Dict[str, Any]:
        count = await self.vector_store.get_collection_count(
            name=self.collection_name, db_session=self.db
        )
        return {
            "collection_name": self.collection_name,
            "document_count": count,
            "status": "active" if count > 0 else "empty",
        }

    async def delete_collection(self) -> None:
        """Delete the current collection."""
        await self.vector_store.delete_collection(
            name=self.collection_name, db_session=self.db
        )
