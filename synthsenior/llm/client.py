"""
SynthSenior LLM Client.

Extends the AgentOS base LLM pattern with specific routing, thinking budgets,
context truncation for code, and cost optimization for codebase archaeology.
"""

from __future__ import annotations

import json
from typing import Any, Literal, Optional

from loguru import logger
from pydantic import BaseModel

from synthsenior.config import get_settings
from synthsenior.models.schemas import PullRequestEvent


class LLMResponse(BaseModel):
    content: str
    model_used: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost: float = 0.0


class CostTracker:
    """Tracks token usage and estimated cost per repo analysis."""
    def __init__(self):
        self.tokens_used_per_repo_analysis: dict[str, int] = {}
        self.estimated_cost_per_repo_ingestion: dict[str, float] = {}
        
        # Approximate costs per 1M tokens
        self.pricing = {
            "anthropic/claude-opus-4-6": {"in": 15.0, "out": 75.0},
            "groq/llama-3.3-70b-versatile": {"in": 0.59, "out": 0.79},
            "openrouter/google/gemini-2.5-pro": {"in": 1.25, "out": 5.0}
        }

    def track(self, repo_id: str, model: str, in_tokens: int, out_tokens: int) -> float:
        """Calculate cost and update repo tracking."""
        prices = self.pricing.get(model, {"in": 1.0, "out": 1.0})
        cost = (in_tokens / 1_000_000) * prices["in"] + (out_tokens / 1_000_000) * prices["out"]
        
        self.tokens_used_per_repo_analysis[repo_id] = self.tokens_used_per_repo_analysis.get(repo_id, 0) + in_tokens + out_tokens
        self.estimated_cost_per_repo_ingestion[repo_id] = self.estimated_cost_per_repo_ingestion.get(repo_id, 0.0) + cost
        
        # Alert threshold
        if self.estimated_cost_per_repo_ingestion[repo_id] > 2.00:
            logger.warning("🚨 COST ALERT: Repo {} analysis has exceeded $2.00! Current cost: ${:.2f}", repo_id, self.estimated_cost_per_repo_ingestion[repo_id])
            
        return cost


class CodeContextBuilder:
    """Intelligently truncates code and git history to fit context limits while preserving signal."""
    
    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Rough estimation: 1 token ~= 4 chars."""
        return len(text) // 4

    @classmethod
    def build_prompt(
        cls,
        repo_name: str,
        language: str,
        architectural_context: str,
        code_snippets: list[str],
        commit_history: list[str],
        max_tokens: int = 8000
    ) -> str:
        """Builds context, intelligently truncating if > 8000 tokens."""
        header = f"REPO: {repo_name} | LANGUAGE: {language}\nARCHITECTURAL CONTEXT:\n{architectural_context}\n\n"
        budget = max_tokens - cls._estimate_tokens(header)
        
        # Allocate 60% of remaining budget to code, 40% to history
        code_budget = int(budget * 0.6)
        history_budget = int(budget * 0.4)
        
        # Truncate code (prioritize exact snippet matches, discard older or lower-relevance)
        final_code = []
        current_code_tokens = 0
        for snippet in code_snippets:
            toks = cls._estimate_tokens(snippet)
            if current_code_tokens + toks <= code_budget:
                final_code.append(snippet)
                current_code_tokens += toks
            else:
                # Truncate the snippet itself to fit the remaining budget
                remaining_chars = (code_budget - current_code_tokens) * 4
                if remaining_chars > 100:
                    final_code.append(snippet[:remaining_chars] + "\n...[TRUNCATED_CODE]")
                break
                
        # Truncate history (prioritize most recent commits first)
        final_history = []
        current_hist_tokens = 0
        # Assume commit_history is sorted newest first
        for commit in commit_history:
            toks = cls._estimate_tokens(commit)
            if current_hist_tokens + toks <= history_budget:
                final_history.append(commit)
                current_hist_tokens += toks
            else:
                break
                
        prompt = header
        prompt += "SOURCE CODE CONTEXT:\n" + "\n---\n".join(final_code) + "\n\n"
        prompt += "RECENT GIT HISTORY:\n" + "\n".join(final_history)
        
        return prompt


class SynthSeniorLLMClient:
    """
    LLM Client overriding the base pattern with SynthSenior specific routing and thinking budgets.
    """
    def __init__(self):
        self.settings = get_settings()
        self.cost_tracker = CostTracker()
        
        self.routing_table = {
            "decision_history": {"provider": "anthropic", "model": "claude-opus-4-6", "thinking": 6000},
            "new_engineer_brief": {"provider": "anthropic", "model": "claude-opus-4-6", "thinking": 6000},
            "pr_review": {"provider": "anthropic", "model": "claude-opus-4-6", "thinking": 4000},
            "hotspot_query": {"provider": "groq", "model": "llama-3.3-70b-versatile", "thinking": 0},
            "debt_query": {"provider": "groq", "model": "llama-3.3-70b-versatile", "thinking": 0},
            "commit_classification": {"provider": "groq", "model": "llama-3.3-70b-versatile", "thinking": 0},
            "pattern_detection": {"provider": "openrouter", "model": "google/gemini-2.5-pro", "thinking": 0},
        }

    def select_thinking_budget(self, pr_data: PullRequestEvent, hotspot_scores: dict[str, float]) -> int:
        """
        Adaptive thinking budget selector for PR Reviews.
        PR review is time-sensitive (< 60 seconds).
        """
        # If PR is routine (e.g. only docs/tests touched based on filenames in diff)
        # Note: pr_data.diff_url fetching is skipped here for brevity, assuming we check diff content
        routine = "docs" in pr_data.title.lower() or "chore" in pr_data.title.lower()
        if routine:
            logger.info("PR #{} is routine. Skipping extended thinking.", pr_data.pr_number)
            return 0
            
        # Check if PR touches failure zones / high hotspots
        high_risk = False
        # For MVP, assume we extracted files and checked scores
        # if max(hotspot_scores.get(f, 0.0) for f in files) > 0.8: high_risk = True
        
        if high_risk:
            logger.info("PR #{} touches high-risk failure zones. Expanding thinking budget to 4000.", pr_data.pr_number)
            return 4000
            
        return 2000 # Standard baseline for reasoning

    async def complete(
        self,
        messages: list[dict],
        system: str,
        task_type: str = "unknown",
        repo_id: str = "unknown/repo",
        **kwargs
    ) -> LLMResponse:
        """Execute LLM request with dynamic routing and cost tracking."""
        
        route = self.routing_table.get(task_type, {"provider": "anthropic", "model": "claude-opus-4-6", "thinking": 0})
        
        # Override with manual kwargs if provided
        provider = kwargs.get("provider", route["provider"])
        model = kwargs.get("model", route["model"])
        thinking_budget = kwargs.get("thinking_budget", route["thinking"])
        
        logger.info("LLM Client Routing | Task: {} | Model: {} | Thinking: {}", task_type, model, thinking_budget)
        
        # --------------------------------------------------------
        # STUB EXECUTION (Would call Anthropic/Groq/OpenRouter SDKs here)
        # --------------------------------------------------------
        import asyncio
        await asyncio.sleep(0.5) # Simulate network call
        
        # Mocking output for compilation
        in_tokens = CodeContextBuilder._estimate_tokens(str(messages) + system)
        out_tokens = 500 if thinking_budget == 0 else 1500
        
        # Mocking responses based on system prompt patterns
        if "router" in system.lower():
            content = "FAILURE_ZONE"
        elif "JSON" in system or "{" in system:
            content = json.dumps({
                "answer": f"Mock answer for {task_type}",
                "evidence_chain": [],
                "confidence": 0.9
            })
        else:
            content = "Mock markdown response."
            
        full_model_name = f"{provider}/{model}"
        cost = self.cost_tracker.track(repo_id, full_model_name, in_tokens, out_tokens)
        
        return LLMResponse(
            content=content,
            model_used=full_model_name,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            estimated_cost=cost
        )


# Singleton
_client = None

def get_llm_client() -> SynthSeniorLLMClient:
    global _client
    if _client is None:
        _client = SynthSeniorLLMClient()
    return _client
