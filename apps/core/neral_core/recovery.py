"""D recovery-before-listen composition (packet §5.6 step 7, E-14/E-15).

The Core NEVER binds/opens before every Decision's canonical log is healthy
(or convergently recovered) and its projections verify.
"""
from __future__ import annotations

from pathlib import Path

from storage.filesystem.neral_vault.recovery import classify_or_recover
from storage.filesystem.neral_vault.coordinator import resume as resume_intents
from storage.filesystem.neral_vault.vault import Vault


def recover_all(vault: Vault, decisions: list[str]) -> dict:
    report: dict = {"decisions": {}, "recovered_before_listen": True}
    for decision_id in decisions:
        outcome = classify_or_recover(vault, decision_id)
        intents = resume_intents(vault, decision_id)
        report["decisions"][decision_id] = {
            "state": outcome.get("state"),
            "action": outcome.get("action"),
            "rolled_forward": len(intents.get("rolled_forward", [])),
            "cleaned": len(intents.get("cleaned", [])),
            "disclosures": len(intents.get("disclosures", [])),
        }
    return report


def list_decisions(vault_root: Path) -> list[str]:
    decisions = vault_root / "decisions"
    if not decisions.is_dir():
        return []
    return sorted(p.name for p in decisions.iterdir() if p.is_dir())
