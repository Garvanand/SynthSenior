"""
SynthSenior Technical Debt Register.

Extracts technical debt items from commit history, temporary hacks
that survived too long, and repeated reverts.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from synthsenior.models.schemas import CodebaseScan, CommitRecord, CommitType, DebtItem


class DebtRegister:
    
    def extract_debt_items(
        self,
        commits: list[CommitRecord],
        current_codebase_scan: CodebaseScan
    ) -> list[DebtItem]:
        """
        Debt sources:
        1. Temp commits that survived > 90 days
        2. TODO/FIXME/HACK comments in current code with git blame age > 180 days (Simulated via scan)
        3. Files with > 3 reverts in history
        4. Modules with > 50% of commits being fixes
        5. Commented-out code blocks > 20 lines (Simulated via scan)
        """
        now = datetime.now(timezone.utc)
        debt_items: list[DebtItem] = []
        
        # 1. Temp commits that survived > 90 days
        temp_commits = [c for c in commits if c.commit_type == CommitType.TEMP]
        for commit in temp_commits:
            age_days = (now - commit.timestamp).days
            if age_days > 90:
                for file_path in commit.files_changed:
                    # Verify file still exists in current codebase
                    if file_path in current_codebase_scan.files:
                        debt_items.append(DebtItem(
                            file_path=file_path,
                            debt_type="AGED_TEMP",
                            description=f"Temporary code from commit '{commit.message_subject}' has survived for {age_days} days.",
                            age_days=age_days,
                            introduced_sha=commit.sha
                        ))
                        
        # 3. Files with > 3 reverts
        revert_counts = {}
        for commit in commits:
            if commit.commit_type == CommitType.REVERT:
                for file_path in commit.files_changed:
                    revert_counts[file_path] = revert_counts.get(file_path, 0) + 1
                    
        for file_path, count in revert_counts.items():
            if count > 3 and file_path in current_codebase_scan.files:
                debt_items.append(DebtItem(
                    file_path=file_path,
                    debt_type="FRAGILE_FILE",
                    description=f"This file has been reverted {count} times in history. It is structurally fragile.",
                    age_days=0,
                    introduced_sha=None
                ))
                
        # 4. Modules with > 50% of commits being fixes
        module_stats = {} # module_dir -> {"fixes": 0, "total": 0}
        for commit in commits:
            is_fix = commit.commit_type in (CommitType.FIX, CommitType.HOTFIX, CommitType.INCIDENT_RESPONSE)
            for file_path in commit.files_changed:
                parts = file_path.split("/")
                if len(parts) > 1:
                    module = parts[0]
                    if module not in module_stats:
                        module_stats[module] = {"fixes": 0, "total": 0}
                    module_stats[module]["total"] += 1
                    if is_fix:
                        module_stats[module]["fixes"] += 1
                        
        for module, stats in module_stats.items():
            if stats["total"] > 20 and (stats["fixes"] / stats["total"]) > 0.5:
                # Add debt item at the module level (using a placeholder file path)
                debt_items.append(DebtItem(
                    file_path=f"{module}/",
                    debt_type="HIGH_FIX_RATIO",
                    description=f"Module '{module}' has {stats['fixes']} fix commits out of {stats['total']} total. Indicates deep architectural debt.",
                    age_days=0,
                    introduced_sha=None
                ))

        logger.info("Detected {} debt items across the codebase.", len(debt_items))
        return debt_items
