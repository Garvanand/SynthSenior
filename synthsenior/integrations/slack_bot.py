"""
SynthSenior Slack Bot Integration.

Exposes LangGraph query pipelines as Slack slash commands.
Uses Block Kit for rich formatting.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request
from loguru import logger

from synthsenior.config import get_settings
from synthsenior.models.schemas import ArchaeologyState, Evidence
from synthsenior.pipelines.query import build_query_graph

slack_router = APIRouter(prefix="/integrations/slack", tags=["Slack Bot"])

query_graph = build_query_graph()


def format_evidence_block(evidence: list[Evidence]) -> dict:
    """Format evidence chain into a Slack Block Kit section."""
    if not evidence:
        return {}
        
    elements = []
    for ev in evidence:
        # Fallback if ev is dict due to serialization
        ev_type = ev.get("evidence_type", "ref") if isinstance(ev, dict) else ev.evidence_type
        ref = ev.get("reference", "unknown") if isinstance(ev, dict) else ev.reference
        summ = ev.get("summary", "") if isinstance(ev, dict) else ev.summary
        
        elements.append({
            "type": "mrkdwn",
            "text": f"*[{ev_type.upper()}: {ref}]* {summ}"
        })
        
    return {
        "type": "context",
        "elements": elements[:10]  # Slack limit 10 elements per context block
    }


def build_slack_blocks(query: str, response: str, evidence: list[Evidence]) -> list[dict]:
    """Build the full Slack Block Kit message."""
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "🏛️ SynthSenior Archaeology Report"
            }
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Query:* `{query}`"
            }
        },
        {"type": "divider"},
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": response
            }
        }
    ]
    
    ev_block = format_evidence_block(evidence)
    if ev_block:
        blocks.append({"type": "divider"})
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "📎 *Evidence Citations*"
            }
        })
        blocks.append(ev_block)
        
    return blocks


@slack_router.post("/command")
async def handle_slash_command(
    request: Request,
    command: str = Form(...),
    text: str = Form(...),
    user_id: str = Form(...),
    channel_id: str = Form(...)
):
    """
    Handle Slack slash commands.
    Supported: /synthsenior risk|why|brief|debt|mistakes [args]
    """
    settings = get_settings()
    
    # Validate Slack signature in a real app here...
    
    parts = text.strip().split(" ", 1)
    subcommand = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""
    
    # Map command to LangGraph query type
    query_map = {
        "risk": f"What is the risk and hotspot status for {args}?",
        "why": f"Why does {args} work this way? Show decision history.",
        "brief": f"I am a new engineer. Give me a brief on {args}.",
        "debt": "What are the top 5 technical debt items in this repo?",
        "mistakes": "What is the most repeated mistake pattern in this repo?"
    }
    
    if subcommand not in query_map:
        return {
            "response_type": "ephemeral",
            "text": "Unknown command. Use: risk, why, brief, debt, or mistakes."
        }
        
    natural_query = query_map[subcommand]
    repo_id = "agentos/core" # Normally derived from channel binding or payload
    
    logger.info("Executing Slack command '{}' for user {}", subcommand, user_id)
    
    try:
        # In production, dispatch this to Celery/Background task to avoid Slack's 3s timeout.
        # Slack requires an immediate 200 OK, then post to response_url.
        # For MVP, we'll simulate the sync return.
        
        # result = await query_graph.ainvoke({"repo_id": repo_id, "query": natural_query})
        
        # Stub result for compilation
        result = {
            "final_answer": "This is a stubbed response for the Slack bot.",
            "evidence_chain": [{"evidence_type": "commit", "reference": "a1b2c", "summary": "Found this in a commit."}]
        }
        
        blocks = build_slack_blocks(natural_query, result["final_answer"], result["evidence_chain"])
        
        return {
            "response_type": "in_channel",
            "blocks": blocks
        }
        
    except Exception as e:
        logger.error("Slack command failed: {}", e)
        return {
            "response_type": "ephemeral",
            "text": "SynthSenior encountered an error processing your request."
        }
