"""
Local Embedding Service (HuggingFace Sentence Transformers)

"""

from typing import List
import numpy as np
from functools import lru_cache
import os
from sentence_transformers import SentenceTransformer


class LightweightEmbeddings:
    """
    Local embedding generation using HuggingFace sentence-transformers.
    Singleton + lazy-loaded to avoid repeated model loads.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(LightweightEmbeddings, cls).__new__(cls)
            from app.core.config import settings
            if settings.HF_TOKEN:
                os.environ["HF_TOKEN"] = settings.HF_TOKEN
                
            model_name = "BAAI/bge-large-en-v1.5"
            print(f"Loading embedding model: {model_name}...")
            cls._instance._model = SentenceTransformer(model_name)
            # The dimension for bge-large is 1024
            cls._instance.dimension = 1024

        return cls._instance

    def encode(self, texts: List[str], batch_size: int = 64) -> np.ndarray:
        """
        Generate embeddings locally.

        Args:
            texts: List of text strings
            batch_size: Batch size for processing

        Returns:
            numpy array of embeddings
        """
        if not texts:
            return np.array([])

        embeddings = self._model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,  # important for cosine similarity
        )

        return embeddings

    def encode_single(self, text: str) -> np.ndarray:
        """
        Cached single string encoding for queries.
        """
        return self._cached_encode(text)

    @lru_cache(maxsize=1000)
    def _cached_encode(self, text: str) -> np.ndarray:
        result = self.encode([text])
        return result[0] if len(result) > 0 else np.zeros(self.dimension)

    def clear_cache(self):
        """Clear cached query embeddings."""
        self._cached_encode.cache_clear()


@lru_cache(maxsize=1)
def get_embedding_function():
    """
    Returns singleton embedding service.
    Lazy-loaded on first use.
    """
    return LightweightEmbeddings()
