"""
SynthSenior PR Review Pipeline.

Triggered via GitHub Webhook. Analyzes a new PR for historical risks.
"""

from __future__ import annotations

import json
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from loguru import logger

from prompts.pr_archaeologist import (
    PR_ARCHAEOLOGIST_SYSTEM_PROMPT,
    build_pr_context_prompt,
)
from synthsenior.core.embeddings import get_vector_store
from synthsenior.models.schemas import PullRequestEvent
from synthsenior.pipelines.query import get_llm_client


class PRReviewState(TypedDict):
    """State for the PR review graph."""
    event: PullRequestEvent
    
    # Internal context
    touched_files: list[str]
    failure_zones_touched: list[str]
    historical_evidence: str
    
    # Output
    requires_warning: bool
    github_comment: str
    error: str | None


async def node_extract_context(state: PRReviewState) -> dict[str, Any]:
    """Identify touched files and check if they are known failure zones."""
    event = state["event"]
    
    # In a real implementation, we would fetch the diff from GitHub API here.
    # For MVP, we simulate parsing the diff URL or utilizing the webhook payload.
    touched_files = ["src/payments/gateway.py"] # Stubbed
    
    # Query DB for failure zones
    # db = MockDB()
    # fz = db.get_failure_zones(event.repo_id)
    failure_zones_touched = ["src/payments/gateway.py"] # Stubbed
    
    return {
        "touched_files": touched_files,
        "failure_zones_touched": failure_zones_touched
    }


async def node_retrieve_history(state: PRReviewState) -> dict[str, Any]:
    """Retrieve similar past commits or reverts from ChromaDB."""
    store = get_vector_store()
    event = state["event"]
    
    query = f"{event.title} {event.body}"
    try:
        results = await store.search_history(query, event.repo_id, limit=3)
        hist_text = "\n".join(f"Commit [{r['metadata']['commit_hash']}] (Revert: {r['metadata']['is_revert']}): {r['document']}" for r in results)
        
        return {"historical_evidence": hist_text}
    except Exception as exc:
        logger.error("Failed to retrieve PR history: {}", exc)
        return {"historical_evidence": "", "error": str(exc)}


async def node_generate_comment(state: PRReviewState) -> dict[str, Any]:
    """Generate the 3-sentence PR comment."""
    llm = get_llm_client()
    event = state["event"]
    
    user_msg = build_pr_context_prompt(
        title=event.title,
        body=event.body,
        author=event.author,
        touched_files=state.get("touched_files", []),
        failure_zones=state.get("failure_zones_touched", []),
        historical_evidence=state.get("historical_evidence", "")
    )
    
    try:
        resp = await llm.complete(
            messages=[{"role": "user", "content": user_msg}],
            system=PR_ARCHAEOLOGIST_SYSTEM_PROMPT,
            temperature=0.2
        )
        
        content = resp.content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            
        data = json.loads(content)
        return {
            "requires_warning": data.get("requires_warning", False),
            "github_comment": data.get("comment_markdown", "LGTM from an archaeological perspective.")
        }
    except Exception as exc:
        logger.error("PR Comment generation failed: {}", exc)
        return {
            "requires_warning": False,
            "github_comment": "SynthSenior encountered an error analyzing this PR.",
            "error": str(exc)
        }


def build_pr_review_graph() -> StateGraph:
    """Build the LangGraph pipeline for PR Webhook review."""
    workflow = StateGraph(PRReviewState)
    
    workflow.add_node("extract", node_extract_context)
    workflow.add_node("history", node_retrieve_history)
    workflow.add_node("comment", node_generate_comment)
    
    workflow.set_entry_point("extract")
    workflow.add_edge("extract", "history")
    workflow.add_edge("history", "comment")
    workflow.add_edge("comment", END)
    
    return workflow.compile()
