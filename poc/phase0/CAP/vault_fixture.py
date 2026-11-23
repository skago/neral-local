"""LOCAL-P0-CAP POC-only read fixture (capacity measurement).

Loaded by the real E Core through NERAL_A_FIXTURE_PATH (the A fixture
contract): the production HTTP surface (uvicorn + Starlette + C security
defaults) serves Vault-backed data through this module, so CAP-02/04/05
measure the real stack, not a mock.

Read path: a lazy in-memory thread index built from the per-Decision
projections (manifest.json/current.json) — the CAP-A6 "lazy index"
strategy — persisted as indexes/threads.json for fast restarts; detail
reads go to the canonical log (parse_log) + projections, the rebuildable
source of truth. Writes are intentionally absent (read-only capacity
fixture): create/transition/resume report unavailability like the
production NullFixture.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from storage.filesystem.neral_vault import projections
from storage.filesystem.neral_vault.events import parse_log


def _vault_root() -> Path:
    root = os.environ.get("NERAL_VAULT_ROOT")
    if not root:
        raise RuntimeError("vault fixture requires NERAL_VAULT_ROOT")
    return Path(root)


def _decision_count(vault: Path) -> int:
    decisions = vault / "decisions"
    if not decisions.is_dir():
        return 0
    return sum(1 for _ in decisions.iterdir())


class _VaultIndex:
    def __init__(self) -> None:
        self._threads: list[dict] | None = None
        self._by_id: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _scan(self, vault: Path) -> list[dict]:
        rows: list[dict] = []
        decisions = vault / "decisions"
        if decisions.is_dir():
            for decision_dir in decisions.iterdir():
                if not decision_dir.is_dir():
                    continue
                try:
                    current = json.loads(
                        (decision_dir / "current.json").read_bytes())
                except (OSError, ValueError):
                    current = {}
                try:
                    manifest = json.loads(
                        (decision_dir / "manifest.json").read_bytes())
                except (OSError, ValueError):
                    manifest = {}
                rows.append({
                    "thread_id": decision_dir.name,
                    "title": f"Decision {decision_dir.name}",
                    "lifecycle_stage": "outcome" if (
                        manifest.get("chain_sha256")) else "draft",
                    "event_count": current.get("event_count",
                                               manifest.get("event_count", 0)),
                    "updated_at": current.get("updated_at", ""),
                    "chain_sha256": manifest.get("chain_sha256", ""),
                })
        rows.sort(key=lambda r: (r["updated_at"], r["thread_id"]), reverse=True)
        return rows

    def threads(self) -> list[dict]:
        with self._lock:
            if self._threads is None:
                vault = _vault_root()
                snapshot = vault / "indexes" / "threads.json"
                if snapshot.is_file():
                    try:
                        rows = json.loads(snapshot.read_bytes())
                        if (isinstance(rows, list)
                                and len(rows) == _decision_count(vault)):
                            # fresh only when the decision population matches;
                            # a stale snapshot must never hide history (CAP-11)
                            self._threads = rows
                    except (OSError, ValueError):
                        pass
                if self._threads is None:
                    self._threads = self._scan(vault)
                    try:
                        snapshot.parent.mkdir(parents=True, exist_ok=True)
                        tmp = snapshot.with_suffix(".tmp")
                        tmp.write_text(json.dumps(self._threads))
                        tmp.replace(snapshot)
                    except OSError:
                        pass  # index persistence is best-effort read cache
            self._by_id = {r["thread_id"]: r for r in self._threads}
            return self._threads


_INDEX = _VaultIndex()


def _invalidate() -> None:
    """Drop the in-memory index (CAP-03 rebuild / CAP-11 samples)."""
    with _INDEX._lock:
        _INDEX._threads = None


def list_threads():
    return _INDEX.threads()


def get(thread_id):
    vault = _vault_root()
    log = vault / "decisions" / thread_id / "events.jsonl"
    if not log.is_file():
        return None
    view = parse_log(log.read_bytes())
    if view.state != "healthy":
        # explicit degradation: report the corruption class, never an
        # empty history fabricated as healthy data (CAP-11 discipline)
        return {"thread_id": thread_id, "degraded": True,
                "corruption_class": view.corruption_class or view.state,
                "detail": view.detail[:200],
                "events_readable": len(view.events)}
    projection = projections.build_projection(view)
    return {"thread_id": thread_id,
            "title": f"Decision {thread_id}",
            "lifecycle_stage": "outcome",
            "event_count": projection["event_count"],
            "max_sequence": projection["max_sequence"],
            "chain_sha256": projection["chain_sha256"],
            "type_counts": projection["type_counts"],
            "updated_at": projection["updated_at"]}


def create(title, problem):
    return None  # read-only capacity fixture (like NullFixture)


def transition(thread_id, action, payload=None):
    return None


def resume(thread_id):
    return None
