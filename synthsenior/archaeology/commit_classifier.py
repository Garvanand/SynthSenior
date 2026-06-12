"""
SynthSenior Commit Classifier.

Classifies Git commit messages into structured types using regex and keywords.
"""

from __future__ import annotations

import re

from synthsenior.models.schemas import CommitType


def classify_commit_type(message: str) -> CommitType:
    """
    Classify every commit into a specific CommitType using regex patterns
    and keyword matching. No LLM needed here.
    """
    # Normalize message for easier matching
    msg_lower = message.lower()
    subject = msg_lower.split("\n")[0]

    # 1. Incident Response (Highest Priority)
    if any(kw in msg_lower for kw in ["incident", "outage", "emergency", "prod fix", "rollback", "sev1", "sev2"]):
        return CommitType.INCIDENT_RESPONSE

    # 2. Debt Acknowledgment
    if any(kw in msg_lower for kw in ["todo", "fixme", "hack", "tech debt", "technical debt"]):
        return CommitType.DEBT_ACKNOWLEDGMENT

    # 3. Temp/WIP
    if any(kw in msg_lower for kw in ["temp", "temporary", "wip", "work in progress"]) or subject.startswith("wip"):
        return CommitType.TEMP

    # 4. Reverts
    if "revert" in subject or "revert" in msg_lower:
        return CommitType.REVERT

    # 5. Hotfix
    if "hotfix" in subject or re.search(r'\bhotfix\b', msg_lower):
        return CommitType.HOTFIX

    # 6. Conventional Commits and standard prefixes
    if subject.startswith("fix:") or subject.startswith("fix(") or re.search(r'\bfix\b', subject):
        return CommitType.FIX
    
    if subject.startswith("feat:") or subject.startswith("feat(") or "feature" in subject:
        return CommitType.FEAT
        
    if subject.startswith("refactor:") or subject.startswith("refactor("):
        return CommitType.REFACTOR
        
    if subject.startswith("perf:") or subject.startswith("perf("):
        return CommitType.PERF
        
    if subject.startswith("test:") or subject.startswith("test("):
        return CommitType.TEST
        
    if subject.startswith("docs:") or subject.startswith("docs("):
        return CommitType.DOCS
        
    if subject.startswith("chore:") or subject.startswith("chore("):
        return CommitType.CHORE
        
    if subject.startswith("style:") or subject.startswith("style("):
        return CommitType.STYLE
        
    if subject.startswith("ci:") or subject.startswith("ci("):
        return CommitType.CI

    # Fallback to general categorization based on body keywords
    if "fix" in msg_lower or "bug" in msg_lower or "issue" in msg_lower or "resolv" in msg_lower:
        return CommitType.FIX
        
    if "add" in msg_lower or "implement" in msg_lower or "new" in msg_lower:
        return CommitType.FEAT

    return CommitType.UNKNOWN
