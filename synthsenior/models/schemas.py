"""
SynthSenior Pydantic Schemas.

Represents data passed between LangGraph nodes, API endpoints,
and the archaeological mining engines.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal, Optional, Any

from pydantic import BaseModel, Field


class RepositorySyncRequest(BaseModel):
    """Request to onboard or sync a repository."""
    repo_id: str  # e.g. "owner/repo"
    clone_url: str
    branch: str = "main"


class CommitType(str, Enum):
    FEAT = "feat"
    FIX = "fix"
    HOTFIX = "hotfix"
    REVERT = "revert"
    REFACTOR = "refactor"
    PERF = "perf"
    TEST = "test"
    DOCS = "docs"
    CHORE = "chore"
    STYLE = "style"
    CI = "ci"
    TEMP = "temp"
    INCIDENT_RESPONSE = "incident_response"
    DEBT_ACKNOWLEDGMENT = "debt_acknowledgment"
    UNKNOWN = "unknown"


class CommitRecord(BaseModel):
    sha: str
    short_sha: str              # first 8 chars
    author: str
    author_email: str
    timestamp: datetime
    message: str
    message_subject: str        # first line only
    message_body: Optional[str] # rest of message
    files_changed: list[str]
    insertions: int
    deletions: int
    is_merge: bool
    is_revert: bool
    reverts_sha: Optional[str]  # if revert, which commit does it undo?
    pr_number: Optional[int]    # extracted from merge commit message
    issue_numbers: list[int]    # extracted from commit body
    commit_type: CommitType
    risk_signals: list[str]     # ["touches_payments", "large_deletion", etc.]


class MiningResult(BaseModel):
    commit_count: int
    files_indexed: int
    duration_ms: int


class FileHistory(BaseModel):
    file_path: str
    commits: list[CommitRecord]


class RevertChain(BaseModel):
    original_sha: str
    revert_sha: str
    file_path: str
    description: str


class RecurringPattern(BaseModel):
    file_path: str
    pattern_description: str
    commit_shas: list[str]
    similarity_score: float


class FileHotspot(BaseModel):
    """Represents a file's change frequency and risk."""
    file_path: str
    change_frequency: int
    incident_count: int
    last_modified: datetime
    complexity_score: float
    hotspot_score: float  # 0.0 to 1.0


class DebtItem(BaseModel):
    file_path: str
    debt_type: str
    description: str
    line_number: Optional[int] = None
    age_days: int
    introduced_sha: Optional[str] = None


class CodebaseScan(BaseModel):
    """Represents a scan of the current AST and codebase."""
    repo_id: str
    scan_date: datetime
    files: list[str]


class FailureZone(BaseModel):
    file_path: str
    incident_count: int
    last_incident_date: datetime
    average_incident_interval_days: Optional[float]
    common_failure_patterns: list[str]
    current_risk_level: str  # low/medium/high/critical


class PullRequestEvent(BaseModel):
    """Webhook payload for a PR."""
    repo_id: str
    pr_number: int
    author: str
    title: str
    body: str
    diff_url: str
    base_commit: str
    head_commit: str


# --- Code Intelligence Layer Schemas ---

class CodeUnit(BaseModel):
    unit_id: str              # sha256(file_path + unit_type + unit_name)
    repo_id: str
    file_path: str
    language: str
    unit_type: Literal["function", "class", "method", "module", "interface", "type", "chunk"]
    unit_name: str
    start_line: int
    end_line: int
    source_code: str          # actual code text
    docstring: Optional[str]
    complexity_score: int     # line count as proxy; real cyclomatic if time permits
    dependencies: list[str]   # other units this calls/imports
    dependents: list[str]     # other units that call this (populated in second pass)
    last_modified_sha: str    # from git blame
    last_modified_date: date
    author_history: list[str] # unique authors who touched this unit
    change_count_90d: int     # from Git history cross-reference


class IndexingResult(BaseModel):
    code_units_extracted: int
    files_processed: int
    duration_ms: int


class DependencyGraph(BaseModel):
    repo_id: str
    adjacency_list: dict[str, list[str]]  # unit_id -> list of dependent unit_ids


class SearchResult(BaseModel):
    unit: CodeUnit
    distance: float


class CommitSearchResult(BaseModel):
    commit: CommitRecord
    distance: float


# --- Reasoning Layer Schemas ---

class Evidence(BaseModel):
    evidence_type: Literal["commit", "pr", "file_history", "debt_item", "pattern", "hotspot", "code_unit"]
    reference: str           # commit SHA or PR number or file path
    summary: str             # one sentence: what this evidence shows
    relevance: str           # why this evidence supports the conclusion


class ArchaeologyState(BaseModel):
    """LangGraph State for the reasoning pipeline."""
    query: str
    repo_id: str
    query_type: Literal[
        "hotspot_query", "failure_zone_query", "decision_history",
        "new_engineer_brief", "pr_review", "debt_query", "pattern_query", "unknown"
    ] = "unknown"
    retrieved_commits: list[CommitRecord] = Field(default_factory=list)
    retrieved_code_units: list[CodeUnit] = Field(default_factory=list)
    hotspot_data: Optional[list[FileHotspot]] = None
    failure_zones: Optional[list[FailureZone]] = None
    debt_items: Optional[list[DebtItem]] = None
    llm_response: str = ""
    confidence: float = 0.0
    model_used: str = ""
    fallback_triggered: bool = False

# --- Briefs Layer Schemas ---

class DangerZone(BaseModel):
    location: str
    description: str
    evidence_shas: list[str]
    risk_level: str

class FailedAttempt(BaseModel):
    what_was_tried: str
    when: str
    why_it_failed: str
    evidence_sha: str

class DomainExpert(BaseModel):
    name: str
    commit_count: int
    last_commit_date: date
    is_active: bool

class NewEngineerBrief(BaseModel):
    repo_id: str
    file_path: str
    generated_at: datetime
    model_used: str

    # Section 1: What it does
    purpose: str
    role_in_system: str

    # Section 2: The dangerous parts
    danger_zones: list[DangerZone]

    # Section 3: What was tried and failed
    failed_attempts: list[FailedAttempt]

    # Section 4: The implicit contracts
    implicit_contracts: list[str]

    # Section 5: Who to ask
    domain_experts: list[DomainExpert]

    # Section 6: Recent activity
    recent_changes_summary: str
    stability_assessment: str

    # Section 7: Before you touch this
    checklist: list[str]
