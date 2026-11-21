"""Named fault seams for the POC crash harness.

Production code calls :func:`fire` at every durable boundary documented in
LOCAL-P0-D packet §§4.3/4.4. By default no hook is installed and ``fire`` is
a no-op: there is NO runtime switch, environment variable, or configuration
that enables fault behavior in production. Only the POC harness
(``poc/phase0/D-vault/``) installs a hook, and only inside its child
processes, which terminate at the seam.
"""
from __future__ import annotations

from typing import Callable

Hook = Callable[[str], None]
_hook: Hook | None = None


def install(hook: Hook | None) -> None:
    """POC-harness-only installation of the fault hook."""
    global _hook
    _hook = hook


def installed() -> Hook | None:
    return _hook


def fire(name: str) -> None:
    if _hook is not None:
        _hook(name)


MUTATION_SEAMS = [
    "mutation:before_prepare",
    "mutation:after_prepare_write",
    "mutation:after_prepare_sync",
    "mutation:blob_temp_half",
    "mutation:after_blob_sync",
    "mutation:after_blob_rename",
    "mutation:after_parent_sync",
    "mutation:after_blob_ready",
    "mutation:event_line_half",
    "mutation:after_event_write",
    "mutation:after_event_sync",
    "mutation:after_committed",
    "mutation:projection_temp_half",
    "mutation:after_projection_rename",
    "mutation:before_done",
]

RECOVERY_SEAMS = [
    "recovery:freeze_before_original_copy",
    "recovery:during_original_copy",
    "recovery:copy_complete_before_sync",
    "recovery:copy_synced_before_prefix",
    "recovery:prefix_half_temp",
    "recovery:prefix_synced_before_validation",
    "recovery:prefix_valid_before_rename",
    "recovery:prefix_rename_before_dir_sync",
    "recovery:marker_half",
    "recovery:marker_rename_before_parent_sync",
    "recovery:canonical_replace_before_parent_sync",
    "recovery:canonical_parent_sync_before_replaced",
    "recovery:activated_before_projection_rebuild",
    "recovery:projection_rebuild_interruption",
]

RESTORE_SEAMS = [
    "restore:staging_validated",
    "restore:before_pre_restore_rename",
    "restore:before_final_rename",
    "restore:before_marker",
]
