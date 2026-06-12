"""
SynthSenior GitHub Webhook Server.

Handles incoming PRs and pushes to main.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from loguru import logger

from synthsenior.config import get_settings
from synthsenior.github.pr_archaeologist import analyze_pr
from synthsenior.models.schemas import PullRequestEvent

webhook_router = APIRouter(prefix="/webhook/github", tags=["GitHub Webhooks"])


def verify_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify GitHub webhook payload signature using X-Hub-Signature-256."""
    if not secret:
        return True # Bypass for local MVP testing if no secret is set
    if not signature:
        return False
    mac = hmac.new(secret.encode('utf-8'), msg=payload, digestmod=hashlib.sha256)
    expected = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected, signature)


async def background_pr_analysis(repo_id: str, pr_number: int, event: PullRequestEvent):
    """Background task to analyze PR and post comment."""
    logger.info("Starting background archaeology for {} PR #{}", repo_id, pr_number)
    try:
        report = await analyze_pr(repo_id, pr_number, event)
        logger.info("Generated PR Comment:\n{}", report.suggested_comment)
        # In a real app: GitHub API post comment
        # github_client.post_comment(repo_id, pr_number, report.suggested_comment)
    except Exception as e:
        logger.error("Background PR analysis failed: {}", e)


async def background_incremental_index(repo_id: str, commits: list[dict]):
    """Background task to incrementally index after a push to main."""
    logger.info("Starting incremental index for {} with {} new commits", repo_id, len(commits))
    # CodeIndexer().index_incremental(...)
    pass


@webhook_router.post("")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str = Header(None),
    x_github_event: str = Header(None)
):
    """
    Main webhook handler for GitHub.
    - pull_request.opened -> background PR archaeology
    - pull_request.synchronize -> update analysis
    - push -> incremental re-indexing
    """
    settings = get_settings()
    payload = await request.body()
    
    if not verify_github_signature(payload, x_hub_signature_256, settings.github_webhook_secret):
        logger.warning("Invalid webhook signature received.")
        raise HTTPException(status_code=401, detail="Invalid signature")
        
    try:
        data = await request.json()
        repo = data.get("repository", {})
        repo_id = repo.get("full_name", "unknown/repo")
        
        # Handle PRs
        if x_github_event == "pull_request":
            action = data.get("action")
            if action in ("opened", "synchronize"):
                pr = data["pull_request"]
                
                event = PullRequestEvent(
                    repo_id=repo_id,
                    pr_number=pr["number"],
                    author=pr["user"]["login"],
                    title=pr["title"],
                    body=pr["body"] or "",
                    diff_url=pr["diff_url"],
                    base_commit=pr["base"]["sha"],
                    head_commit=pr["head"]["sha"]
                )
                
                # Dispatch PR archaeology task
                background_tasks.add_task(background_pr_analysis, repo_id, pr["number"], event)
                return {"status": "accepted", "message": "PR archaeology queued"}
                
        # Handle Pushes to main
        elif x_github_event == "push":
            ref = data.get("ref", "")
            # Only index on push to default branch
            if ref == f"refs/heads/{repo.get('default_branch', 'main')}":
                commits = data.get("commits", [])
                background_tasks.add_task(background_incremental_index, repo_id, commits)
                return {"status": "accepted", "message": "Incremental index queued"}
                
        return {"status": "ignored", "message": f"Event {x_github_event} ignored"}
        
    except Exception as e:
        logger.error("Webhook processing failed: {}", e)
        raise HTTPException(status_code=500, detail=str(e))
