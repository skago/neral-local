"""BYOK provider configuration (LOCAL-P0-B §4/§5.4).

The provider endpoint/model/type live in a JSON file under the runtime
root; the API key lives ONLY in the macOS Keychain (service
com.neral.local, account `provider-<vault_id>`). The config file never
contains key material; `read_provider` reports `key_present`, never the
key itself.
"""
from __future__ import annotations

import json
from pathlib import Path

from apps.core.neral_core.keychain import (
    KeychainError, delete_key, get_key, has_key, set_key,
)
from providers.openai_compat import PROVIDER_TYPES, ProviderConfig

CONFIG_VERSION = 1


def config_path(runtime_root: Path) -> Path:
    return Path(runtime_root) / "provider.json"


def key_account(vault_id: str) -> str:
    return f"provider-{vault_id}"


def configure_provider(runtime_root: Path, vault_id: str, *,
                       provider_type: str, base_url: str, model: str,
                       api_key: bytes | None) -> dict:
    """Store the config entry; the optional key goes to the Keychain only."""
    if provider_type not in PROVIDER_TYPES:
        raise ValueError(f"unsupported provider type: {provider_type}")
    record = {
        "config_version": CONFIG_VERSION,
        "provider_type": provider_type,
        "base_url": base_url,
        "model": model,
    }
    if api_key is not None:
        set_key(key_account(vault_id), api_key)
    path = config_path(runtime_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return record


def clear_provider(runtime_root: Path, vault_id: str) -> dict:
    """Remove config + keychain item; `doctor` then reports unconfigured."""
    path = config_path(runtime_root)
    existed = path.is_file()
    if existed:
        path.unlink()
    deleted = False
    try:
        deleted = delete_key(key_account(vault_id))
    except KeychainError as exc:
        if exc.code != "keychain.item_not_found":
            raise
    return {"config_removed": existed, "key_removed": deleted}


def read_provider(runtime_root: Path, vault_id: str) -> dict | None:
    """Config + key_present; the key itself never leaves the Keychain.

    Presence is checked attribute-only (no decryption, so no macOS
    authorization prompt on Settings/doctor loads). Any keychain error
    degrades to key_present=False with a stable `key_error` code — the
    read path never raises, so Settings/doctor/onboarding render an
    actionable "re-save your key" state instead of failing.
    """
    path = config_path(runtime_root)
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    key_error = None
    try:
        key_present = has_key(key_account(vault_id))
    except KeychainError as exc:
        key_present = False
        key_error = exc.code
    needs_key = record.get("provider_type") == "openai-compat"
    return {**record, "key_present": key_present, "key_error": key_error,
            "ready": (key_present or not needs_key)}


def build_config(runtime_root: Path, vault_id: str,
                 timeout_s: float = 30.0) -> ProviderConfig:
    """Adapter config from the stored entry; secret fetched at call time."""
    stored = read_provider(runtime_root, vault_id)
    if stored is None:
        raise RuntimeError("provider.unconfigured")
    secret = None
    if stored["provider_type"] == "openai-compat":
        def secret() -> bytes:
            return get_key(key_account(vault_id))
    return ProviderConfig(
        provider_type=stored["provider_type"],
        base_url=stored["base_url"],
        model=stored["model"],
        secret=secret,
        timeout_s=timeout_s,
    )
