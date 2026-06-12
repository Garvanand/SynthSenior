"""
SynthSenior Celery Tasks Entrypoint.

Provides the Celery app instance and background task definitions for processing
large repositories, generating briefs, and performing PR analysis outside of
the web request lifecycle.
"""

import asyncio
from typing import Any

from loguru import logger
from synthsenior.config import get_settings

try:
    from celery import Celery
except ImportError:
    # MVP Stub if Celery is not fully installed or configured in local dev
    class CeleryStub:
        def __init__(self, *args, **kwargs): pass
        def task(self, *args, **kwargs): return lambda f: f
    Celery = CeleryStub

settings = get_settings()

celery_app = Celery(
    "synthsenior",
    broker=settings.redis_url,
    backend=settings.redis_url
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

@celery_app.task(name="synthsenior.tasks.process_pr_archaeology")
def process_pr_archaeology(repo_id: str, pr_number: int, event_dict: dict[str, Any]):
    """Background task to run PR archaeology."""
    logger.info("Celery: Starting PR Archaeology for PR #{} on {}", pr_number, repo_id)
    # We must run the async code in a sync wrapper for standard Celery
    from synthsenior.github.pr_archaeologist import analyze_pr
    from synthsenior.models.schemas import PullRequestEvent
    
    event = PullRequestEvent(**event_dict)
    
    # Run async function
    loop = asyncio.get_event_loop()
    result = loop.run_until_complete(analyze_pr(repo_id, pr_number, event))
    
    return {"status": "success", "touches_failure_zone": result.touches_failure_zone}

@celery_app.task(name="synthsenior.tasks.incremental_index")
def incremental_index(repo_id: str, commits: list[dict[str, Any]]):
    """Background task to run incremental index after a push to main."""
    logger.info("Celery: Starting incremental index for {} with {} commits", repo_id, len(commits))
    # CodeIndexer logic goes here
    return {"status": "success"}

@celery_app.task(name="synthsenior.tasks.generate_brief_batch")
def generate_brief_batch(repo_id: str):
    """Background task to generate onboarding briefs for a repo."""
    logger.info("Celery: Generating Brief Batch for {}", repo_id)
    from synthsenior.briefs.new_engineer_brief import BriefGenerator
    generator = BriefGenerator()
    
    loop = asyncio.get_event_loop()
    result = loop.run_until_complete(generator.generate_repo_brief(repo_id))
    return {"status": "success", "briefs_generated": len(result)}
