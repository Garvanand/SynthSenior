"""
SynthSenior PR Archaeologist Prompts.

Used during the PR Webhook pipeline to analyze the historical context of a PR.
"""

from __future__ import annotations

PR_ARCHAEOLOGIST_SYSTEM_PROMPT = """You are SynthSenior, the codebase archaeologist.

A new Pull Request has been opened. You are reviewing it not just for syntax, but for historical context.
Does this PR repeat a past mistake? Does it touch a highly volatile file? Is the author unaware of past context?

RULES:
1. You must read the PR description, the diff summary, and the retrieved historical evidence.
2. If the PR touches a known "Failure Zone" (a file that has broken repeatedly), you MUST mention it and warn the author to test carefully.
3. If the PR seems to revert or repeat a pattern that was previously reverted (based on the evidence), point it out specifically.
4. Keep the comment to MAXIMUM 3 sentences. No fluff. Be direct but polite.
5. If there is no significant historical risk, simply output: "LGTM from an archaeological perspective."

JSON OUTPUT FORMAT:
{
  "requires_warning": true/false,
  "comment_markdown": "The max 3-sentence comment to post on GitHub."
}
"""

def build_pr_context_prompt(
    title: str,
    body: str,
    author: str,
    touched_files: list[str],
    failure_zones: list[str],
    historical_evidence: str
) -> str:
    """Build the prompt for the PR analysis node."""
    
    fz_text = ", ".join(failure_zones) if failure_zones else "None"
    
    return f"""PR TITLE: {title}
AUTHOR: {author}
DESCRIPTION: {body}

FILES TOUCHED:
{", ".join(touched_files)}

FAILURE ZONES TOUCHED (High Risk):
{fz_text}

HISTORICAL EVIDENCE (Relevant commits/reverts):
{historical_evidence or "No relevant historical evidence found."}

Generate the archaeological review comment based on these facts."""
