"""D recovery-before-listen composition (packet §5.6 step 7, E-14/E-15).

The Core NEVER binds/opens before every Decision's canonical log is healthy
(or convergently recovered) and its projections verify.

LOCAL-P0-CAP fast path: a Decision whose canonical log is byte-identical
(SHA-256) to the state recorded by its last verified projection manifest,
with no pending mutation journal, is healthy by cryptographic
byte-identity — the exact bytes D last parsed and validated. Any mismatch
(missing/corrupt manifest, torn tail, in-log corruption), pending journal,
or empty log falls back to the full classify-or-recover + resume path, so
the E-14/E-15 invariant is preserved unchanged.
"""
from __future__ import annotations

import json
from pathlib import Path

from storage.filesystem.neral_vault.canonical import sha256_hex
from storage.filesystem.neral_vault.recovery import classify_or_recover
from storage.filesystem.neral_vault.coordinator import resume as resume_intents
from storage.filesystem.neral_vault.vault import Vault


def _fast_healthy(vault: Vault, decision_id: str) -> dict | None:
    decision_dir = vault.decision_dir(decision_id)
    try:
        if next((decision_dir / "intents").glob("*.json"), None) is not None:
            return None  # pending journal: resume must run
        manifest = json.loads((decision_dir / "manifest.json").read_bytes())
        expected = manifest["events_sha256"]
        data = (decision_dir / "events.jsonl").read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not data or sha256_hex(data) != expected:
        return None
    return {"decision_id": decision_id, "state": "healthy", "action": "none",
            "fast_path": "manifest-events-sha256-byte-identity"}


def recover_all(vault: Vault, decisions: list[str]) -> dict:
    report: dict = {"decisions": {}, "recovered_before_listen": True}
    fast = 0
    for decision_id in decisions:
        outcome = _fast_healthy(vault, decision_id)
        if outcome is not None:
            fast += 1
            report["decisions"][decision_id] = {
                "state": outcome["state"], "action": outcome["action"],
                "rolled_forward": 0, "cleaned": 0, "disclosures": 0,
                "fast_path": outcome["fast_path"]}
            continue
        outcome = classify_or_recover(vault, decision_id)
        intents = resume_intents(vault, decision_id)
        report["decisions"][decision_id] = {
            "state": outcome.get("state"),
            "action": outcome.get("action"),
            "rolled_forward": len(intents.get("rolled_forward", [])),
            "cleaned": len(intents.get("cleaned", [])),
            "disclosures": len(intents.get("disclosures", [])),
        }
    report["fast_path_decisions"] = fast
    return report


def list_decisions(vault_root: Path) -> list[str]:
    decisions = vault_root / "decisions"
    if not decisions.is_dir():
        return []
    return sorted(p.name for p in decisions.iterdir() if p.is_dir())
