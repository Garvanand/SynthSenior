"""
SynthSenior AgentOS Cross-Agent API & Shared Memory Writer.

Exposes endpoints for NexusOps (Day 29) and Incident Responders.
Writes to shared Redis memory.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel

from synthsenior.config import get_settings

router = APIRouter(prefix="/v1/agentOS/technical", tags=["AgentOS"])


class TechnicalContextResponse(BaseModel):
    repo_id: str
    health_score: int
    top_hotspots: list[str]
    recent_incidents: int


@router.get("/context/{repo_id}", response_model=TechnicalContextResponse)
async def get_technical_context(repo_id: str):
    """
    Get privacy-safe codebase health metrics.
    Used by NexusOps for sprint planning risk assessment.
    """
    # MVP Stub: Would query Postgres
    return TechnicalContextResponse(
        repo_id=repo_id,
        health_score=85,
        top_hotspots=["src/payments/gateway.py", "src/auth/session.py"],
        recent_incidents=2
    )


async def update_agent_os_memory(repo_id: str, health_score: int, hotspots: list[str]) -> None:
    """
    Write codebase state to AgentOS shared memory (Redis).
    """
    settings = get_settings()
    
    try:
        import redis.asyncio as aioredis
        redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        await redis.ping()
    except Exception as exc:
        logger.warning("Could not connect to Redis: {}", exc)
        return
        
    try:
        memory_data = {
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "repo_id": repo_id,
            "health_score": health_score,
            "hotspots": hotspots,
            "is_volatile": health_score < 50
        }
        
        # Write to shared namespace
        key = f"agentOS:memory:technical:{repo_id}"
        await redis.set(key, json.dumps(memory_data))
        await redis.expire(key, 86400 * 7) # 1 week
        
        logger.info("AgentOS shared memory updated for repo={}", repo_id)
    except Exception as exc:
        logger.error("Failed to update AgentOS memory: {}", exc)
    finally:
        await redis.close()
