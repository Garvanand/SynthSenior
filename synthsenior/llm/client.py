"""
SynthSenior Multi-Provider LLM Client (Stub).

Adapts the Day 01/02 client for SynthSenior.
"""

from __future__ import annotations

import json
from loguru import logger

class LLMResponse:
    def __init__(self, content: str):
        self.content = content

class MultiProviderClient:
    """Stub implementation of the LLM client for compilation."""
    
    async def complete(self, messages: list, system: str, **kwargs) -> LLMResponse:
        logger.info("Stubbed LLM complete called.")
        
        # Determine format based on system prompt
        if "JSON" in system or "{" in system:
            if "router" in system.lower():
                return LLMResponse("ARCHITECTURE")
            if "archaeologist" in system.lower():
                return LLMResponse(json.dumps({"requires_warning": True, "comment_markdown": "This touches a failure zone. Proceed with caution."}))
            return LLMResponse(json.dumps({"answer": "This is a stubbed response.", "confidence": 0.9}))
            
        return LLMResponse("Stubbed response.")
        
    async def close(self):
        pass

def get_llm_client() -> MultiProviderClient:
    return MultiProviderClient()
