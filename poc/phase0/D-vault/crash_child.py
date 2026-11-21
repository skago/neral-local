"""POC-only crash child: install a fault hook at one named seam, run one
vault operation, and die at the seam (os._exit(137)) or pause there.

Exit codes: 0 = operation completed; 3 = VaultError (locked/corrupt/full);
137 = died at the requested seam; 2 = usage error.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))


import importlib.util as _ilu
from pathlib import Path as _P

_spec = _ilu.spec_from_file_location(
    "poc_d_vault_poc_imports", _P(__file__).resolve().parent / "poc_imports.py")
_poc = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_poc)
load = _poc.load

from storage.filesystem.neral_vault import faults  # noqa: E402
from storage.filesystem.neral_vault.coordinator import append_decision_event  # noqa: E402
from storage.filesystem.neral_vault.errors import VaultError  # noqa: E402
from storage.filesystem.neral_vault.recovery import classify_or_recover  # noqa: E402
from storage.filesystem.neral_vault.vault import Vault  # noqa: E402


def make_ledger_provider(ledger_path: str):
    fake = load('fake_provider')
    return fake.FakeProvider(ledger_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--op", choices=("append", "recover"), required=True)
    parser.add_argument("--vault", required=True)
    parser.add_argument("--decision", default="d-main")
    parser.add_argument("--payload", default=None)
    parser.add_argument("--payload-file", default=None)
    parser.add_argument("--event-type", default="note_added")
    parser.add_argument("--key", default=None)
    parser.add_argument("--fault", default=None)
    parser.add_argument("--pause-at", default=None)
    parser.add_argument("--pause-ms", type=int, default=1500)
    parser.add_argument("--provider-ledger", default=None)
    parser.add_argument("--provider-fail", action="store_true")
    parser.add_argument("--provider-delay-ms", type=int, default=0)
    parser.add_argument("--enospc-at", default=None, help="POC-only deterministic StorageFull injection at this durable boundary")
    args = parser.parse_args()

    def hook(name: str) -> None:
        if args.fault and name == args.fault:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(137)
        if args.pause_at and name == args.pause_at:
            time.sleep(args.pause_ms / 1000)

    if args.payload is None:
        if args.payload_file:
            args.payload = Path(args.payload_file).read_text()
        else:
            args.payload = '{"note": "matrix"}'

    faults.install(hook)

    if args.enospc_at:
        load("enospc_inject").install(args.enospc_at)

    vault = Vault.open(Path(args.vault))
    try:
        if args.op == "recover":
            report = classify_or_recover(vault, args.decision)
            print(json.dumps({"ok": True, "report": report}, ensure_ascii=False))
            return 0
        provider = None
        if args.provider_ledger:
            provider = make_ledger_provider(args.provider_ledger)
            if args.provider_fail:
                provider.fail_next()
            if args.provider_delay_ms:
                provider.delay_next(args.provider_delay_ms)
        result = append_decision_event(
            vault,
            decision_id=args.decision,
            event_type=args.event_type,
            payload=json.loads(args.payload),
            idempotency_key=args.key,
            provider_call=provider,
        )
        print(json.dumps({
            "ok": True,
            "appended": result["appended"],
            "idempotent_replay": result["idempotent_replay"],
            "event": result["event"],
        }, ensure_ascii=False))
        return 0
    except VaultError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "detail": exc.detail,
                          "fields": getattr(exc, "fields", {})}, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    sys.exit(main())
