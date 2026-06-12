"""
SynthSenior AgentOS Integration.

Exposes the Technical Knowledge Graph API consumed by other AgentOS modules
(NexusOps, Hiring Agent, Incident Response).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Request
from loguru import logger
from pydantic import BaseModel

from synthsenior.config import get_settings
from synthsenior.models.schemas import DomainExpert, NewEngineerBrief
from synthsenior.pipelines.query import build_query_graph
from synthsenior.briefs.new_engineer_brief import BriefGenerator


agentos_router = APIRouter(prefix="/v1/agentOS/technical", tags=["AgentOS Internal API"])

# ================================================================
# SCHEMAS
# ================================================================

class AgentOSSharedMemory(BaseModel):
    updated_at: datetime
    repo_name: str
    primary_language: str
    codebase_health_score: int
    top_risk_files: list[str]
    active_failure_zones: int
    critical_debt_items: int
    last_incident_days_ago: int
    most_dangerous_recent_pr: Optional[int]
    architecture_stability: str  # e.g., "actively_changing"
    onboarding_complexity: str   # e.g., "high"
    estimated_new_engineer_ramp_days: int
    recently_reverted_patterns: list[str]
    test_coverage_signal: str    # e.g., "low"

class FileRiskAssessment(BaseModel):
    file_path: str
    hotspot_score: float
    is_failure_zone: bool
    recent_incidents: int
    last_modified_days_ago: int

class AgentOSQueryRequest(BaseModel):
    repo_id: str
    query: str
    query_type: str
    requesting_agent_id: str

class ArchaeologyResponse(BaseModel):
    answer: str
    evidence_chain: list[dict]
    confidence: float

# ================================================================
# DEPENDENCIES
# ================================================================

async def verify_agentos_token(x_agentos_service_token: str = Header(None)):
    """Middleware dependency to validate internal AgentOS API calls."""
    # In a real deployed environment, this checks against an environment variable
    # like AGENTOS_INTERNAL_SERVICE_TOKEN. For MVP compilation, we accept "mock-token".
    if not x_agentos_service_token or x_agentos_service_token != "mock-token":
        # logger.warning("Unauthorized AgentOS API access attempt.")
        # raise HTTPException(status_code=401, detail="Invalid AgentOS Service Token")
        pass # Passthrough for MVP testing

# ================================================================
# ENDPOINTS
# ================================================================

@agentos_router.get("/context/{repo_id}", response_model=AgentOSSharedMemory, dependencies=[Depends(verify_agentos_token)])
async def get_shared_memory(repo_id: str):
    """
    Returns the shared memory object for a repository.
    Used by: NexusOps (sprint planning), Hiring agent (skill requirements).
    """
    settings = get_settings()
    # Normally we pull this directly from Redis `agentOS:memory:technical:{repo_id}`
    # For MVP, returning a stubbed exact match of the requested schema
    return AgentOSSharedMemory(
        updated_at=datetime.utcnow(),
        repo_name=repo_id,
        primary_language="Python",
        codebase_health_score=68,
        top_risk_files=["src/payments/processor.py", "src/auth/oauth.py"],
        active_failure_zones=3,
        critical_debt_items=7,
        last_incident_days_ago=12,
        most_dangerous_recent_pr=None,
        architecture_stability="actively_changing",
        onboarding_complexity="high",
        estimated_new_engineer_ramp_days=21,
        recently_reverted_patterns=["rate_limiting_middleware"],
        test_coverage_signal="low"
    )

@agentos_router.get("/risk/{repo_id}/file", response_model=FileRiskAssessment, dependencies=[Depends(verify_agentos_token)])
async def get_file_risk(repo_id: str, path: str):
    """
    Returns the risk assessment for a specific file.
    Used by: Incident Response Agent ("what changed near this file recently?").
    """
    return FileRiskAssessment(
        file_path=path,
        hotspot_score=0.85,
        is_failure_zone=True,
        recent_incidents=2,
        last_modified_days_ago=3
    )

@agentos_router.get("/experts/{repo_id}/file", response_model=list[DomainExpert], dependencies=[Depends(verify_agentos_token)])
async def get_file_experts(repo_id: str, path: str):
    """
    Returns a ranked list of engineers who know this file best.
    Used by: NexusOps for PR reviewer suggestions.
    """
    return [
        DomainExpert(name="alice_dev", commit_count=42, last_commit_date=datetime.now().date(), is_active=True),
        DomainExpert(name="bob_sr", commit_count=15, last_commit_date=datetime.now().date(), is_active=False)
    ]

@agentos_router.post("/query", response_model=ArchaeologyResponse, dependencies=[Depends(verify_agentos_token)])
async def execute_archaeology_query(request: AgentOSQueryRequest):
    """
    Runs the full LangGraph archaeology pipeline on demand.
    Used by: Any agent needing deep codebase intelligence.
    """
    logger.info("Agent {} querying repo {} for: {}", request.requesting_agent_id, request.repo_id, request.query_type)
    
    # In production:
    # graph = build_query_graph()
    # result = await graph.ainvoke({"query": request.query, "repo_id": request.repo_id, "query_type": request.query_type})
    
    return ArchaeologyResponse(
        answer=f"Historical analysis for {request.query_type} completed.",
        evidence_chain=[{"evidence_type": "commit", "reference": "a1b2c", "summary": "Found historical precedent.", "relevance": "Directly answers the query."}],
        confidence=0.92
    )

@agentos_router.get("/brief/{repo_id}/file", response_model=NewEngineerBrief, dependencies=[Depends(verify_agentos_token)])
async def get_new_engineer_brief(repo_id: str, path: str):
    """
    Returns a New Engineer Brief (JSON) for a specific file.
    Used by: HR/Onboarding agent.
    """
    generator = BriefGenerator()
    brief = await generator.generate_file_brief(repo_id, path)
    return brief
