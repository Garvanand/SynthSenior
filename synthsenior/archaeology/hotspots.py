"""
SynthSenior Change Hotspot Analyzer.

Calculates hotspot scores using frequency, recency, incident association,
and AST complexity proxies.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timezone

from loguru import logger

from synthsenior.models.schemas import CommitRecord, CommitType, FileHotspot


class ChangeHotspotAnalyzer:
    
    def compute_hotspot_scores(
        self,
        commits: list[CommitRecord],
        as_of_date: date
    ) -> list[FileHotspot]:
        """
        Hotspot score = f(change_frequency, recency, incident_association)

        Algorithm:
        1. For each file: count commits touching it in last 365 days
        2. Weight by: incident (3x), revert (4x), hotfix (2x), fix (1.5x), feat (1x)
        3. Apply recency decay: commits in last 30 days weight 3x vs 180 days
        4. Compute: complexity_score from AST (proxy)
        5. Final score = weighted frequency * complexity
        """
        now = datetime.combine(as_of_date, datetime.min.time()).replace(tzinfo=timezone.utc)
        
        # file_path -> { "weighted_changes": float, "incidents": int, "last_mod": datetime, "raw_commits": int }
        file_stats = defaultdict(lambda: {
            "weighted_changes": 0.0, 
            "incidents": 0, 
            "last_mod": datetime.min.replace(tzinfo=timezone.utc),
            "raw_commits": 0
        })
        
        # Weighting table
        weight_map = {
            CommitType.REVERT: 4.0,
            CommitType.INCIDENT_RESPONSE: 3.0,
            CommitType.HOTFIX: 2.0,
            CommitType.FIX: 1.5,
            CommitType.FEAT: 1.0,
            CommitType.REFACTOR: 1.0,
            CommitType.CHORE: 0.5,
            CommitType.DOCS: 0.1,
            CommitType.TEST: 0.5,
            CommitType.TEMP: 2.0,
            CommitType.DEBT_ACKNOWLEDGMENT: 2.0
        }

        for commit in commits:
            days_old = (now - commit.timestamp).days
            if days_old > 365:
                continue # Skip very old history for active hotspots
                
            # Recency decay: 3x for last 30 days, 1x for 180 days
            # decay_multiplier = e^(-k * days) mapped to [1.0, 3.0]
            # Simplistic linear mapping for ease:
            if days_old <= 30:
                recency_mult = 3.0
            elif days_old <= 90:
                recency_mult = 2.0
            elif days_old <= 180:
                recency_mult = 1.0
            else:
                recency_mult = 0.5
                
            base_weight = weight_map.get(commit.commit_type, 1.0)
            final_weight = base_weight * recency_mult
            
            is_incident = commit.commit_type in (CommitType.INCIDENT_RESPONSE, CommitType.REVERT, CommitType.HOTFIX)
            
            for file_path in commit.files_changed:
                if file_path in ("package-lock.json", "yarn.lock", "poetry.lock", "requirements.txt", ".gitignore"):
                    continue
                    
                stats = file_stats[file_path]
                stats["weighted_changes"] += final_weight
                stats["raw_commits"] += 1
                if is_incident:
                    stats["incidents"] += 1
                if commit.timestamp > stats["last_mod"]:
                    stats["last_mod"] = commit.timestamp

        hotspots: list[FileHotspot] = []
        if not file_stats:
            return hotspots
            
        max_weighted = max(s["weighted_changes"] for s in file_stats.values())
        
        for file_path, stats in file_stats.items():
            if stats["raw_commits"] == 0:
                continue
                
            # Normalize change frequency (0-1)
            normalized_freq = stats["weighted_changes"] / max_weighted
            
            # Step 4: Complexity proxy (Stubbed: usually retrieved from AST parser via CodebaseScan)
            # We assume files ending in .py/ts/js are moderately complex unless proven otherwise
            complexity_score = 1.5 if file_path.endswith((".py", ".ts", ".js", ".go", ".rs", ".cpp")) else 1.0
            
            # Final score calculation
            final_score = normalized_freq * complexity_score
            
            hotspots.append(FileHotspot(
                file_path=file_path,
                change_frequency=stats["raw_commits"],
                incident_count=stats["incidents"],
                last_modified=stats["last_mod"],
                complexity_score=complexity_score,
                hotspot_score=min(1.0, max(0.0, final_score / 1.5)) # Normalize back to 0-1
            ))
            
        hotspots.sort(key=lambda x: x.hotspot_score, reverse=True)
        logger.info("Computed advanced hotspots for {} files.", len(hotspots))
        return hotspots
