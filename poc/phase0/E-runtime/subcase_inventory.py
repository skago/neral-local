"""The ONE canonical mandatory-subcase inventory (CORRECTIVE-01 §5).

Runner, tests, and validator all import this single mapping so their
inventories cannot drift. 119 names total.
"""
from __future__ import annotations

MANDATORY_SUBCASES: dict[str, tuple[str, ...]] = {
    "E-01": (
        "runtime-dir-0700",
        "descriptor-0600",
        "runtime-lock-0600",
        "vault-lock-0600",
        "other-user-descriptor-read-denied",
        "parent-dir-wrong-mode-repair-or-fail-closed",
        "descriptor-wrong-mode-repair-or-fail-closed",
    ),
    "E-02": (
        "missing-descriptor",
        "truncated-descriptor-json",
        "descriptor-extra-field-rejected",
        "dead-pid-no-open",
        "dead-pid-stale-bundle-retained",
        "dead-pid-new-core-started",
    ),
    "E-03": (
        "pid-reuse-unrelated-sleeper",
        "wrong-executable-path-rejected",
        "same-basename-different-inode-rejected",
        "unrelated-process-not-signalled",
    ),
    "E-04": (
        "executable-bytes-changed-rejected",
        "executable-missing-rejected",
        "executable-hash-permission-error-fail-closed",
    ),
    "E-05": (
        "protocol-older-cli-exit-8",
        "protocol-newer-cli-exit-8",
        "malformed-handshake-cli-exit-8",
        "handshake-timeout-cli-nonzero-no-mutation",
    ),
    "E-06": (
        "live-pid-failed-handshake-no-cleanup",
        "valid-pid-temporary-socket-timeout-no-cleanup",
        "stale-vault-lease-no-steal",
        "partial-stale-predicate-no-quarantine",
        "all-stale-predicates-failed-quarantine-once",
    ),
    "E-07": (
        "sequential-second-start-same-instance",
        "simultaneous-start-barrier-one-core",
        "second-start-opens-same-port",
        "opener-failure-exit-4-no-second-core",
    ),
    "E-08": (
        "same-runtime-different-vault-exit-4",
        "different-vault-no-lock-steal",
        "different-vault-no-write",
    ),
    "E-09": (
        "independent-vault-lease-owner-exit-4",
        "invalid-lease-owner-no-steal",
        "occupied-vault-no-write",
        "uninitialized-vault-exit-3-no-side-effects",
    ),
    "E-10": (
        "idle-sigint-exit-130-within-5s",
        "idle-sigint-descriptor-and-leases-cleaned",
        "sigint-before-listen-no-published-descriptor",
    ),
    "E-11": (
        "active-mutation-observed-in-flight-before-sigint",
        "sigint-before-d-commit-drains-to-safe-point",
        "sigint-after-d-commit-before-response-no-duplicate",
        "new-mutation-rejected-while-draining",
        "sigint-exit-130-within-10s",
    ),
    "E-12": (
        "active-mutation-observed-before-sigterm",
        "sigterm-drains-to-safe-point",
        "sigterm-exit-0-within-10s",
        "drain-timeout-preserves-recoverable-state",
    ),
    "E-13": (
        "first-sigint-enters-draining",
        "second-sigint-delivered-to-same-validated-pid",
        "double-sigint-immediate-exit-130",
        "double-sigint-next-start-recovers-once",
    ),
    "E-14": (
        "sigkill-during-d-backed-mutation-exit-137",
        "sigkill-next-start-runs-d-recovery-before-listen",
        "sigkill-next-start-no-committed-loss",
        "sigkill-next-start-no-duplicate-event",
    ),
    "E-15": (
        "checkpoint-durable-before-restart",
        "checkpoint-resume-uses-same-idempotency-key",
        "checkpoint-resume-no-duplicate-business-event",
    ),
    "E-16": (
        "backup-active-mutation-drains",
        "backup-new-mutation-rejected",
        "backup-competing-export-rejected",
        "backup-failure-reopens-admission",
        "backup-manifest-max-sequence-and-chain-match-source",
        "backup-snapshot-file-hashes-match-manifest",
    ),
    "E-17": (
        "export-active-mutation-drains",
        "export-new-mutation-rejected",
        "export-competing-backup-rejected",
        "export-failure-reopens-admission",
        "export-max-sequence-and-chain-match-source",
        "export-files-count-and-hashes-match-manifest",
    ),
    "E-18": (
        "opener-process-exits-core-survives",
        "browser-close-core-survives",
        "browser-close-background-task-completes",
        "second-start-reopens-same-instance",
    ),
    "E-19": (
        "reset-session-while-running-invalidates-old-session",
        "reset-session-while-stopped-exit-0",
        "old-session-after-reset-returns-401",
        "new-bootstrap-after-reset-succeeds",
    ),
    "E-20": (
        "core-restart-invalidates-all-old-sessions",
        "old-session-after-restart-returns-401",
        "new-bootstrap-after-restart-succeeds",
    ),
    "E-21": (
        "sentinel-api-key-redacted",
        "sentinel-header-redacted",
        "sentinel-body-redacted",
        "sentinel-vault-path-redacted",
        "sentinel-bootstrap-token-redacted",
        "sentinel-error-envelope-redacted",
        "stdout-stderr-logs-descriptor-manifest-index-evidence-zero-matches",
    ),
    "E-22": (
        "requested-test-port-occupied-fallback",
        "os-selected-free-port-recorded",
        "uvicorn-healthz-http-200",
        "listener-127-0-0-1-only",
        "no-0-0-0-0-or-ipv6-wildcard-listener",
    ),
    "E-23": (
        "status-success-and-error-no-persistent-child",
        "doctor-success-and-error-no-persistent-child",
        "backup-success-and-error-no-persistent-child",
        "export-success-and-error-no-persistent-child",
        "logs-success-and-error-no-persistent-child",
        "reset-session-success-and-error-no-persistent-child",
        "unauthorized-init-exit-2-no-side-effects",
        "unsupported-stop-open-daemon-restore-upgrade-no-side-effects",
        "all-short-command-process-groups-cleaned",
    ),
    "E-24": (
        "control-socket-0600",
        "control-socket-parent-0700",
        "other-user-control-connect-denied",
        "socket-wrong-mode-repair-or-fail-closed",
        "socket-parent-wrong-mode-repair-or-fail-closed",
        "unknown-command-rejected-no-core-crash",
        "malformed-json-rejected-no-core-crash",
        "partial-json-rejected-no-core-crash",
        "oversized-json-rejected-no-core-crash",
        "duplicate-request-id-rejected-no-core-crash",
        "client-disconnect-no-core-crash",
        "control-timeout-no-core-crash",
    ),
}


def total_names() -> int:
    return sum(len(names) for names in MANDATORY_SUBCASES.values())
