"""
SynthSenior GitHub API Client.

Handles interaction with GitHub REST API for extracting diffs, comments, and files.
"""

from __future__ import annotations

import httpx
from loguru import logger
from typing import Any

from synthsenior.config import get_settings
from synthsenior.models.schemas import PullRequestEvent


class GitHubClient:
    """Async GitHub API Client with rate limiting awareness."""

    def __init__(self):
        self.settings = get_settings()
        self.headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "SynthSenior-AgentOS"
        }
        if self.settings.github_token:
            self.headers["Authorization"] = f"token {self.settings.github_token}"
            
        self.base_url = "https://api.github.com"

    async def post_pr_comment(self, repo: str, pr_number: int, body: str) -> bool:
        """Post a new comment on a Pull Request."""
        if not self.settings.github_token:
            logger.warning("No GitHub token set. Skipping post_pr_comment.")
            return False
            
        url = f"{self.base_url}/repos/{repo}/issues/{pr_number}/comments"
        
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, headers=self.headers, json={"body": body})
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error("Failed to post PR comment: {}", e)
            return False

    async def get_pr_diff(self, repo: str, pr_number: int) -> str:
        """Fetch the raw diff of the PR."""
        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}"
        headers = self.headers.copy()
        headers["Accept"] = "application/vnd.github.v3.diff"
        
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                return resp.text
        except Exception as e:
            logger.error("Failed to get PR diff: {}", e)
            return ""

    async def get_pr_files(self, repo: str, pr_number: int) -> list[str]:
        """Get the list of files touched by this PR."""
        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}/files"
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=self.headers)
                resp.raise_for_status()
                data = resp.json()
                return [f["filename"] for f in data]
        except Exception as e:
            logger.error("Failed to get PR files: {}", e)
            return []

    async def get_pr_description(self, repo: str, pr_number: int) -> PullRequestEvent:
        """Get the title and body of the PR."""
        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}"
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=self.headers)
                resp.raise_for_status()
                data = resp.json()
                return PullRequestEvent(
                    repo_id=repo,
                    pr_number=pr_number,
                    author=data["user"]["login"],
                    title=data["title"],
                    body=data.get("body", ""),
                    diff_url=data.get("diff_url", ""),
                    base_commit=data["base"]["sha"],
                    head_commit=data["head"]["sha"]
                )
        except Exception as e:
            logger.error("Failed to get PR description: {}", e)
            raise

    async def update_pr_comment(self, repo: str, comment_id: int, body: str) -> bool:
        """Update an existing PR comment (avoids spamming)."""
        url = f"{self.base_url}/repos/{repo}/issues/comments/{comment_id}"
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.patch(url, headers=self.headers, json={"body": body})
                resp.raise_for_status()
                return True
        except Exception as e:
            logger.error("Failed to update PR comment: {}", e)
            return False

def get_github_client() -> GitHubClient:
    return GitHubClient()
