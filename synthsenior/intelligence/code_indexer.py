"""
SynthSenior Code Indexer.

Semantic understanding of the current codebase via AST chunking,
cross-referencing with Git history, and ChromaDB vector search.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import date
from typing import Optional

import chromadb
from loguru import logger
from sentence_transformers import SentenceTransformer

from synthsenior.config import get_settings
from synthsenior.core.ast_parser import CodebaseParser
from synthsenior.models.schemas import (
    CodeUnit,
    CommitRecord,
    CommitSearchResult,
    DependencyGraph,
    IndexingResult,
    MiningResult,
    SearchResult,
)


class CodeSearchEngine:
    """Natural language search over code units and history."""
    
    def __init__(self, chromadb_client, model: SentenceTransformer):
        self.chroma = chromadb_client
        self.model = model
        
        self.code_units = self.chroma.get_or_create_collection(
            name="code_units", metadata={"hnsw:space": "cosine"}
        )
        self.commit_messages = self.chroma.get_or_create_collection(
            name="commit_messages", metadata={"hnsw:space": "cosine"}
        )
        self.pr_descriptions = self.chroma.get_or_create_collection(
            name="pr_descriptions", metadata={"hnsw:space": "cosine"}
        )

    def search_code(
        self,
        repo_id: str,
        query: str,
        filters: dict = {},
        top_k: int = 10
    ) -> list[SearchResult]:
        """Natural language search over code units."""
        query_embedding = self.model.encode(query).tolist()
        
        where = {"repo_id": repo_id}
        if filters:
            where.update(filters)
            
        results = self.code_units.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where
        )
        
        # Stubbed rehydration of CodeUnit from metadata
        out = []
        if not results["ids"] or not results["ids"][0]:
            return out
            
        for i in range(len(results["ids"][0])):
            meta = results["metadatas"][0][i]
            dist = results["distances"][0][i]
            doc = results["documents"][0][i]
            
            unit = CodeUnit(
                unit_id=results["ids"][0][i],
                repo_id=meta["repo_id"],
                file_path=meta["file_path"],
                language=meta.get("language", "unknown"),
                unit_type=meta.get("unit_type", "chunk"),
                unit_name=meta.get("unit_name", "unknown"),
                start_line=meta.get("start_line", 0),
                end_line=meta.get("end_line", 0),
                source_code=doc,
                docstring=None,
                complexity_score=meta.get("complexity_score", 0),
                dependencies=[],
                dependents=[],
                last_modified_sha="",
                last_modified_date=date.today(), # Stub
                author_history=[],
                change_count_90d=meta.get("change_count_90d", 0)
            )
            out.append(SearchResult(unit=unit, distance=dist))
            
        return out

    def search_history(
        self,
        repo_id: str,
        query: str,
        date_range: Optional[tuple[date, date]] = None,
        top_k: int = 10
    ) -> list[CommitSearchResult]:
        """Natural language search over commit history."""
        # Simplified implementation similar to search_code
        query_embedding = self.model.encode(query).tolist()
        results = self.commit_messages.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={"repo_id": repo_id}
        )
        # Rehydration skipped for brevity in MVP...
        return []

    def find_similar_patterns(self, code_snippet: str, repo_id: str, top_k: int = 5) -> list[SearchResult]:
        """Given a code snippet, find similar patterns in the codebase."""
        return self.search_code(repo_id=repo_id, query=code_snippet, top_k=top_k)


class CodeIndexer:
    def __init__(self):
        self.settings = get_settings()
        self.chroma_client = chromadb.PersistentClient(path=self.settings.chromadb_path)
        logger.info("Loading sentence-transformers/all-MiniLM-L6-v2...")
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        self.search_engine = CodeSearchEngine(self.chroma_client, self.model)
        self.ast_parser = CodebaseParser()

    def _chunk_large_file(self, file_path: str, content: str, lang: str) -> list[CodeUnit]:
        """
        Intelligent chunking using Tree-sitter.
        Files > 200 lines must be chunked intelligently:
        - Chunk by: function/class boundaries
        - Overlap: include 5-line context above each function
        """
        nodes = self.ast_parser.parse_file(file_path, content)
        units: list[CodeUnit] = []
        lines = content.splitlines()
        
        for node in nodes:
            # Create a 5-line context buffer above the node
            start_context = max(0, node.start_line - 1 - 5) # -1 because 0-indexed vs 1-indexed
            context_lines = lines[start_context : node.start_line - 1]
            context_text = "\n".join(context_lines)
            
            full_text = context_text + "\n" + node.code_text if context_text else node.code_text
            
            # Simple truncation for max 512 tokens (roughly 2000 chars as a crude proxy)
            if len(full_text) > 2000:
                full_text = full_text[:2000]
                
            unit_id = hashlib.sha256(f"{file_path}{node.node_type}{node.name}".encode()).hexdigest()
            
            units.append(CodeUnit(
                unit_id=unit_id,
                repo_id="TBD",
                file_path=file_path,
                language=lang or "unknown",
                unit_type=node.node_type, # type: ignore
                unit_name=node.name,
                start_line=node.start_line,
                end_line=node.end_line,
                source_code=full_text,
                docstring=None,
                complexity_score=node.end_line - node.start_line, # line count proxy
                dependencies=[],
                dependents=[],
                last_modified_sha="",
                last_modified_date=date.today(),
                author_history=[],
                change_count_90d=0
            ))
            
        return units

    async def index_repository(
        self,
        repo_path: str,
        repo_id: str,
        mining_result: MiningResult
    ) -> IndexingResult:
        """
        1. Parse all source files with tree-sitter
        2. Extract CodeUnit objects
        3. Cross-reference with Git history
        4. Embed in batches of 100
        5. Upsert to ChromaDB
        """
        start_time = time.time()
        logger.info("Starting codebase semantic indexing for {}", repo_id)
        
        all_units = []
        
        import os
        for root, _, files in os.walk(repo_path):
            if ".git" in root or "node_modules" in root or "venv" in root:
                continue
                
            for file_name in files:
                file_path = os.path.join(root, file_name)
                rel_path = os.path.relpath(file_path, repo_path)
                
                lang = self.ast_parser._detect_language(rel_path)
                if not lang:
                    continue
                    
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        
                    units = self._chunk_large_file(rel_path, content, lang)
                    for u in units:
                        u.repo_id = repo_id
                        # Here we would normally inject last_modified and change_count_90d
                        # by cross-referencing with Postgres `files` and `commits` tables
                    
                    all_units.extend(units)
                except Exception as e:
                    logger.debug("Skipping {}: {}", rel_path, e)
                    
        # Embed in batches of 100
        batch_size = 100
        for i in range(0, len(all_units), batch_size):
            batch = all_units[i:i+batch_size]
            
            texts = [f"Name: {u.unit_name}\nCode:\n{u.source_code}" for u in batch]
            ids = [u.unit_id for u in batch]
            metadatas = [
                {
                    "repo_id": repo_id,
                    "file_path": u.file_path,
                    "language": u.language,
                    "unit_type": u.unit_type,
                    "unit_name": u.unit_name,
                    "complexity_score": u.complexity_score,
                    "start_line": u.start_line,
                    "end_line": u.end_line
                }
                for u in batch
            ]
            
            embeddings = await asyncio.to_thread(self.model.encode, texts, batch_size=32, show_progress_bar=False)
            
            await asyncio.to_thread(
                self.search_engine.code_units.upsert,
                ids=ids,
                embeddings=embeddings.tolist(),
                documents=texts,
                metadatas=metadatas
            )
            
        duration = int((time.time() - start_time) * 1000)
        logger.info("Indexed {} code units from {} in {}ms", len(all_units), repo_id, duration)
        
        return IndexingResult(
            code_units_extracted=len(all_units),
            files_processed=len(set(u.file_path for u in all_units)),
            duration_ms=duration
        )

    async def index_incremental(
        self,
        repo_path: str,
        repo_id: str,
        changed_files: list[str]
    ) -> IndexingResult:
        """Update index for only the changed files."""
        # For MVP, reuse the full index logic but only for specific files
        # A real impl would delete old unit_ids for these files from Chroma first
        pass

    def build_dependency_graph(self, repo_id: str) -> DependencyGraph:
        """
        Build import/call graph across all code units.
        Store as adjacency list in PostgreSQL.
        """
        # MVP Stub: Would use Tree-sitter query language to extract import/call references
        # and match them against unit_names in the current index.
        return DependencyGraph(
            repo_id=repo_id,
            adjacency_list={}
        )
