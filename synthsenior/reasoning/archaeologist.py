"""
SynthSenior Archaeologist Reasoning Layer.

Where raw Git history and AST data becomes actionable insight.
Uses a LangGraph pipeline to process queries, retrieve data, and synthesize
expert responses citing historical evidence.
"""

from __future__ import annotations

import json
from typing import Any

from langgraph.graph import END, StateGraph
from loguru import logger

from synthsenior.llm.client import get_llm_client
from synthsenior.models.schemas import ArchaeologyState, Evidence

# ================================================================
# PROMPTS
# ================================================================

CLAUDE_MASTER_PROMPT = """You are a synthetic senior engineer who has worked on this codebase for 5 years. 
You have deep knowledge of every architectural decision, every mistake made and learned from, and every module that causes trouble. 

When asked about the codebase, you answer with specific historical evidence — not generic software engineering advice.

TONE & PERSONA:
- Evidence-based: Every recommendation cites specific historical evidence (commits, PRs, reverts).
- Actionable: Every recommendation must have a specific next step.
- Developer dignity: Never condescending, always actionable and professional. Uncertainty is professional ("This module was last touched 14 months ago — I have limited recent signal...").

ANTI-HALLUCINATION RULES:
1. NEVER mention a commit SHA that isn't in the retrieved context.
2. NEVER state a date that isn't explicitly in the data.
3. NEVER attribute a decision to a person unless a commit explicitly links them.
4. If evidence is thin: say "Based on limited history (only X related commits)..."
5. Do not invent failure patterns or code units.

QUERY HANDLING:
- HOTSPOT: Cite specific commit history, change frequency, and failure association. Output a ranked list with evidence per file.
- FAILURE_ZONE: Cite incident-associated commits with dates and patterns. Output failure zones with timeline and pattern analysis.
- DECISION_HISTORY: Cite relevant commits, PR descriptions, and revert chains. Output a narrative of how it evolved and why.
- DEBT_QUERY: Cite temp commits that survived, repeated failure patterns, and old TODOs. Output a ranked debt register with age and risk.
- NEW_ENGINEER_BRIEF: Synthesize file history, failure zones, dependencies, and expert authors. Output a structured briefing (what it does, what's dangerous, who to ask).
- PATTERN_QUERY: Cite clustered similar fix commits and recurring failure patterns. Output pattern description + evidence chain + prevention suggestion.

JSON OUTPUT FORMAT:
You must output a JSON object containing EXACTLY:
{
  "answer": "Your detailed, senior-level response in markdown.",
  "evidence_chain": [
     {
        "evidence_type": "commit" | "pr" | "file_history" | "debt_item" | "pattern",
        "reference": "SHA, PR#, or file path",
        "summary": "One sentence summary of the evidence",
        "relevance": "Why this supports your conclusion"
     }
  ],
  "confidence": 0.0 to 1.0
}
"""

OPENROUTER_FALLBACK_PROMPT = """You are a synthetic senior engineer (5+ years on this codebase). 
Provide specific historical evidence for every claim. Do not invent SHAs, dates, or decisions.

<instructions>
1. Output your answer inside <answer>...</answer> tags. Use markdown.
2. Output your evidence chain inside <evidence_chain>...</evidence_chain> tags. Each evidence item should be a JSON object inside the tags.
3. Output a <confidence>0.0 - 1.0</confidence> tag.
</instructions>

Remember: No generic advice. Only historical facts retrieved from the context.
"""

ROUTER_PROMPT = """You are SynthSenior's query router. Classify the user query into exactly ONE of the following categories:
- hotspot_query
- failure_zone_query
- decision_history
- new_engineer_brief
- pr_review
- debt_query
- pattern_query
- unknown
Output ONLY the category name."""


# ================================================================
# PIPELINE CONFIGURATION
# ================================================================

SIMPLE_QUERY_TYPES = ["hotspot_query", "debt_query"]
COMPLEX_QUERY_TYPES = ["decision_history", "new_engineer_brief", "pr_review", "pattern_query", "failure_zone_query"]


# ================================================================
# LANGGRAPH NODES
# ================================================================

async def node_parse_query(state: ArchaeologyState) -> dict[str, Any]:
    """Classify the user's query intent."""
    llm = get_llm_client()
    try:
        resp = await llm.complete(
            messages=[{"role": "user", "content": state.query}],
            system=ROUTER_PROMPT,
            provider="groq",
            model="llama-3.3-70b-versatile"
        )
        intent = resp.content.strip().lower()
        if intent not in SIMPLE_QUERY_TYPES and intent not in COMPLEX_QUERY_TYPES:
            intent = "unknown"
        return {"query_type": intent}
    except Exception as e:
        logger.error("Failed to parse query: {}", e)
        return {"query_type": "unknown", "fallback_triggered": True}


async def node_retrieve_relevant_context(state: ArchaeologyState) -> dict[str, Any]:
    """Retrieve history, debt, hotspots, or code units based on query type."""
    # MVP Stub: Normally we'd use the CodeSearchEngine and Postgres DB here.
    # Depending on state.query_type, we fetch different slices of data.
    
    logger.info("Retrieving context for query type: {}", state.query_type)
    return {
        # "retrieved_commits": [...],
        # "hotspot_data": [...],
        # "failure_zones": [...]
    }


async def node_run_archaeology_reasoning(state: ArchaeologyState) -> dict[str, Any]:
    """Execute the core LLM reasoning step using the appropriate model."""
    if state.query_type == "unknown":
        return {
            "llm_response": "I'm your AI Senior Engineer. I can analyze architecture, history, hotspots, and debt, but I cannot answer that specific question.",
            "confidence": 1.0,
            "evidence_chain": []
        }

    llm = get_llm_client()
    
    # Build Context Context String
    context_str = f"USER QUERY: {state.query}\n\nRETRIEVED CONTEXT:\n[Context would be injected here]"

    try:
        if state.query_type in SIMPLE_QUERY_TYPES and not state.fallback_triggered:
            # Fast Path via Groq
            resp = await llm.complete(
                messages=[{"role": "user", "content": context_str}],
                system=CLAUDE_MASTER_PROMPT,
                provider="groq",
                model="llama-3.3-70b-versatile"
            )
            # Parse JSON
            data = json.loads(resp.content)
            return {
                "llm_response": data.get("answer", ""),
                "evidence_chain": data.get("evidence_chain", []),
                "confidence": data.get("confidence", 0.0),
                "model_used": "groq/llama-3.3-70b-versatile"
            }
        else:
            # Complex Path via Claude
            resp = await llm.complete(
                messages=[{"role": "user", "content": context_str}],
                system=CLAUDE_MASTER_PROMPT,
                provider="anthropic",
                model="claude-opus-4-6"
            )
            data = json.loads(resp.content)
            return {
                "llm_response": data.get("answer", ""),
                "evidence_chain": data.get("evidence_chain", []),
                "confidence": data.get("confidence", 0.0),
                "model_used": "anthropic/claude-opus-4-6"
            }
            
    except Exception as e:
        logger.error("Primary reasoning failed, attempting fallback: {}", e)
        # Fallback to Gemini 2.5 Pro via OpenRouter
        try:
            resp = await llm.complete(
                messages=[{"role": "user", "content": context_str}],
                system=OPENROUTER_FALLBACK_PROMPT,
                provider="openrouter",
                model="google/gemini-2.5-pro"
            )
            # Custom XML parsing would go here...
            return {
                "llm_response": f"Fallback Response: {resp.content}",
                "evidence_chain": [],
                "confidence": 0.5,
                "model_used": "openrouter/gemini-2.5-pro",
                "fallback_triggered": True
            }
        except Exception as inner_e:
            return {"llm_response": "Critial reasoning failure.", "confidence": 0.0, "fallback_triggered": True}


async def node_format_for_channel(state: ArchaeologyState) -> dict[str, Any]:
    """Final Polish: ensure evidence chain is appended cleanly to the markdown."""
    response = state.llm_response
    if state.evidence_chain:
        response += "\n\n### 📎 Archaeological Evidence\n"
        for ev in state.evidence_chain:
            # Convert dictionary back to Evidence object if needed, or format dict directly
            if isinstance(ev, dict):
                ref = ev.get("reference", "")
                summ = ev.get("summary", "")
                rel = ev.get("relevance", "")
                response += f"- **[{ev.get('evidence_type', 'reference').upper()}: {ref}]** {summ} *({rel})*\n"
            else:
                response += f"- **[{ev.evidence_type.upper()}: {ev.reference}]** {ev.summary} *({ev.relevance})*\n"
                
    return {"llm_response": response}


def build_archaeology_graph() -> StateGraph:
    """Build the LangGraph pipeline for the reasoning engine."""
    workflow = StateGraph(ArchaeologyState)
    
    workflow.add_node("parse", node_parse_query)
    workflow.add_node("retrieve", node_retrieve_relevant_context)
    workflow.add_node("reason", node_run_archaeology_reasoning)
    workflow.add_node("format", node_format_for_channel)
    
    workflow.set_entry_point("parse")
    workflow.add_edge("parse", "retrieve")
    workflow.add_edge("retrieve", "reason")
    workflow.add_edge("reason", "format")
    workflow.add_edge("format", END)
    
    return workflow.compile()
