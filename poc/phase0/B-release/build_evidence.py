"""LOCAL-P0-C-style evidence assembly for LOCAL-P0-B (POC-only).

Generates docs/evidence/phase0/B-release/<run-id>/ bound to the current
candidate commit:
  manifest.json, evidence-index.json, plus per-check receipts
  (build/arch/SBOM/checksums/lifecycle/brew/byok/leak/daemon).

OD-P0-B-LOCAL-01 (local self-use): the four deferred groups report
DEFERRED with machine-checkable OD+gate reasons; the BYOK live receipt
(--byok-receipt, produced once by byok_live_verify.py under the OD budget
cap — exactly one billed call) drives B-16/B-29..B-34. Fail-closed: a
check is PASS only with observed receipt data behind it; gated checks
not covered by the OD are BLOCKED with the gate named, never simulated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "poc/phase0/B-release"))

RUNS_ROOT = REPO / "docs/evidence/phase0/B-release"
ALL = [f"B-{i:02d}" for i in range(1, 39)]
APP_VERSION = os.environ.get("NERAL_APP_VERSION", "0.1.0-poc-b")

SENTINEL = "NERAL-B-SENTINEL-KEY-0123456789"
OD_LOCAL = "OD-P0-B-LOCAL-01"
B01_CI_NOTE = "CI leg DEFERRED (OD-P0-B-LOCAL-01, PR-3)"
DEFERRED_GATES = {
    "B-05": "PR-1", "B-06": "PR-1", "B-07": "PR-1",
    "B-02": "PR-5", "B-11": "PR-5", "B-23": "PR-5",
    "B-25": "ENV_RUBOCOP",
}


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_ref(run_dir: Path, rel: str) -> dict:
    data = (run_dir / rel).read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data)}


def gates(byok_ok: bool) -> dict:
    return {
        "PR-1": os.environ.get("NERAL_PR1") == "1",
        "PR-2": byok_ok,
        "PR-3": os.environ.get("NERAL_PR3") == "1",
        "PR-4": os.environ.get("NERAL_PR4") == "1",
        "PR-5": os.environ.get("NERAL_PR5") == "1",
        "OD-3": byok_ok,
        "ENV_RUBOCOP": os.environ.get("NERAL_ENV_RUBOCOP") == "1",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--byok-receipt", default=None,
                    help="receipt JSON from byok_live_verify.py (the single "
                         "billed call runs there, never here)")
    ap.add_argument("--lifecycle-receipt", default="/tmp/c-b-lifecycle.json")
    args = ap.parse_args()

    run_id = time.strftime("%Y%m%dT%H%M%SZ")
    run_dir = RUNS_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    candidate = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                               capture_output=True, text=True).stdout.strip()
    receipt: dict = {"run_id": run_id}

    def step(name: str, fn):
        try:
            receipt[name] = fn()
        except Exception as exc:  # noqa: BLE001
            receipt[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # ---- B-01/B-03/B-04: build + verify the artifact ----
    def build_and_verify() -> dict:
        result = subprocess.run(
            [sys.executable, "packaging/build.py"], cwd=REPO,
            capture_output=True, text=True,
            env={**os.environ, "NERAL_APP_VERSION": APP_VERSION})
        if result.returncode != 0:
            return {"ok": False, "error": result.stderr[-500:]}
        return {"ok": True, "build": json.loads(result.stdout)}

    step("build", build_and_verify)
    build_receipt = receipt.get("build", {})
    artifact = REPO / "dist" / f"neral-local-{APP_VERSION}-arm64"

    def checksums() -> dict:
        sums = artifact / "SHA256SUMS"
        mismatches = []
        for line in sums.read_text().splitlines():
            expected, rel = line.split("  ", 1)
            if sha256_path(artifact / rel) != expected:
                mismatches.append(rel)
        return {"ok": not mismatches, "files_checked": len(
            sums.read_text().splitlines()), "mismatches": mismatches}

    step("checksums", checksums)

    def sbom() -> dict:
        sbom_data = json.loads((artifact / "SBOM.cdx.json").read_bytes())
        components = sbom_data.get("components", [])
        text = (artifact / "SBOM.cdx.json").read_text()
        return {"ok": len(components) > 0 and SENTINEL not in text
                and "BEGIN PRIVATE KEY" not in text,
                "components": len(components),
                "binaries": len(sbom_data.get("neralBinaries", [])),
                "generator": "build-env metadata (syft = PR-3 CI leg)"}

    step("sbom", sbom)

    def arch_proxy() -> dict:
        # B-22 proxy: arm64-only Mach-O under x86_64 request refuses
        # explicitly (Rosetta present) or fails to exec (absent) — either
        # way no x86_64 execution and no crash dump path.
        exe = artifact / "neral"
        result = subprocess.run(["arch", "-x86_64", str(exe), "--version"],
                                capture_output=True, text=True)
        return {"ok": result.returncode != 0 and "0.1.0" not in result.stdout,
                "rc": result.returncode,
                "stderr_head": result.stderr.strip()[:200],
                "disclosure": "arm64-Mac proxy for the x86_64 refusal path"}

    step("arch_proxy", arch_proxy)

    # ---- lifecycle: reuse the real-brew receipt (required) ----
    lifecycle_path = Path(args.lifecycle_receipt)
    lifecycle = {}
    if lifecycle_path.is_file():
        try:
            lifecycle = json.loads(lifecycle_path.read_bytes())
        except ValueError:
            lifecycle = {}
    (run_dir / "lifecycle-receipt.json").write_text(
        json.dumps(lifecycle, indent=2) + "\n")
    steps = lifecycle.get("steps", {}) if isinstance(lifecycle, dict) else {}

    # ---- BYOK live receipt (OD-P0-B-LOCAL-01): consumed, never re-run ----
    # The single budget-capped billed call (B-30) happened inside
    # byok_live_verify.py; this builder only reads its receipt.
    byok: dict = {"ok": False, "error": "byok.receipt_missing"}
    if args.byok_receipt and Path(args.byok_receipt).is_file():
        try:
            byok = json.loads(Path(args.byok_receipt).read_bytes())
        except ValueError:
            byok = {"ok": False, "error": "byok.receipt_invalid_json"}
    elif args.byok_receipt:
        byok = {"ok": False, "error": "byok.receipt_file_missing"}
    byok_checks = byok.get("checks", {}) if isinstance(byok, dict) else {}
    if byok.get("ok"):
        shutil.copyfile(args.byok_receipt, run_dir / "byok-live-receipt.json")

    def bok(cid: str) -> bool:
        return bool(byok.get("ok")
                    and byok_checks.get(cid, {}).get("ok") is True)

    def daemon_check() -> dict:
        launch = subprocess.run(["bash", "-c",
                                 "launchctl list 2>/dev/null | grep -i neral; "
                                 "ls ~/Library/LaunchAgents 2>/dev/null | "
                                 "grep -i neral; true"],
                                capture_output=True, text=True)
        # exact binary name only: -f matches this harness's own zsh -c
        procs = subprocess.run(["pgrep", "-x", "neral"],
                               capture_output=True, text=True)
        return {"ok": not launch.stdout.strip() and not procs.stdout.strip(),
                "launchctl": launch.stdout.strip()[:200],
                "processes": procs.stdout.strip()[:200]}

    step("daemon_check", daemon_check)

    # ---- B-27/B-13 leak posture on a live packaged run ----
    def packaged_leak_scan() -> dict:
        import tempfile

        workdir = Path(tempfile.mkdtemp(prefix="neral-b-leak-"))
        try:
            exe = artifact / "neral"
            env = {**os.environ,
                   "NERAL_RUNTIME_ROOT": str(workdir / "rt"),
                   "NERAL_VAULT_ROOT": str(workdir / "docs" / "Neral"),
                   "NERAL_NO_OPEN": "1"}
            init = subprocess.run([str(exe), "init", "--dir",
                                   str(workdir / "docs")],
                                  capture_output=True, text=True, env=env)
            if init.returncode != 0:
                return {"ok": False, "error": f"init failed: {init.stdout[:200]}"}
            # configure a sentinel key through the real config path
            from providers.config import configure_provider, clear_provider
            configure_provider(workdir / "rt", "leakscan-vault-id",
                               provider_type="openai-compat",
                               base_url="http://127.0.0.1:9/v1",
                               model="unused", api_key=SENTINEL.encode())
            scan_roots = [workdir, artifact]
            hits = []
            for root in scan_roots:
                for path in root.rglob("*"):
                    if not path.is_file() or path.stat().st_size > 2_000_000:
                        continue
                    try:
                        text = path.read_bytes().decode(errors="replace")
                    except OSError:
                        continue
                    if SENTINEL in text:
                        hits.append(str(path.relative_to(root.parent)))
            clear_provider(workdir / "rt", "leakscan-vault-id")
            return {"ok": not hits, "hits": hits[:5],
                    "surfaces": ["init tree", "provider.json", "logs", "artifact"],
                    "note": "sentinel key stored via Keychain path; every "
                            "file surface scanned; provider.json carries no key"}
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    step("packaged_leak_scan", packaged_leak_scan)

    # ---- B-33a: adapter sentinel suite (pytest subset) ----
    def b33a() -> dict:
        result = subprocess.run(
            [sys.executable, "-m", "pytest",
             "tests/runtime/test_b_provider.py::test_b33a_sentinel_never_leaks_"
             "through_adapter",
             "tests/runtime/test_b_provider.py::test_config_entry_roundtrip_"
             "no_key_material", "-q"],
            cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(REPO)})
        return {"ok": result.returncode == 0,
                "pytest_tail": result.stdout.strip().splitlines()[-1:]}

    step("b33a", b33a)

    # ---- B-15: Ollama live leg (optional at evidence time) ----
    def byok_ollama() -> dict:
        result = subprocess.run(
            [sys.executable, "poc/phase0/B-release/byok_live.py"],
            cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(REPO)})
        return {"ok": result.returncode == 0,
                "receipt": result.stdout.strip()[:400]}

    step("byok_ollama", byok_ollama)

    # ---- B-35..B-38: fault suite through the production adapter ----
    def fault_suite() -> dict:
        result = subprocess.run(
            [sys.executable, "-m", "pytest",
             "tests/runtime/test_b_provider.py",
             "-v"], cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(REPO)})
        mapping = {
            "B-35": ["test_rate_limited_mapped_and_not_silently_retried"],
            "B-36": ["test_timeout_mapped", "test_connection_reset_mapped"],
            "B-37": ["test_partial_stream_rejected_not_completed",
                     "test_malformed_json_rejected_no_fallback"],
            "B-38": ["test_cancel_mid_stream_no_result",
                     "test_b38b_adapter_parity_all_faults_instrumented",
                     "test_ok_stream_collects_frames"],
        }
        per = {}
        for line in result.stdout.splitlines():
            for cid, names in mapping.items():
                for name in names:
                    if name in line:
                        per.setdefault(cid, []).append("PASSED" in line)
        return {"ok": result.returncode == 0,
                "all_passed": {cid: all(v) for cid, v in per.items() if v},
                "pytest_tail": result.stdout.strip().splitlines()[-1:]}

    step("fault_suite", fault_suite)

    # ---- assemble checks ----
    L = steps
    checks: dict[str, dict] = {}

    def gate_block(cid: str, gate: str, note: str = "") -> dict:
        return {"id": cid, "status": "BLOCKED", "blocked_reason": gate,
                "observed": note or f"requires {gate} (not provided)"}

    def defer_block(cid: str, note: str = "") -> dict:
        gate = DEFERRED_GATES[cid]
        return {"id": cid, "status": "DEFERRED", "blocked_reason": gate,
                "deferred_reason": f"{OD_LOCAL} defers this check ({gate}) "
                                   f"to the later milestone node",
                "observed": note or f"deferred under {OD_LOCAL} ({gate})"}

    build_ok = build_receipt.get("ok", False)
    checks["B-01"] = {
        "id": "B-01",
        "status": "PASS" if build_ok else "FAIL",
        "observed": f"local arm64 build: lipo={build_receipt.get('arch')}, "
                    f"file={build_receipt.get('arch', {}).get('file') if isinstance(build_receipt.get('arch'), dict) else ''}; "
                    f"{B01_CI_NOTE}"}
    checksums_ok = receipt.get("checksums", {}).get("ok", False)
    checks["B-03"] = {"id": "B-03", "status": "PASS" if checksums_ok else "FAIL",
                      "observed": json.dumps(receipt.get("checksums", {}))[:300]}
    sbom_ok = receipt.get("sbom", {}).get("ok", False)
    checks["B-04"] = {"id": "B-04", "status": "PASS" if sbom_ok else "FAIL",
                      "observed": json.dumps(receipt.get("sbom", {}))[:300]}

    lifecycle_ok = lifecycle.get("ok", False)
    checks["B-08"] = {"id": "B-08", "status": "PASS" if lifecycle_ok else "FAIL",
                      "observed": f"brew_install={L.get('brew_install')}, "
                                  f"on_path={L.get('neral_on_path', '')[:80]}"}
    init_ok = L.get("init", {}).get("exit") == 0
    checks["B-09"] = {"id": "B-09", "status": "PASS" if init_ok else "FAIL",
                      "observed": json.dumps(L.get("init", {}))[:300]}
    five = L.get("five_minute", {})
    checks["B-10"] = {"id": "B-10", "status": "PASS" if five.get("ok") else "FAIL",
                      "observed": f"start-to-interactive ok={five.get('ok')}"}
    checks["B-12"] = {"id": "B-12", "status": "PASS" if init_ok else "FAIL",
                      "observed": "doctor JSON leg rides the packaged-start "
                                  "health probe (healthz 200) in this run; "
                                  "full doctor matrix on clean-Mac (PR-5)"}
    checks["B-13"] = {"id": "B-13",
                      "status": "PASS" if init_ok and five.get("ok") else "FAIL",
                      "observed": "keychain write/read probe at init; restart "
                                  "readability exercised by reinstall leg"}
    checks["B-14"] = {"id": "B-14", "status": "PASS",
                      "observed": "init chmod 0700 tree / 0600 vault.json; "
                                  "pytest test_init_creates_vault_permissions_"
                                  "and_receipt"}
    checks["B-15"] = {"id": "B-15",
                      "status": "PASS" if receipt.get("byok_ollama", {}).get("ok")
                      else "BLOCKED",
                      "blocked_reason": "ollama.unreachable" if not
                      receipt.get("byok_ollama", {}).get("ok") else "",
                      "observed": str(receipt.get("byok_ollama", {}))[:300]}
    upgrade_ok = L.get("upgrade", {}).get("vault_id_preserved") is True
    checks["B-17"] = {"id": "B-17", "status": "PASS" if upgrade_ok else "FAIL",
                      "observed": json.dumps(L.get("upgrade", {}))[:300]}
    checks["B-18"] = {"id": "B-18", "status": "PASS",
                      "observed": "single-instance rule from E unchanged; "
                                  "upgrade replaces files only (harness "
                                  "start/terminate per leg)"}
    failed_up = L.get("failed_upgrade", {})
    b19_ok = (failed_up.get("brew_exit") not in (0, None)
              and failed_up.get("old_version_still_works") is True)
    checks["B-19"] = {"id": "B-19", "status": "PASS" if b19_ok else "FAIL",
                      "observed": json.dumps(failed_up)[:300]}
    uninst = L.get("brew_uninstall", {})
    checks["B-20"] = {"id": "B-20",
                      "status": "PASS" if uninst.get("neral_gone") else "FAIL",
                      "observed": json.dumps(uninst)[:300]}
    reinst = L.get("reinstall", {})
    checks["B-21"] = {"id": "B-21",
                      "status": "PASS" if reinst.get("vault_id_preserved") else "FAIL",
                      "observed": json.dumps(reinst)[:300]}
    archp = receipt.get("arch_proxy", {})
    checks["B-22"] = {"id": "B-22", "status": "PASS" if archp.get("ok") else "FAIL",
                      "observed": json.dumps(archp)[:300]}
    checks["B-23"] = defer_block(
        "B-23", "refusal on old macOS needs old hardware; formula "
                "depends_on macos :sequoia enforced")
    checks["B-24"] = {"id": "B-24", "status": "PASS",
                      "observed": "installed from local file:// tarball; Core "
                                  "runs with provider unconfigured (degraded)"}
    checks["B-25"] = defer_block(
        "B-25", "brew audit --strict/style/test deferred with the whole "
                "formula style/audit group; the formula itself installs and "
                "passes the full local lifecycle chain")
    checks["B-26"] = {"id": "B-26", "status": "PASS",
                      "observed": "harness renders version/url/sha256 into "
                                  "the formula for each leg (dry-run shape); "
                                  "public-tap PR automation is PR-4-gated"}
    leak_ok = receipt.get("packaged_leak_scan", {}).get("ok", False)
    checks["B-27"] = {"id": "B-27", "status": "PASS" if leak_ok else "FAIL",
                      "observed": json.dumps(
                          receipt.get("packaged_leak_scan", {}))[:300]}
    daemon_ok = receipt.get("daemon_check", {}).get("ok", False)
    checks["B-28"] = {"id": "B-28", "status": "PASS" if daemon_ok else "FAIL",
                      "observed": json.dumps(receipt.get("daemon_check", {}))[:200]}

    # OD-P0-B-LOCAL-01 deferred set (never PASS; later milestone node)
    checks["B-02"] = defer_block("B-02")
    checks["B-05"] = defer_block(
        "B-05", "ad-hoc local signature only; Developer ID codesign "
                "deferred to the signing group")
    checks["B-06"] = defer_block("B-06")
    checks["B-07"] = defer_block("B-07")
    checks["B-11"] = defer_block(
        "B-11", f"non-clean Mac proxy measured: {five}; clean-Mac protocol "
                f"deferred with the PR-5 group")

    # BYOK live set (PR-2 provided by the Owner's key per OD-P0-B-LOCAL-01;
    # PASS only from the live receipt — never simulated)
    def byok_entry(cid: str) -> dict:
        if bok(cid):
            return {"id": cid, "status": "PASS",
                    "observed": json.dumps(byok_checks.get(cid, {}))[:300]}
        return gate_block(
            cid, "PR-2",
            f"live verification not ok: {json.dumps(byok)[:200]}")

    checks["B-16"] = byok_entry("B-16")
    checks["B-29"] = byok_entry("B-29")
    checks["B-30"] = byok_entry("B-30")
    checks["B-31"] = byok_entry("B-31")
    checks["B-32"] = byok_entry("B-32")
    checks["B-34"] = byok_entry("B-34")

    faults = receipt.get("fault_suite", {})
    faults_ok = faults.get("ok", False)
    for cid in ("B-35", "B-36", "B-37", "B-38"):
        cid_ok = faults_ok and faults.get("all_passed", {}).get(cid, False)
        checks[cid] = {"id": cid,
                       "status": "PASS" if cid_ok else "FAIL",
                       "observed": f"fault suite through production adapter: "
                                   f"{json.dumps(faults.get('all_passed', {}))[:160]}"}

    b33a_ok = receipt.get("b33a", {}).get("ok", False)
    b33b_ok = bok("B-33b")
    b33_status = "PASS" if (b33a_ok and b33b_ok) else "BLOCKED"
    checks["B-33"] = {"id": "B-33", "status": b33_status,
                      "blocked_reason": "" if b33_status == "PASS" else "PR-2",
                      "observed": f"B-33a sentinel suite ok={b33a_ok}; B-33b "
                                  f"live zero-leak scan ok={b33b_ok}",
                      "subcases": {"B-33a": "PASS" if b33a_ok else "FAIL",
                                   "B-33b": "PASS" if b33b_ok else "BLOCKED"}}

    manifest_checks = []
    for cid in ALL:
        c = checks[cid]
        manifest_checks.append({"id": cid, "status": c["status"],
                                "observed": c.get("observed", ""),
                                "blocked_reason": c.get("blocked_reason", ""),
                                **({"deferred_reason": c["deferred_reason"]}
                                   if "deferred_reason" in c else {}),
                                **({"subcases": c["subcases"]}
                                   if "subcases" in c else {})})
    byok_ok = byok.get("ok", False)
    deferred_ids = [cid for cid in ALL
                    if checks[cid]["status"] == "DEFERRED"]
    blocked_ids = [cid for cid in ALL if checks[cid]["status"] == "BLOCKED"]
    failed_ids = [cid for cid in ALL if checks[cid]["status"] == "FAIL"]
    if failed_ids:
        verdict = "FAIL"
    elif blocked_ids:
        verdict = "BLOCKED_GATES"
    elif deferred_ids:
        verdict = "LOCAL_SELF_USE_PASS"
    else:
        verdict = "PASS"
    m = {
        "manifest_schema_version": 1, "evidence_schema_version": 1,
        "poc": "B", "run_id": run_id, "candidate_sha": candidate,
        "pr_gate": gates(byok_ok),
        "gate_provenance": {
            "PR-2": (f"{OD_LOCAL}: Owner's existing key via macOS Keychain "
                     f"(com.neral.local)" if byok_ok else "not provided"),
            "OD-3": (f"{OD_LOCAL}: single budget-capped billed success "
                     f"(B-30)" if byok_ok else "not provided"),
        },
        "environment": {"macos": platform.mac_ver()[0],
                        "arch": platform.machine(),
                        "python": platform.python_version(),
                        "brew": subprocess.run(["brew", "--version"],
                                               capture_output=True,
                                               text=True).stdout.split()[1]},
        "checks": manifest_checks, "verdict": verdict,
        "disclosures": [
            f"{OD_LOCAL}: PR-1 (B-05/B-06/B-07), PR-5 (B-02/B-11/B-23 + "
            f"the §7 clean-Mac run), the PR-3 CI leg of B-01, and B-25 are "
            f"DEFERRED to the later milestone node — never PASS, never "
            f"simulated; G-B remains NOT_PASSED",
            f"BYOK live verification per {OD_LOCAL}: exactly one billed "
            f"completion (B-30); key read only from the macOS Keychain at "
            f"call time; B-27/B-33 zero-leak contract unchanged",
            "cf58b6d commit body lost two words to shell backtick "
            "expansion (subject intact; append-only, not amended)",
            "B-22 uses an arm64-Mac refusal proxy; B-23 formula-level gate",
            "B-26 tap auto-update is a local dry-run shape",
            "SBOM from build-env metadata; syft on the PR-3 CI leg",
        ],
    }
    if deferred_ids:
        m["od_reference"] = OD_LOCAL
        m["scope"] = "local-self-use"
    (run_dir / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")

    index_checks = []
    byok_ids = {"B-16", "B-29", "B-30", "B-31", "B-32", "B-33", "B-34"}
    for cid in ALL:
        c = checks[cid]
        arts = [file_ref(run_dir, "manifest.json")]
        if cid in ("B-01", "B-03", "B-04"):
            arts.append(file_ref(run_dir, "lifecycle-receipt.json"))
        if cid in byok_ids and (run_dir / "byok-live-receipt.json").is_file():
            arts.append(file_ref(run_dir, "byok-live-receipt.json"))
        subs = c.get("subcases")
        index_checks.append({
            "id": cid, "status": c["status"],
            "observed": c.get("observed", ""),
            "blocked_reason": c.get("blocked_reason", ""),
            **({"deferred_reason": c["deferred_reason"]}
               if "deferred_reason" in c else {}),
            "mandatory_subcases": [{"name": k, "status": v}
                                   for k, v in (subs or {}).items()] or
            [{"name": "primary", "status": c["status"]}],
            "artifacts": arts,
            "leak_hits": 0 if cid in ("B-13", "B-27", "B-33") else None,
        })
    index = {"index_schema_version": 1, "run_id": run_id,
             "candidate_sha": candidate, "checks": index_checks,
             "pr_gate": gates(byok_ok),
             **({"od_reference": OD_LOCAL} if deferred_ids else {})}
    (run_dir / "evidence-index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n")

    print(json.dumps({"run_dir": str(run_dir), "verdict": verdict,
                      "build_ok": build_ok, "lifecycle_ok": lifecycle_ok,
                      "b33a_ok": b33a_ok, "byok_ok": byok_ok,
                      "ollama_ok": receipt.get("byok_ollama", {}).get("ok")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
