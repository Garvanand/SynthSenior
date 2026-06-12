"""
SynthSenior On-Demand Query Pipeline.

LangGraph pipeline for answering developer questions.
Classifies intent -> Retrieves embeddings -> Synthesizes advice.
"""

from __future__ import annotations

import json
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from loguru import logger

from prompts.senior_advisor import (
    QUERY_CLASSIFIER_PROMPT,
    SENIOR_ADVISOR_SYSTEM_PROMPT,
    build_query_context_prompt,
)
from synthsenior.core.embeddings import get_vector_store

# Stub LLM Client (in a real app, this would import from Day01/Day02 shared code)
class MockLLMResponse:
    def __init__(self, content: str):
        self.content = content

class MockLLMClient:
    async def complete(self, messages: list, system: str, **kwargs) -> MockLLMResponse:
        # Simplistic stub for compilation
        if "router" in system.lower():
            return MockLLMResponse("ARCHITECTURE")
        return MockLLMResponse('{"answer": "Stubbed response.", "confidence": 0.9}')

def get_llm_client() -> MockLLMClient:
    return MockLLMClient()


class QueryState(TypedDict):
    """State for the conversational query graph."""
    repo_id: str
    query: str
    
    # Internal state
    intent: str
    git_history_context: str
    code_ast_context: str
    
    # Output
    final_answer: str
    confidence: float
    error: str | None


async def node_classify_query(state: QueryState) -> dict[str, Any]:
    """Classify the user's question."""
    llm = get_llm_client()
    try:
        resp = await llm.complete(
            messages=[{"role": "user", "content": state["query"]}],
            system=QUERY_CLASSIFIER_PROMPT,
            temperature=0.0
        )
        intent = resp.content.strip().upper()
        # Fallback cleanup
        valid_intents = ["RISK", "ARCHITECTURE", "HISTORY", "DEBT", "ONBOARDING", "UNKNOWN"]
        for v in valid_intents:
            if v in intent:
                return {"intent": v}
        return {"intent": "UNKNOWN"}
    except Exception as exc:
        logger.error("Query classification failed: {}", exc)
        return {"intent": "UNKNOWN", "error": str(exc)}


async def node_retrieve_context(state: QueryState) -> dict[str, Any]:
    """Retrieve history and code embeddings based on the query."""
    if state["intent"] == "UNKNOWN":
        return {}
        
    store = get_vector_store()
    repo_id = state["repo_id"]
    query = state["query"]
    
    try:
        # For MVP, we search both collections concurrently
        history_results = await store.search_history(query, repo_id, limit=5)
        code_results = await store.search_code(query, repo_id, limit=5)
        
        hist_text = "\n".join(f"Commit [{r['metadata']['commit_hash']}]: {r['document']}" for r in history_results)
        code_text = "\n".join(f"File {r['metadata']['file_path']} ({r['metadata']['node_type']} {r['metadata']['node_name']}):\n```\n{r['document']}\n```" for r in code_results)
        
        return {
            "git_history_context": hist_text,
            "code_ast_context": code_text
        }
    except Exception as exc:
        logger.error("Context retrieval failed: {}", exc)
        return {"error": str(exc)}


async def node_generate_advice(state: QueryState) -> dict[str, Any]:
    """Generate the senior engineer advice using Claude's extended thinking."""
    if state["intent"] == "UNKNOWN":
        return {
            "final_answer": "I'm your AI Senior Engineer. I can help with architecture, history, risk, and technical debt. I can't answer that specific question.",
            "confidence": 1.0
        }
        
    if state.get("error"):
        return {"final_answer": "An error occurred retrieving context.", "confidence": 0.0}

    llm = get_llm_client()
    user_msg = build_query_context_prompt(
        query=state["query"],
        git_history_context=state.get("git_history_context", ""),
        code_ast_context=state.get("code_ast_context", "")
    )
    
    # Use thinking budget for architectural and historical queries
    use_thinking = state["intent"] in ("ARCHITECTURE", "HISTORY", "RISK")
    
    try:
        resp = await llm.complete(
            messages=[{"role": "user", "content": user_msg}],
            system=SENIOR_ADVISOR_SYSTEM_PROMPT,
            use_thinking=use_thinking,
            thinking_budget=2048 if use_thinking else 0,
            temperature=0.3
        )
        
        content = resp.content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            
        data = json.loads(content)
        return {
            "final_answer": data.get("answer", "I couldn't process this request."),
            "confidence": data.get("confidence", 0.0)
        }
    except Exception as exc:
        logger.error("Advice generation failed: {}", exc)
        return {"final_answer": "Sorry, I ran into an issue.", "confidence": 0.0}


def build_query_graph() -> StateGraph:
    """Build the LangGraph pipeline for conversational queries."""
    workflow = StateGraph(QueryState)
    
    workflow.add_node("classify", node_classify_query)
    workflow.add_node("retrieve", node_retrieve_context)
    workflow.add_node("advise", node_generate_advice)
    
    workflow.set_entry_point("classify")
    workflow.add_edge("classify", "retrieve")
    workflow.add_edge("retrieve", "advise")
    workflow.add_edge("advise", END)
    
    return workflow.compile()
