"""
SynthSenior Git History Mining Engine.

The archaeological core. Mines the Git history in batches, extracting
temporal intent, identifying revert chains, and clustering recurring patterns.
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone
from typing import Optional

import git
from loguru import logger

from synthsenior.archaeology.commit_classifier import classify_commit_type
from synthsenior.config import get_settings
from synthsenior.core.embeddings import get_vector_store
from synthsenior.models.schemas import (
    CommitRecord,
    CommitType,
    FileHistory,
    MiningResult,
    RecurringPattern,
    RevertChain,
)


class GitMiner:
    def __init__(self, repo_path: str, github_token: Optional[str] = None):
        self.settings = get_settings()
        self.repo_path = repo_path
        self.github_token = github_token or self.settings.github_token
        
        if not os.path.exists(repo_path) or not os.path.exists(os.path.join(repo_path, ".git")):
            raise ValueError(f"Valid Git repository not found at {repo_path}")
            
        self.repo = git.Repo(self.repo_path)

    def _parse_commit(self, commit: git.Commit) -> CommitRecord:
        """Parse a raw git commit into a structured CommitRecord."""
        msg = commit.message.strip()
        lines = msg.split("\n")
        subject = lines[0]
        body = "\n".join(lines[1:]).strip() if len(lines) > 1 else None
        
        # Determine revert target if applicable
        reverts_sha = None
        is_revert = False
        revert_match = re.search(r'This reverts commit ([a-f0-9]+)', msg)
        if revert_match:
            is_revert = True
            reverts_sha = revert_match.group(1)
            
        # Determine PR and Issue numbers
        pr_number = None
        pr_match = re.search(r'Merge pull request #(\d+)', msg)
        if pr_match:
            pr_number = int(pr_match.group(1))
            
        issue_numbers = [int(n) for n in re.findall(r'(?:fixes|closes|resolves) #(\d+)', msg, re.IGNORECASE)]
        
        # Classify commit
        commit_type = classify_commit_type(msg)
        if is_revert:
            commit_type = CommitType.REVERT
            
        # Fast diff stats (numstat equivalent)
        files_changed = list(commit.stats.files.keys())
        insertions = sum(s['insertions'] for s in commit.stats.files.values())
        deletions = sum(s['deletions'] for s in commit.stats.files.values())
        
        # Extract basic risk signals
        risk_signals = []
        if deletions > 500:
            risk_signals.append("large_deletion")
        if insertions > 1000:
            risk_signals.append("large_insertion")
        if any("payment" in f.lower() or "billing" in f.lower() for f in files_changed):
            risk_signals.append("touches_payments")
        if any("auth" in f.lower() or "security" in f.lower() for f in files_changed):
            risk_signals.append("touches_auth")
            
        dt = commit.authored_datetime
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
            
        return CommitRecord(
            sha=commit.hexsha,
            short_sha=commit.hexsha[:8],
            author=commit.author.name,
            author_email=commit.author.email,
            timestamp=dt,
            message=msg,
            message_subject=subject,
            message_body=body,
            files_changed=files_changed,
            insertions=insertions,
            deletions=deletions,
            is_merge=len(commit.parents) > 1,
            is_revert=is_revert,
            reverts_sha=reverts_sha,
            pr_number=pr_number,
            issue_numbers=issue_numbers,
            commit_type=commit_type,
            risk_signals=risk_signals
        )

    async def mine_full_history(self, repo_id: str, since: Optional[datetime] = None) -> MiningResult:
        """
        Mine complete Git history.
        Processes in batches and checkpoints progress to Redis (simulated here).
        """
        start_time = time.time()
        logger.info("Starting full history mining for {}", repo_id)
        
        commits_processed = 0
        files_touched = set()
        
        # Build revspec
        revspec = "HEAD"
        # In a real impl, we'd filter by `since` datetime directly in git iter_commits,
        # but for simplicity we'll just iterate all and break if we pass the date.
        
        batch = []
        batch_size = 1000
        store = get_vector_store()
        
        for raw_commit in self.repo.iter_commits(revspec):
            # Check incremental date boundary
            dt = raw_commit.authored_datetime
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if since and dt < since:
                break
                
            record = self._parse_commit(raw_commit)
            batch.append(record)
            files_touched.update(record.files_changed)
            commits_processed += 1
            
            if len(batch) >= batch_size:
                logger.info("Processed batch of {} commits...", batch_size)
                # Store in DB and ChromaDB
                await self._persist_batch(repo_id, batch, store)
                batch = []
                # TODO: Checkpoint to Redis
                
        # Flush remaining
        if batch:
            await self._persist_batch(repo_id, batch, store)
            
        duration = int((time.time() - start_time) * 1000)
        logger.info("Mining complete. {} commits, {} files in {}ms", commits_processed, len(files_touched), duration)
        
        return MiningResult(
            commit_count=commits_processed,
            files_indexed=len(files_touched),
            duration_ms=duration
        )

    async def _persist_batch(self, repo_id: str, batch: list[CommitRecord], store) -> None:
        """Internal helper to write batch to DB/Chroma."""
        # Embed in ChromaDB
        history_batch = [
            {
                "hash": c.sha,
                "text": c.message,
                "author": c.author_email,
                "date": c.timestamp.isoformat(),
                "is_revert": c.is_revert
            }
            for c in batch
        ]
        await store.embed_and_store_history_batch(repo_id, history_batch)
        # SQL persistence would happen here

    async def mine_incremental(self, repo_id: str) -> MiningResult:
        """Only process commits since last_mined_sha stored in Redis."""
        # Stubbed Redis lookup
        last_mined_sha = None # "a1b2c3d4"
        
        if not last_mined_sha:
            return await self.mine_full_history(repo_id)
            
        start_time = time.time()
        commits_processed = 0
        files_touched = set()
        batch = []
        store = get_vector_store()
        
        for raw_commit in self.repo.iter_commits(f"{last_mined_sha}..HEAD"):
            record = self._parse_commit(raw_commit)
            batch.append(record)
            files_touched.update(record.files_changed)
            commits_processed += 1
            
        if batch:
            await self._persist_batch(repo_id, batch, store)
            
        duration = int((time.time() - start_time) * 1000)
        return MiningResult(commit_count=commits_processed, files_indexed=len(files_touched), duration_ms=duration)

    def extract_file_history(self, file_path: str) -> FileHistory:
        """Complete change history for a specific file."""
        commits = []
        for raw_commit in self.repo.iter_commits(paths=file_path):
            commits.append(self._parse_commit(raw_commit))
        return FileHistory(file_path=file_path, commits=commits)

    def find_revert_chains(self) -> list[RevertChain]:
        """
        Detect A → B → revert(B) patterns.
        These are gold — they tell you what NOT to do.
        """
        chains = []
        # Mapping of original_sha -> revert_sha
        reverts_map = {}
        
        # Scan for explicit reverts
        for raw_commit in self.repo.iter_commits():
            record = self._parse_commit(raw_commit)
            if record.is_revert and record.reverts_sha:
                reverts_map[record.reverts_sha] = record.sha
                
        # Link them back
        for original_sha, revert_sha in reverts_map.items():
            try:
                orig_commit = self.repo.commit(original_sha)
                revert_commit = self.repo.commit(revert_sha)
                
                orig_files = list(orig_commit.stats.files.keys())
                primary_file = orig_files[0] if orig_files else "unknown"
                
                chains.append(RevertChain(
                    original_sha=original_sha,
                    revert_sha=revert_sha,
                    file_path=primary_file,
                    description=f"Commit '{orig_commit.message.splitlines()[0]}' was reverted by '{revert_commit.message.splitlines()[0]}'"
                ))
            except git.exc.BadName:
                continue # Original commit might not be in this branch/history
                
        return chains

    def detect_recurring_patterns(self, file_path: str) -> list[RecurringPattern]:
        """
        Find: the same file being fixed repeatedly for similar reasons.
        Uses sentence-transformers to cluster commit messages.
        """
        from sentence_transformers import SentenceTransformer, util
        import torch

        history = self.extract_file_history(file_path)
        if len(history.commits) < 2:
            return []
            
        # Load local model
        model = SentenceTransformer('all-MiniLM-L6-v2')
        
        messages = [c.message_subject for c in history.commits]
        shas = [c.sha for c in history.commits]
        
        # Compute embeddings
        embeddings = model.encode(messages, convert_to_tensor=True)
        
        # Compute cosine similarities
        cosine_scores = util.cos_sim(embeddings, embeddings)
        
        patterns = []
        visited = set()
        
        for i in range(len(messages)):
            if i in visited:
                continue
            
            cluster_shas = [shas[i]]
            # Find similar messages (threshold 0.75)
            for j in range(i + 1, len(messages)):
                if cosine_scores[i][j].item() > 0.75:
                    cluster_shas.append(shas[j])
                    visited.add(j)
                    
            if len(cluster_shas) > 1:
                patterns.append(RecurringPattern(
                    file_path=file_path,
                    pattern_description=f"Recurring theme around: '{messages[i]}'",
                    commit_shas=cluster_shas,
                    similarity_score=float(cosine_scores[i][j].item()) if len(cluster_shas) == 2 else 0.8 # approx
                ))
                
        return patterns
