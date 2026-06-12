"""
SynthSenior Embeddings & Vector Store.

Uses local sentence-transformers (all-MiniLM-L6-v2) for zero-cost,
fast embeddings. Backed by ChromaDB.
"""

from __future__ import annotations

import asyncio
from typing import Any

import chromadb
from loguru import logger
from sentence_transformers import SentenceTransformer

from synthsenior.config import get_settings


class VectorStore:
    """Manages local embeddings and ChromaDB operations."""

    def __init__(self):
        self.settings = get_settings()
        
        logger.info("Initializing ChromaDB at {}", self.settings.chromadb_path)
        self.chroma_client = chromadb.PersistentClient(path=self.settings.chromadb_path)
        
        # Two main collections
        self.code_collection = self.chroma_client.get_or_create_collection(
            name="synthsenior_code",
            metadata={"hnsw:space": "cosine"}
        )
        self.history_collection = self.chroma_client.get_or_create_collection(
            name="synthsenior_history",
            metadata={"hnsw:space": "cosine"}
        )
        
        # Lazy load model
        self._model = None

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            logger.info("Loading sentence-transformers/all-MiniLM-L6-v2...")
            # Use local CPU model. Fast enough for this scope, 384 dimensions.
            self._model = SentenceTransformer('all-MiniLM-L6-v2')
        return self._model

    async def embed_and_store_code_batch(self, repo_id: str, file_path: str, nodes: list[dict]) -> None:
        """
        Embed and store a batch of AST nodes for a specific file.
        nodes = [{"id": str, "text": str, "type": str, "name": str}]
        """
        if not nodes:
            return

        texts = [n["text"] for n in nodes]
        ids = [n["id"] for n in nodes]
        metadatas = [
            {
                "repo_id": repo_id,
                "file_path": file_path,
                "node_type": n["type"],
                "node_name": n["name"]
            }
            for n in nodes
        ]

        # Run embedding generation in threadpool to not block asyncio loop
        model = self._get_model()
        embeddings = await asyncio.to_thread(model.encode, texts, batch_size=32, show_progress_bar=False)

        # Upsert to Chroma
        await asyncio.to_thread(
            self.code_collection.upsert,
            ids=ids,
            embeddings=embeddings.tolist(),
            documents=texts,
            metadatas=metadatas
        )

    async def embed_and_store_history_batch(self, repo_id: str, commits: list[dict]) -> None:
        """
        Embed and store a batch of commit messages.
        commits = [{"hash": str, "text": str, "author": str, "date": str, "is_revert": bool}]
        """
        if not commits:
            return

        texts = [c["text"] for c in commits]
        ids = [f"{repo_id}_{c['hash']}" for c in commits]
        metadatas = [
            {
                "repo_id": repo_id,
                "commit_hash": c["hash"],
                "author": c["author"],
                "date": c["date"],
                "is_revert": c["is_revert"]
            }
            for c in commits
        ]

        model = self._get_model()
        embeddings = await asyncio.to_thread(model.encode, texts, batch_size=32, show_progress_bar=False)

        await asyncio.to_thread(
            self.history_collection.upsert,
            ids=ids,
            embeddings=embeddings.tolist(),
            documents=texts,
            metadatas=metadatas
        )

    async def search_code(self, query: str, repo_id: str, limit: int = 5) -> list[dict]:
        """Search the codebase semantically."""
        model = self._get_model()
        query_embedding = await asyncio.to_thread(model.encode, query)
        
        results = await asyncio.to_thread(
            self.code_collection.query,
            query_embeddings=query_embedding.tolist(),
            n_results=limit,
            where={"repo_id": repo_id}
        )
        return self._format_results(results)

    async def search_history(self, query: str, repo_id: str, limit: int = 5) -> list[dict]:
        """Search the Git history semantically."""
        model = self._get_model()
        query_embedding = await asyncio.to_thread(model.encode, query)
        
        results = await asyncio.to_thread(
            self.history_collection.query,
            query_embeddings=query_embedding.tolist(),
            n_results=limit,
            where={"repo_id": repo_id}
        )
        return self._format_results(results)

    def _format_results(self, chromadb_results: dict) -> list[dict]:
        """Convert ChromaDB result format to list of dicts."""
        if not chromadb_results["ids"] or not chromadb_results["ids"][0]:
            return []
            
        formatted = []
        for i in range(len(chromadb_results["ids"][0])):
            formatted.append({
                "id": chromadb_results["ids"][0][i],
                "document": chromadb_results["documents"][0][i],
                "metadata": chromadb_results["metadatas"][0][i],
                "distance": chromadb_results["distances"][0][i] if "distances" in chromadb_results else 0.0
            })
        return formatted

# Singleton instance
_vector_store = None

def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
