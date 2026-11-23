"""LOCAL-P0-B BYOK live verification harness (POC-only) — OD-P0-B-LOCAL-01.

Exercises B-16 and B-29..B-34 (including B-33b and the budget-capped
success B-30/B-34) against the Owner's OpenAI-compatible endpoint through
the ONE production adapter (providers/openai_compat.py). Never raw HTTP.

Key handling: the key is read ONLY from the macOS Keychain (service
com.neral.local, account provider-<vault_id>) at call time via
providers.config.build_config; it never passes through argv, env, files,
or logs, and never appears in the receipt (B-27/B-33 zero-leak contract).

Budget: exactly ONE billed completion (B-30) per run, per the OD cap. The
ledger refuses any further billed call (B-34 proves the refusal without a
second call). /v1/models discovery (B-29), the 401 probe (B-31, a
deliberately invalid key — not the stored one), and the invalid-model
probe (B-32) are non-billed control-plane calls those checks require.

Usage:
  PYTHONPATH=. .venv/bin/python poc/phase0/B-release/byok_live_verify.py \
    [--vault ~/Documents/Neral] \
    [--runtime-root "$HOME/Library/Application Support/Neral Local/runtime"] \
    --out /tmp/byok-live-receipt.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from providers.config import (  # noqa: E402
    build_config, config_path, key_account, read_provider,
)
from providers.openai_compat import (  # noqa: E402
    ProviderConfig, ProviderError, chat_completion, list_models,
)


def _stored_secret(vault_id: str):
    """Secret source reading the Keychain at call time (never cached)."""

    def secret() -> bytes:
        from apps.core.neral_core.keychain import get_key

        return get_key(key_account(vault_id))

    return secret

OD_LOCAL = "OD-P0-B-LOCAL-01"
DEFAULT_VAULT = Path.home() / "Documents" / "Neral"
DEFAULT_RUNTIME = Path.home() / "Library/Application Support/Neral Local/runtime"
INVALID_KEY_PROBE = b"neral-byok-invalid-key-probe"  # never the stored key
INVALID_MODEL_PROBE = "neral-invalid-model-probe"
SUCCESS_PROMPT = "Reply with exactly one word: ready"


class BudgetLedger:
    """OD-P0-B-LOCAL-01 cap: at most `cap` billed calls per live run."""

    def __init__(self, cap: int = 1) -> None:
        self.cap = cap
        self.billed = 0
        self.usage_records: list[dict] = []

    def authorize(self) -> tuple[bool, str]:
        if self.billed >= self.cap:
            return False, (f"budget.exceeded: billed {self.billed}/{self.cap} "
                           f"authorized by {OD_LOCAL}; stopping immediately")
        return True, f"authorized ({self.cap - self.billed} remaining)"

    def record(self, usage: dict) -> None:
        self.billed += 1
        self.usage_records.append(usage)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", default=str(DEFAULT_VAULT))
    ap.add_argument("--runtime-root", default=str(DEFAULT_RUNTIME))
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    vault_root = Path(args.vault).expanduser()
    runtime_root = Path(args.runtime_root).expanduser()
    receipt: dict = {"check": "BYOK-LIVE", "od_reference": OD_LOCAL,
                     "vault_root": str(vault_root), "runtime_root":
                     str(runtime_root), "checks": {}, "ok": False}
    surfaces: list[tuple[str, bytes]] = []  # (name, bytes) for the B-33b scan
    trace: list[dict] = []

    def emit(cid: str, entry: dict) -> None:
        receipt["checks"][cid] = entry
        print(f"{cid}: {'ok' if entry.get('ok') else 'FAIL'}")

    # ---- resolve the Vault + stored provider entry ----
    try:
        vault_id = json.loads(
            (vault_root / "vault.json").read_bytes()).get("vault_id")
    except (OSError, ValueError):
        vault_id = None
    if not vault_id:
        receipt["error"] = "byok.vault_uninitialized"
        Path(args.out).write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps(receipt, indent=2))
        return 1
    receipt["vault_id"] = vault_id
    stored = read_provider(runtime_root, vault_id)
    if stored is None:
        receipt["error"] = "byok.provider_unconfigured"
        receipt["detail"] = (f"run `neral config` with --vault "
                             f"{vault_root} and --runtime-root "
                             f"{runtime_root} first")
        Path(args.out).write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps(receipt, indent=2))
        return 1

    # ---- B-16: config entry (endpoint/model/type + Keychain presence) ----
    provider_json = config_path(runtime_root).read_text(encoding="utf-8")
    surfaces.append(("provider.json", provider_json.encode()))
    b16 = {
        "ok": (stored.get("provider_type") == "openai-compat"
               and bool(stored.get("base_url")) and bool(stored.get("model"))
               and stored.get("key_present") is True),
        "provider_type": stored.get("provider_type"),
        "base_url": stored.get("base_url"),
        "model": stored.get("model"),
        "key_present": stored.get("key_present"),
        "key_source": (f"macOS Keychain com.neral.local "
                       f"(account {key_account(vault_id)})"),
        "key_in_provider_json": "key" not in provider_json.lower(),
    }
    emit("B-16", b16)
    if not b16["ok"]:
        receipt["error"] = "byok.config_entry_invalid"
        Path(args.out).write_text(json.dumps(receipt, indent=2) + "\n")
        return 1

    base_url, model = stored["base_url"], stored["model"]
    ledger = BudgetLedger(cap=1)

    # ---- B-29: endpoint reachability + model discovery (unbilled) ----
    try:
        t0 = time.monotonic()
        models = list_models(build_config(runtime_root, vault_id,
                                          timeout_s=30.0))
        b29 = {"ok": model in models, "models_discovered": len(models),
               "target_model_present": model in models,
               "elapsed_s": round(time.monotonic() - t0, 2)}
    except ProviderError as exc:
        b29 = {"ok": False, "error": exc.code, "detail": exc.detail}
    surfaces.append(("b29-error", (b29.get("detail") or "").encode()))
    emit("B-29", b29)

    # ---- B-30: the single budget-capped billed success ----
    authorized, why = ledger.authorize()
    b30: dict = {"ok": False, "authorized": authorized, "authorization": why}
    if authorized:
        try:
            t0 = time.monotonic()
            result = chat_completion(
                build_config(runtime_root, vault_id, timeout_s=120.0),
                SUCCESS_PROMPT)
            usage = result.get("usage") or {}
            b30.update({
                "ok": bool(result.get("content")),
                "completion_prefix": (result.get("content") or "")[:40],
                "usage": usage, "request_mode": result.get("request_mode"),
                "elapsed_s": round(time.monotonic() - t0, 2),
                "billed": True,
            })
            ledger.record(usage)
        except ProviderError as exc:
            b30.update({"error": exc.code, "detail": exc.detail,
                        "billed": False})
            surfaces.append(("b30-error", f"{exc.code}: {exc.detail}".encode()))
    emit("B-30", b30)

    # ---- B-31: 401 with a deliberately invalid key (unbilled, no retry) ----
    invalid_config = ProviderConfig(
        provider_type="openai-compat", base_url=base_url, model=model,
        secret=lambda: INVALID_KEY_PROBE, timeout_s=30.0,
        instrument=lambda entry: trace.append(entry))
    calls_before = sum(1 for e in trace if e.get("stage") == "provider_call")
    try:
        chat_completion(invalid_config, SUCCESS_PROMPT)
        b31 = {"ok": False, "error": "expected provider.auth_failed"}
    except ProviderError as exc:
        calls_after = sum(1 for e in trace
                          if e.get("stage") == "provider_call")
        b31 = {"ok": exc.code == "provider.auth_failed",
               "mapped_code": exc.code, "http_status": exc.status,
               "retryable": exc.retryable,
               "single_attempt_no_retry": calls_after - calls_before == 1}
        surfaces.append(("b31-error", f"{exc.code}: {exc.detail}".encode()))
    emit("B-31", b31)

    # ---- B-32: invalid model with the real key (unbilled, no fallback) ----
    invalid_model_config = ProviderConfig(
        provider_type="openai-compat", base_url=base_url,
        model=INVALID_MODEL_PROBE,
        secret=_stored_secret(vault_id),
        timeout_s=30.0,
        instrument=lambda entry: trace.append(entry))
    try:
        chat_completion(invalid_model_config, SUCCESS_PROMPT)
        b32 = {"ok": False, "error": "expected an explicit model error"}
    except ProviderError as exc:
        b32 = {"ok": exc.code in ("provider.model_not_found",
                                  "provider.http_error")
               and (exc.status or 400) // 100 == 4,
               "mapped_code": exc.code, "http_status": exc.status,
               "silent_fallback": False,
               "probe_model": INVALID_MODEL_PROBE}
        surfaces.append(("b32-error", f"{exc.code}: {exc.detail}".encode()))
    emit("B-32", b32)

    # ---- B-34: budget boundary — second billed call refused, usage kept ----
    again, refusal = ledger.authorize()
    b34 = {"ok": (again is False and ledger.billed <= ledger.cap
                  and len(ledger.usage_records) == ledger.billed),
           "second_billed_call_authorized": again, "refusal": refusal,
           "billed_calls_total": ledger.billed,
           "usage_records": ledger.usage_records,
           "cap": f"{OD_LOCAL}: exactly one budget-capped billed success"}
    emit("B-34", b34)

    # ---- B-33b: zero-leak scan over every surface this run produced ----
    from apps.core.neral_core.keychain import get_key

    try:
        key_bytes = _stored_secret(vault_id)()
    except Exception as exc:  # noqa: BLE001 — KeychainError shape varies
        receipt["error"] = f"byok.keychain_read_failed: {exc}"
        Path(args.out).write_text(json.dumps(receipt, indent=2) + "\n")
        return 1
    surfaces.extend([
        ("adapter-trace", json.dumps(trace).encode()),
        ("receipt-prewrite", json.dumps(receipt).encode()),
        ("b30-content", (receipt["checks"].get("B-30", {})
                         .get("completion_prefix") or "").encode()),
    ])
    hits = [name for name, data in surfaces
            if key_bytes and key_bytes in data]
    b33b = {"ok": not hits, "hits": hits,
            "surfaces_scanned": [name for name, _ in surfaces],
            "key_material_source": "macOS Keychain (in-memory compare only)"}
    emit("B-33b", b33b)
    key_bytes = None  # drop the only in-memory copy

    receipt["call_ledger"] = {
        "billed": ledger.billed, "cap": ledger.cap,
        "unbilled_control_plane": 3,
        "unbilled_detail": ("B-29 models discovery, B-31 invalid-key 401 "
                            "probe, B-32 invalid-model 4xx probe"),
    }
    receipt["adapter"] = "providers.openai_compat"
    receipt["ok"] = all(c.get("ok") for c in receipt["checks"].values())

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2) + "\n")
    # post-write scan: the artifact on disk must not carry the key either
    disk_hits = out.read_bytes().count(_stored_secret(vault_id)())
    receipt["b33b_postwrite_disk_hits"] = disk_hits
    if disk_hits:
        receipt["ok"] = False
        out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"ok": receipt["ok"], "out": str(out),
                      "checks": {k: v.get("ok")
                                 for k, v in receipt["checks"].items()}}))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
