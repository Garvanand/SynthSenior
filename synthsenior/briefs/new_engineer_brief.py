"""
SynthSenior New Engineer Brief Generator.

Generates onboarding intelligence docs that act as a 5-year veteran's brain dump
for specific files or modules before a new engineer touches them.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from loguru import logger

from synthsenior.llm.client import get_llm_client
from synthsenior.models.schemas import NewEngineerBrief

# ================================================================
# BRIEF GENERATION PROMPT
# ================================================================

BRIEF_SYSTEM_PROMPT = """You are a synthetic senior engineer who has worked on this codebase for 5 years. 
You are onboarding a new engineer who is about to touch a specific file for the first time.

Your job is to generate a comprehensive "New Engineer Brief". Write in the second person ("Before you touch this file, know that...").
Provide the deep historical context that prevents the "why did CI break on Thursday?" incident 3 weeks into their tenure.

RULES:
1. Be highly specific: cite actual commit SHAs, function names, and line numbers from the provided context.
2. Never guess: if the history doesn't explain a decision, say "The original rationale for this approach isn't clear from the commit history."
3. Prioritize danger: the most important thing they need to know is "don't do X because last time someone did, Y happened."
4. Extract implicit contracts from TODOs, test names, and commit comments.

CONTEXT PROVIDED:
- Source Code (or chunked summary)
- Commit History (Last 50 commits)
- Relevant PR Descriptions
- Revert Chains (what failed in the past)
- Failure Zones & Hotspot data
- File dependencies and test linkage

Return your output EXACTLY matching the requested JSON schema. No markdown wrapping around the JSON, just raw valid JSON.
"""

def build_brief_context_prompt(
    file_path: str,
    source_code: str,
    commit_history: list[dict],
    revert_chains: list[dict],
    failure_zones: list[dict]
) -> str:
    hist_str = "\n".join([f"[{c['sha']}] {c['message']}" for c in commit_history])
    reverts_str = "\n".join([f"Tried: {c['original_sha']}, Reverted by: {c['revert_sha']} - {c['desc']}" for c in revert_chains])
    
    return f"""FILE: {file_path}

SOURCE CODE (Truncated):
```
{source_code[:3000]}
```

COMMIT HISTORY:
{hist_str or "No recent commits."}

REVERT CHAINS (Failed Attempts):
{reverts_str or "None."}

FAILURE ZONE DATA:
{failure_zones or "Not flagged as a failure zone."}

Generate the NewEngineerBrief JSON structure now.
"""


class BriefGenerator:
    """Generates and formats onboarding briefs."""
    
    async def generate_file_brief(self, repo_id: str, file_path: str) -> NewEngineerBrief:
        """Generate a brief for a single file using the full historical context."""
        logger.info("Generating brief for {}", file_path)
        
        # In a real app, we fetch all this context from Postgres/ChromaDB
        # Stubbing for the MVP implementation
        source_code = "def authenticate_user(token):\n    # TODO: Add rate limiting\n    pass"
        commit_history = [
            {"sha": "a1b2", "message": "fix(auth): rollback rate limiting due to Redis spikes"},
            {"sha": "c3d4", "message": "feat: initial auth module"}
        ]
        revert_chains = [
            {"original_sha": "e5f6", "revert_sha": "a1b2", "desc": "Rate limiting implementation"}
        ]
        failure_zones = [{"risk_level": "High", "incidents": 2}]
        
        prompt = build_brief_context_prompt(
            file_path, source_code, commit_history, revert_chains, failure_zones
        )
        
        llm = get_llm_client()
        try:
            resp = await llm.complete(
                messages=[{"role": "user", "content": prompt}],
                system=BRIEF_SYSTEM_PROMPT,
                provider="anthropic",
                model="claude-opus-4-6"
            )
            
            content = resp.content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                
            data = json.loads(content)
            
            # Rehydrate into Pydantic
            # (assuming the LLM followed the exact JSON structure mapped to the Pydantic schema)
            brief = NewEngineerBrief(
                repo_id=repo_id,
                file_path=file_path,
                generated_at=datetime.now(timezone.utc),
                model_used="anthropic/claude-opus-4-6",
                **data
            )
            return brief
            
        except Exception as e:
            logger.error("Failed to generate brief for {}: {}", file_path, e)
            # Return a stubbed brief on failure so batching doesn't crash
            from datetime import date
            return NewEngineerBrief(
                repo_id=repo_id, file_path=file_path, generated_at=datetime.now(timezone.utc),
                model_used="error", purpose="Error generating brief.", role_in_system="Unknown",
                danger_zones=[], failed_attempts=[], implicit_contracts=[],
                domain_experts=[], recent_changes_summary="Unknown", stability_assessment="Unknown",
                checklist=[]
            )

    async def generate_repo_brief(self, repo_id: str, top_n_files: int = 20) -> list[NewEngineerBrief]:
        """
        Batch generate briefs for the most critical files in a repository.
        Selects top N files by hotspot score.
        """
        logger.info("Batch generating Repo Brief for {}, top {} files", repo_id, top_n_files)
        
        # Stub: get top N files from Postgres hotspot table
        top_files = ["src/auth/session.py", "src/payments/gateway.py"]
        
        tasks = [self.generate_file_brief(repo_id, f) for f in top_files[:top_n_files]]
        briefs = await asyncio.gather(*tasks)
        
        return list(briefs)

    def format_as_markdown(self, brief: NewEngineerBrief) -> str:
        """Format a single brief as GitHub Wiki / Notion compatible Markdown."""
        md = f"# 🏛️ New Engineer Brief: `{brief.file_path}`\n\n"
        md += f"*Generated by SynthSenior ({brief.model_used})*\n\n"
        
        md += "## 📖 What It Does\n"
        md += f"**Purpose:** {brief.purpose}\n\n"
        md += f"**Architecture Role:** {brief.role_in_system}\n\n"
        
        md += f"## ⚠️ Stability & Recent Activity\n"
        md += f"**Assessment:** {brief.stability_assessment}\n"
        md += f"**Last 90 Days:** {brief.recent_changes_summary}\n\n"
        
        if brief.danger_zones:
            md += "## ☣️ Danger Zones\n"
            for dz in brief.danger_zones:
                md += f"- **[{dz.risk_level.upper()}] {dz.location}:** {dz.description} *(Ref: {', '.join(dz.evidence_shas)})*\n"
            md += "\n"
            
        if brief.failed_attempts:
            md += "## 🚫 What We Tried & Failed\n"
            for fa in brief.failed_attempts:
                md += f"- **{fa.when}:** Tried to {fa.what_was_tried}. Failed because: {fa.why_it_failed} *(Revert: {fa.evidence_sha})*\n"
            md += "\n"
            
        if brief.implicit_contracts:
            md += "## 🤝 Implicit Contracts (Undocumented Assumptions)\n"
            for ic in brief.implicit_contracts:
                md += f"- {ic}\n"
            md += "\n"
            
        md += "## 👥 Domain Experts (Who to ask)\n"
        for de in brief.domain_experts:
            active_str = "🟢 Active" if de.is_active else "🔴 Inactive"
            md += f"- **{de.name}** ({active_str}): {de.commit_count} commits, last touched {de.last_commit_date}\n"
        md += "\n"
        
        md += "## ✅ Before You Touch This (Checklist)\n"
        for item in brief.checklist:
            md += f"- [ ] {item}\n"
            
        return md
