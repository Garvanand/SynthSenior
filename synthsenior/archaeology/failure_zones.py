"""
SynthSenior Failure Zone Mapper.

Builds failure zones based on incident-associated commits.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from loguru import logger

from synthsenior.models.schemas import CommitRecord, CommitType, FailureZone


class FailureZoneMapper:
    
    def build_failure_zones(self, commits: list[CommitRecord]) -> list[FailureZone]:
        """
        A failure zone is a file/module with disproportionate incident association.
        """
        # file_path -> list of incident commits
        incidents = defaultdict(list)
        
        for commit in commits:
            # Check for incident signals
            is_incident = False
            
            if commit.commit_type in (CommitType.INCIDENT_RESPONSE, CommitType.REVERT, CommitType.HOTFIX):
                is_incident = True
                
            # PR title heuristic (simulated via message subject)
            if any(signal in commit.message_subject.upper() for signal in ["P0", "P1", "SEV1", "SEV2", "URGENT"]):
                is_incident = True
                
            if is_incident:
                for file_path in commit.files_changed:
                    # Ignore common config files
                    if file_path not in ("package.json", "package-lock.json", "requirements.txt", ".gitignore"):
                        incidents[file_path].append(commit)
                        
        zones: list[FailureZone] = []
        now = datetime.now(timezone.utc)
        
        for file_path, inc_commits in incidents.items():
            if len(inc_commits) < 2:
                continue # Needs at least 2 incidents to be a "zone"
                
            # Sort by date
            inc_commits.sort(key=lambda x: x.timestamp)
            
            count = len(inc_commits)
            last_date = inc_commits[-1].timestamp
            
            # Calculate average interval in days
            total_days = (inc_commits[-1].timestamp - inc_commits[0].timestamp).days
            avg_interval = total_days / (count - 1) if count > 1 else None
            
            # Extract common patterns (just listing subjects for MVP)
            patterns = list(set([c.message_subject for c in inc_commits]))[:3]
            
            # Determine risk level
            risk = "low"
            if count > 10 or (now - last_date).days < 14:
                risk = "critical"
            elif count > 5 or (now - last_date).days < 30:
                risk = "high"
            else:
                risk = "medium"
                
            zones.append(FailureZone(
                file_path=file_path,
                incident_count=count,
                last_incident_date=last_date,
                average_incident_interval_days=avg_interval,
                common_failure_patterns=patterns,
                current_risk_level=risk
            ))
            
        logger.info("Mapped {} failure zones.", len(zones))
        return zones
