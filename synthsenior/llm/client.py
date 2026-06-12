"""
SynthSenior Multi-Provider LLM Client.

Used by the reasoning layer to route between Groq (fast) and Claude/Gemini (complex).
"""

from __future__ import annotations

import json
from loguru import logger
from synthsenior.config import get_settings

class LLMResponse:
    def __init__(self, content: str, model_used: str):
        self.content = content
        self.model_used = model_used

class MultiProviderClient:
    """Mock/Stub multi-provider implementation tailored for AgentOS Day 03."""
    
    def __init__(self):
        self.settings = get_settings()

    async def complete(self, messages: list[dict], system: str, provider: str, model: str, **kwargs) -> LLMResponse:
        logger.info("Routing LLM request to Provider: {} | Model: {}", provider, model)
        
        # In a real implementation, we would use the official SDKs:
        # Anthropic: client.messages.create(...)
        # Groq: client.chat.completions.create(...)
        # OpenRouter (Gemini): requests.post("https://openrouter.ai/api/v1/chat/completions", ...)
        
        # Here we mock the expected JSON structured responses based on the system prompt so the graph compiles.
        if "query router" in system.lower():
            # Classify query
            q = messages[0]["content"].lower()
            if "risk" in q or "break" in q: return LLMResponse("FAILURE_ZONE", model)
            if "debt" in q or "hack" in q: return LLMResponse("DEBT_QUERY", model)
            if "new" in q or "brief" in q: return LLMResponse("NEW_ENGINEER_BRIEF", model)
            if "why" in q or "decision" in q: return LLMResponse("DECISION_HISTORY", model)
            if "pattern" in q or "mistake" in q: return LLMResponse("PATTERN_QUERY", model)
            if "riskiest" in q or "hotspot" in q: return LLMResponse("HOTSPOT_QUERY", model)
            return LLMResponse("UNKNOWN", model)
            
        # Mocking the JSON evidence chain output
        mock_output = {
            "answer": f"Based on the historical evidence, here is the expert analysis for your query. The model used was {model}.",
            "evidence_chain": [
                {
                    "evidence_type": "commit",
                    "reference": "a1b2c3d4",
                    "summary": "Mock commit showing the initial introduction of this logic.",
                    "relevance": "Explains why the decision was originally made."
                }
            ],
            "confidence": 0.85
        }
        return LLMResponse(json.dumps(mock_output), model)

def get_llm_client() -> MultiProviderClient:
    return MultiProviderClient()
