"""POC-ONLY synthetic Vault fixture (OD-P0-E-INIT-01 clause 3).

Creates synthetic Vaults exclusively through the accepted public D Vault
APIs. This module must never be imported by production code.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from storage.filesystem.neral_vault.coordinator import append_decision_event  # noqa: E402
from storage.filesystem.neral_vault.vault import Vault  # noqa: E402


def make_synthetic_vault(parent: Path, decisions: int = 1, events: int = 2) -> Vault:
    vault = Vault.create(parent)
    for d in range(decisions):
        decision_id = f"d-{d:03d}"
        for e in range(events):
            append_decision_event(
                vault, decision_id, "note_added",
                {"seed": e, "text": f"synthetic {d}/{e}"},
                idempotency_key=f"seed-{d}-{e}")
    return vault


def vault_id_of(vault: Vault) -> str:
    return vault.require_identity()["vault_id"]
