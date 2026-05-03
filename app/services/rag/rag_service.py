"""
RAG Service Layer
Orchestrates document splitting and Groq-based vector storage.
"""

import uuid
from typing import List, Dict, Any, Optional
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.services.rag.vector_store import VectorStoreService
from app.services.rag.document_processor import DocumentProcessor
from app.core.config import settings


class RAGService:
    def __init__(self, db, user, collection_name="default"):
        self.db = db
        self.user = user
        self.collection_name = collection_name
        self.vector_store = VectorStoreService()
        self.processor = DocumentProcessor()

        # Initialize text splitter for direct text processing
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    async def process_and_store_document(
        self, content: str, collection_name: str, metadata: Dict[str, Any], db_session
    ) -> bool:
        """
        Splits text and stores it using cloud embeddings.
        """
        try:
            # 1. Split text into chunks
            chunks = self.text_splitter.split_text(content)

            # 2. Prepare IDs and duplicate metadata for each chunk
            ids = [str(uuid.uuid4()) for _ in chunks]
            metadatas = [metadata.copy() for _ in chunks]

            # 3. Store in pgvector (triggers Groq API call)
            await self.vector_store.add_documents(
                collection_name=collection_name,
                documents=chunks,
                metadatas=metadatas,
                ids=ids,
                db_session=db_session,
            )
            return True
        except Exception as e:
            print(f"RAG Processing Error: {e}")
            return False

    async def query(
        self,
        question: str,
        provider: str = "groq",
        model: str = "llama-3.3-70b-versatile",
        n_context_docs: int = 5,
        include_sources: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> Dict[str, Any]:
        """
        Execute RAG query: retrieve context and generate answer using LLM.
        """
        try:
            # 1. Retrieve relevant context from vector store
            context_result = await self.query_context(
                query=question,
                collection_name=self.collection_name,
                db_session=self.db,
                n_results=n_context_docs,
            )

            # 2. Check if context was found
            context_used = bool(context_result.strip())

            # 3. Build prompt with context
            if context_used:
                prompt = f"""Answer the following question using the provided context. If the context doesn't contain relevant information, say so.

Context:
{context_result}

Question: {question}

Answer:"""
            else:
                prompt = f"""Answer the following question based on your knowledge:

Question: {question}

Answer:"""

            # 4. Generate answer using the specified provider
            answer = await self._generate_answer(
                prompt=prompt,
                provider=provider,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            # 5. Prepare response
            response = {
                "answer": answer,
                "context_used": context_used,
            }

            # 6. Include sources if requested
            if include_sources and context_used:
                search_results = await self.vector_store.search(
                    collection_name=self.collection_name,
                    query=question,
                    n_results=n_context_docs,
                    db_session=self.db,
                )

                sources = []
                if search_results.get("metadatas") and search_results["metadatas"][0]:
                    for metadata in search_results["metadatas"][0]:
                        sources.append(
                            {
                                "filename": metadata.get("filename", "Unknown"),
                                "source": metadata.get("source", "Unknown"),
                                "chunk_index": metadata.get("chunk_index", 0),
                            }
                        )
                response["sources"] = sources

            return response

        except Exception as e:
            print(f"RAG Query Error: {e}")
            return {
                "answer": f"Error processing query: {str(e)}",
                "context_used": False,
                "sources": [],
            }

    async def _generate_answer(
        self,
        prompt: str,
        provider: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        """
        Generate answer using the specified LLM provider.
        """
        if provider == "groq":
            return await self._generate_with_groq(
                prompt, model, temperature, max_tokens
            )
        else:
            raise ValueError(f"Unsupported provider: {provider}")

    async def _generate_with_groq(
        self, prompt: str, model: str, temperature: float, max_tokens: int
    ) -> str:
        """Generate answer using Groq API."""
        import os
        from groq import AsyncGroq

        client = AsyncGroq(api_key=settings.GROQ_API_KEY)

        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        return response.choices[0].message.content

    async def query_context(
        self, query: str, collection_name: str, db_session, n_results: int = 3
    ) -> str:
        """
        Retrieves relevant context for the LLM prompt.
        """
        results = await self.vector_store.search(
            collection_name=collection_name,
            query=query,
            n_results=n_results,
            db_session=db_session,
        )

        # Flatten the results into a single context string
        docs = results.get("documents", [[]])[0]
        if not docs:
            return ""

        context_block = "\n---\n".join(docs)
        return f"Context from database:\n{context_block}"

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

    # CHANGE: Make these async and use 'await'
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

    def delete_collection(self) -> None:
        """
        Delete the current collection.
        """
        import asyncio

        asyncio.run(
            self.vector_store.delete_collection(
                name=self.collection_name, db_session=self.db
            )
        )

    def search_documents(self, query: str, n_results: int = 5) -> List[Dict[str, Any]]:
        """
        Search for documents without generating an answer.
        """
        import asyncio

        results = asyncio.run(
            self.vector_store.search(
                collection_name=self.collection_name,
                query=query,
                n_results=n_results,
                db_session=self.db,
            )
        )

        # Format results for easy consumption
        formatted_results = []
        if results.get("documents") and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                formatted_results.append(
                    {
                        "text": doc,
                        "metadata": (
                            results["metadatas"][0][i]
                            if results.get("metadatas")
                            else {}
                        ),
                        "distance": (
                            results["distances"][0][i]
                            if results.get("distances")
                            else None
                        ),
                    }
                )

        return formatted_results
