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
from synthsenior.server.agentos_api import router as agentos_router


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


def verify_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify GitHub webhook payload signature."""
    if not secret:
        return True # MVP passthrough if no secret configured
    if not signature:
        return False
    mac = hmac.new(secret.encode('utf-8'), msg=payload, digestmod=hashlib.sha256)
    expected = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected, signature)


@app.post("/v1/webhook/github")
async def github_webhook(request: Request, x_hub_signature_256: str = Header(None)):
    """Handle incoming GitHub PR webhooks."""
    settings = get_settings()
    payload = await request.body()
    
    if not verify_github_signature(payload, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid signature")
        
    try:
        data = await request.json()
        event_name = request.headers.get("x-github-event")
        
        if event_name == "pull_request" and data.get("action") in ("opened", "synchronize"):
            pr = data["pull_request"]
            repo = data["repository"]
            
            event = PullRequestEvent(
                repo_id=repo["full_name"],
                pr_number=pr["number"],
                author=pr["user"]["login"],
                title=pr["title"],
                body=pr["body"] or "",
                diff_url=pr["diff_url"],
                base_commit=pr["base"]["sha"],
                head_commit=pr["head"]["sha"]
            )
            
            # Fire LangGraph PR Review Pipeline async
            logger.info("Processing PR #{} for {}", event.pr_number, event.repo_id)
            # In production, dispatch to Celery or BackgroundTasks
            # result = await pr_graph.ainvoke({"event": event})
            
            return {"status": "accepted", "message": "PR review queued"}
            
        return {"status": "ignored", "message": "Not a PR open/sync event"}
    except Exception as e:
        logger.error("Webhook processing failed: {}", e)
        raise HTTPException(status_code=500, detail=str(e))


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
