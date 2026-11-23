"""Neral Local runtime contracts (LOCAL-P0-E).

Typed constants shared by apps/core and apps/cli: runtime descriptor fields,
control protocol, exit codes, error codes, and the Core state machine.
Both production packages import from here; nothing here imports from
apps/, poc/, or tests/.
"""
from __future__ import annotations

RUNTIME_PROTOCOL_VERSION = 1
CONTROL_TIMEOUT_S = 5.0
MAX_CONTROL_LINE_BYTES = 1 << 20  # 1 MiB request/response bound
DRAIN_TIMEOUT_S = 10.0
IDLE_EXIT_TIMEOUT_S = 5.0

DESCRIPTOR_NAME = "instance.json"
CONTROL_SOCKET_NAME = "control.sock"
RUNTIME_LOCK_NAME = "runtime.lock"
VAULT_LOCK_NAME = "vault.lock"
STALE_DIR_NAME = "stale"

DESCRIPTOR_FIELDS = (
    "pid", "port", "instance_id", "started_at_utc", "protocol_version",
    "vault_id", "executable_path", "executable_sha256", "app_version",
    "control_socket_path",
)

CONTROL_COMMANDS = (
    "status", "doctor", "backup", "export", "reset-session", "bootstrap.create",
    # POC-driven mutation admission seam (E-11/E-16/E-17 evidence): expose
    # in-flight/admission state and a bounded begin/finish so tests can
    # synchronize REAL drain behavior without a production write path.
    "mutation.state", "mutation.begin", "mutation.finish",
)

CORE_STATES = (
    "ABSENT", "STARTING", "RUNTIME_LOCKED", "VAULT_LOCKED", "RECOVERING_D",
    "LISTENING_LOOPBACK", "READY", "BOOTSTRAP_CREATED", "OPENED", "RUNNING",
    "BARRIER_BACKUP", "BARRIER_EXPORT", "DRAINING", "CHECKPOINTED",
    "STOPPING", "STOPPED", "FORCED_EXIT",
)

ALLOWED_TRANSITIONS = {
    ("ABSENT", "STARTING"),
    ("STARTING", "RUNTIME_LOCKED"),
    ("STARTING", "ABSENT"),
    ("RUNTIME_LOCKED", "VAULT_LOCKED"),
    ("RUNTIME_LOCKED", "ABSENT"),
    ("VAULT_LOCKED", "RECOVERING_D"),
    ("RECOVERING_D", "LISTENING_LOOPBACK"),
    ("LISTENING_LOOPBACK", "READY"),
    ("READY", "BOOTSTRAP_CREATED"),
    ("BOOTSTRAP_CREATED", "OPENED"),
    ("READY", "RUNNING"),
    ("OPENED", "RUNNING"),
    ("RUNNING", "BARRIER_BACKUP"),
    ("RUNNING", "BARRIER_EXPORT"),
    ("READY", "BARRIER_BACKUP"),
    ("READY", "BARRIER_EXPORT"),
    ("OPENED", "BARRIER_BACKUP"),
    ("OPENED", "BARRIER_EXPORT"),
    ("BARRIER_BACKUP", "RUNNING"),
    ("BARRIER_EXPORT", "RUNNING"),
    ("BARRIER_BACKUP", "READY"),
    ("BARRIER_EXPORT", "READY"),
    ("BARRIER_BACKUP", "OPENED"),
    ("BARRIER_EXPORT", "OPENED"),
    ("RUNNING", "DRAINING"),
    ("OPENED", "DRAINING"),
    ("READY", "DRAINING"),
    ("LISTENING_LOOPBACK", "DRAINING"),
    ("DRAINING", "CHECKPOINTED"),
    ("CHECKPOINTED", "STOPPING"),
    ("STOPPING", "STOPPED"),
    ("DRAINING", "FORCED_EXIT"),
    # crash path: any live state may vanish; next STARTING re-enters recovery
    ("RUNNING", "ABSENT"),
    ("OPENED", "ABSENT"),
    ("READY", "ABSENT"),
    ("LISTENING_LOOPBACK", "ABSENT"),
    ("DRAINING", "ABSENT"),
}

# CLI exit codes (packet §3.3 / E-05 / E-09; B implements init per
# OD-P0-E-INIT-01)
APP_VERSION = "0.1.0-poc-b"
EXIT_OK = 0
EXIT_UNAUTHORIZED_COMMAND = 2   # stop/open/--daemon/restore/upgrade (init is B)
EXIT_VAULT_UNINITIALIZED = 3    # start without a Vault
EXIT_VAULT_CONFLICT = 4         # different/invalid Vault owner, lease occupied
EXIT_PROTOCOL_MISMATCH = 8      # descriptor protocol mismatch
EXIT_RUNTIME_ERROR = 1

ERROR_CODES = (
    "control.unknown_command",
    "control.malformed_json",
    "control.oversized",
    "control.partial_line",
    "control.duplicate_request_id",
    "control.timeout",
    "control.disconnected",
    "control.protocol_mismatch",
    "runtime.not_running",
    "runtime.conflict",
    "runtime.stale_candidate",
    "runtime.reinstall_required",
    "runtime.vault_uninitialized",
    "runtime.shutting_down",
    "runtime.backup_in_progress",
    "runtime.export_in_progress",
    "runtime.barrier_conflict",
    "runtime.invalid_descriptor",
)

UNAUTHORIZED_COMMANDS = ("stop", "open", "restore", "upgrade")
AUTHORIZED_COMMANDS = ("start", "init", "status", "doctor", "backup",
                       "export", "logs", "reset-session")
