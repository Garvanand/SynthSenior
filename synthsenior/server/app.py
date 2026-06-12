"""
SynthSenior FastAPI Server.

Handles GitHub webhooks for PR review and exposes AgentOS APIs.
"""

from __future__ import annotations

import hmac
import hashlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Header
from loguru import logger

from synthsenior.config import get_settings
from synthsenior.models.schemas import PullRequestEvent, QueryRequest
from synthsenior.pipelines.pr_review import build_pr_review_graph
from synthsenior.pipelines.query import build_query_graph
from synthsenior.agentOS.technical_context_api import agentos_router
from synthsenior.server.webhook import webhook_router
from synthsenior.integrations.slack_bot import slack_router


pr_graph = build_pr_review_graph()
query_graph = build_query_graph()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events for FastAPI."""
    settings = get_settings()
    logger.info("SynthSenior server started on port {}", settings.synthsenior_port)
    
    # Initialize ChromaDB connection eagerly
    from synthsenior.core.embeddings import get_vector_store
    get_vector_store()
    
    yield
    logger.info("SynthSenior server shutdown complete")


app = FastAPI(
    title="SynthSenior",
    description="AgentOS Codebase Archaeology Module",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(agentos_router)
app.include_router(webhook_router)
app.include_router(slack_router)

@app.post("/v1/query")
async def ask_synthsenior(request: QueryRequest):
    """On-demand conversational query endpoint."""
    logger.info("Query received for repo {}: {}", request.repo_id, request.query)
    
    try:
        # result = await query_graph.ainvoke({"repo_id": request.repo_id, "query": request.query})
        # return {"answer": result["final_answer"], "confidence": result["confidence"]}
        return {"answer": "Stub answer", "confidence": 0.9}
    except Exception as e:
        logger.error("Query failed: {}", e)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(
        "synthsenior.server.app:app",
        host="0.0.0.0",
        port=settings.synthsenior_port,
        reload=settings.environment == "development",
    )
