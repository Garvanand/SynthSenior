"""
SynthSenior Configuration -- Pydantic Settings.

Configuration for DB, Redis, LLMs, GitHub, and ChromaDB.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """SynthSenior application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -- App --
    environment: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    synthsenior_port: int = 8002
    repo_storage_path: str = Field(default="/tmp/synthsenior_repos")

    # -- Primary LLM (Anthropic) --
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-4-6-20250219"

    # -- Fallback LLM 1 (Groq) --
    groq_api_key: str = ""
    groq_llm_model: str = "llama-3.3-70b-versatile"
    groq_llm_model_fast: str = "llama-3.1-8b-instant"

    # -- Fallback LLM 2 (OpenRouter) --
    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemini-2.5-pro"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str = "https://synthsenior.agentOS"
    openrouter_app_name: str = "SynthSenior"

    # -- GitHub --
    github_token: str = ""
    github_webhook_secret: str = ""

    # -- Database & Cache & VectorDB --
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+asyncpg://vaakshastra:vaakshastra@localhost:5432/vaakshastra"
    chromadb_path: str = Field(default="/tmp/synthsenior_chroma")

    @field_validator("repo_storage_path", "chromadb_path")
    @classmethod
    def ensure_dir(cls, v: str) -> str:
        os.makedirs(v, exist_ok=True)
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
