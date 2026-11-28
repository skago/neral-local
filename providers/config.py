"""BYOK provider configuration (LOCAL-P0-B §4; storage per OD-P1-KEYSTORE-01).

The provider endpoint/model/type live in a JSON file under the runtime
root; the API key lives in a dedicated local key file (`provider.key`,
mode 0600) next to it — Owner decision 2026-11-28: a local app stores
its key locally instead of the macOS Keychain (supersedes the §5.4
storage design). `read_provider` reports `key_present`, never the key
itself, and the key never enters argv, env, logs, the Vault, backups,
exports, or any API response. Saving a key also removes the legacy
Keychain item (service com.neral.local) from pre-KEYSTORE builds
best-effort.
"""
from __future__ import annotations

import json
from pathlib import Path

from apps.core.neral_core.keychain import KeychainError, delete_key
from providers.openai_compat import PROVIDER_TYPES, ProviderConfig

CONFIG_VERSION = 1


class KeyMissingError(RuntimeError):
    """The key file vanished between the readiness check and its use."""


def config_path(runtime_root: Path) -> Path:
    return Path(runtime_root) / "provider.json"


def key_path(runtime_root: Path) -> Path:
    return Path(runtime_root) / "provider.key"


def key_account(vault_id: str) -> str:
    """Legacy Keychain account (provider-<vault_id>), kept for cleanup."""
    return f"provider-{vault_id}"


def set_stored_key(runtime_root: Path, value: bytes) -> None:
    """Write the key file with user-only permissions (0600)."""
    path = key_path(runtime_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)
    path.chmod(0o600)


def get_stored_key(runtime_root: Path) -> bytes:
    """Return the key bytes or raise KeyMissingError."""
    try:
        return key_path(runtime_root).read_bytes()
    except FileNotFoundError as exc:
        raise KeyMissingError("provider.key_missing") from exc


def has_stored_key(runtime_root: Path) -> bool:
    """Presence only — the bytes are never read for a status check."""
    return key_path(runtime_root).is_file()


def configure_provider(runtime_root: Path, vault_id: str, *,
                       provider_type: str, base_url: str, model: str,
                       api_key: bytes | None) -> dict:
    """Store the config entry; the optional key goes to the key file.

    api_key=None keeps any stored key (endpoint/model-only update).
    The legacy Keychain item from pre-KEYSTORE builds is removed
    best-effort; its failure never blocks a successful save.
    """
    if provider_type not in PROVIDER_TYPES:
        raise ValueError(f"unsupported provider type: {provider_type}")
    record = {
        "config_version": CONFIG_VERSION,
        "provider_type": provider_type,
        "base_url": base_url,
        "model": model,
    }
    if api_key is not None:
        set_stored_key(runtime_root, api_key)
        try:
            delete_key(key_account(vault_id))
        except KeychainError:
            pass  # no legacy item, or it belongs to another build
    path = config_path(runtime_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return record


def clear_provider(runtime_root: Path, vault_id: str) -> dict:
    """Remove config + key file; `doctor` then reports unconfigured."""
    path = config_path(runtime_root)
    existed = path.is_file()
    if existed:
        path.unlink()
    key_existed = has_stored_key(runtime_root)
    if key_existed:
        key_path(runtime_root).unlink()
    deleted = False
    try:
        deleted = delete_key(key_account(vault_id))
    except KeychainError:
        pass
    return {"config_removed": existed, "key_removed": key_existed or deleted}


def read_provider(runtime_root: Path, vault_id: str) -> dict | None:
    """Config + key_present; the key itself never crosses this boundary."""
    path = config_path(runtime_root)
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    needs_key = record.get("provider_type") == "openai-compat"
    key_present = has_stored_key(runtime_root)
    return {**record, "key_present": key_present,
            "ready": (key_present or not needs_key)}


def build_config(runtime_root: Path, vault_id: str,
                 timeout_s: float = 30.0) -> ProviderConfig:
    """Adapter config from the stored entry; secret read at call time."""
    stored = read_provider(runtime_root, vault_id)
    if stored is None:
        raise RuntimeError("provider.unconfigured")
    secret = None
    if stored["provider_type"] == "openai-compat":
        def secret() -> bytes:
            return get_stored_key(runtime_root)
    return ProviderConfig(
        provider_type=stored["provider_type"],
        base_url=stored["base_url"],
        model=stored["model"],
        secret=secret,
        timeout_s=timeout_s,
    )
