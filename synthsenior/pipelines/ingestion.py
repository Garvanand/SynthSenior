"""
SynthSenior Codebase Ingestion Pipeline.

LangGraph pipeline for onboarding and incrementally updating a repository.
Clones repo -> Mines git log -> Updates Postgres -> Parses AST -> Upserts Chroma.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from loguru import logger

from synthsenior.archaeology.hotspots import compute_hotspots
from synthsenior.core.ast_parser import CodebaseParser
from synthsenior.core.embeddings import get_vector_store
from synthsenior.core.git_miner import GitMiner
from synthsenior.models.schemas import RepositorySyncRequest

# Stub DB helper for MVP
class MockDB:
    def get_latest_commit(self, repo_id: str) -> str | None:
        return None
    def update_repo_status(self, repo_id: str, commit_hash: str):
        pass


class IngestionState(TypedDict):
    """State for the ingestion graph."""
    request: RepositorySyncRequest
    latest_known_commit: str | None
    
    # Git Miner
    miner: GitMiner | None
    commits_processed: int
    files_to_parse: set[str]
    
    # Final Output
    status: str
    error: str | None


async def node_clone_repo(state: IngestionState) -> dict[str, Any]:
    """Clone or pull the latest changes."""
    req = state["request"]
    try:
        miner = GitMiner(req.repo_id, req.clone_url, req.branch)
        await asyncio.to_thread(miner.clone_or_pull)
        
        db = MockDB()
        latest = db.get_latest_commit(req.repo_id)
        
        return {
            "miner": miner,
            "latest_known_commit": latest,
            "status": "cloned"
        }
    except Exception as exc:
        logger.error("Clone failed: {}", exc)
        return {"status": "failed", "error": str(exc)}


async def node_mine_git(state: IngestionState) -> dict[str, Any]:
    """Extract commits since last sync and compute hotspots."""
    if state.get("error"):
        return {}
        
    miner = state["miner"]
    latest_known = state["latest_known_commit"]
    
    commits = []
    files_touched = set()
    
    # Process incrementally
    try:
        commit_gen = await asyncio.to_thread(miner.get_commits_since, latest_known, 1000)
        for commit in commit_gen:
            commits.append(commit)
            files_touched.update(commit.files_touched)
            
        logger.info("Mined {} new commits for {}", len(commits), state["request"].repo_id)
        
        # Embed and store commit history
        if commits:
            store = get_vector_store()
            history_batch = [
                {
                    "hash": c.hash,
                    "text": c.message,
                    "author": c.author,
                    "date": c.date.isoformat(),
                    "is_revert": c.is_revert
                }
                for c in commits
            ]
            await store.embed_and_store_history_batch(state["request"].repo_id, history_batch)
            
        # Here we would normally compute and store hotspots in DB
        # compute_hotspots(commits, existing_hotspots_from_db)
            
        return {
            "commits_processed": len(commits),
            "files_to_parse": files_touched,
            "status": "mined_git"
        }
        
    except Exception as exc:
        logger.error("Git mining failed: {}", exc)
        return {"status": "failed", "error": str(exc)}


async def node_parse_and_embed(state: IngestionState) -> dict[str, Any]:
    """Parse AST for changed files and update vector store."""
    if state.get("error"):
        return {}
        
    files = state["files_to_parse"]
    if not files:
        return {"status": "completed"}
        
    miner = state["miner"]
    repo_id = state["request"].repo_id
    parser = CodebaseParser()
    store = get_vector_store()
    
    nodes_embedded = 0
    
    for file_path in list(files)[:50]: # Cap at 50 for MVP demo safety
        full_path = os.path.join(miner.local_path, file_path)
        if not os.path.exists(full_path) or not os.path.isfile(full_path):
            continue
            
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
                
            ast_nodes = parser.parse_file(file_path, content)
            if ast_nodes:
                batch = [
                    {
                        "id": f"{repo_id}_{file_path}_{n.name}_{n.start_line}",
                        "text": n.code_text,
                        "type": n.node_type,
                        "name": n.name
                    }
                    for n in ast_nodes
                ]
                await store.embed_and_store_code_batch(repo_id, file_path, batch)
                nodes_embedded += len(batch)
                
        except Exception as exc:
            logger.debug("Skipping file {} during parse: {}", file_path, exc)

    logger.info("Embedded {} AST nodes for {}", nodes_embedded, repo_id)
    
    # Update DB with latest commit hash
    db = MockDB()
    db.update_repo_status(repo_id, miner.get_latest_commit_hash())
    
    return {"status": "completed"}


def build_ingestion_graph() -> StateGraph:
    """Build the LangGraph pipeline for codebase ingestion."""
    workflow = StateGraph(IngestionState)
    
    workflow.add_node("clone", node_clone_repo)
    workflow.add_node("mine", node_mine_git)
    workflow.add_node("parse", node_parse_and_embed)
    
    workflow.set_entry_point("clone")
    workflow.add_edge("clone", "mine")
    workflow.add_edge("mine", "parse")
    workflow.add_edge("parse", END)
    
    return workflow.compile()
