"""LOCAL-P0-B lifecycle harness (POC-only, §B5/§8.9 scripted leg).

Real Homebrew runs against a LOCAL test tap (PR-4 not required):
  install -> init -> start -> first-interactive timing (B-11)
  -> upgrade v1->v2 (B-17, Vault preserved) -> failed upgrade (B-19)
  -> uninstall (B-20) -> reinstall (B-21).

Codesign/notarization legs stay BLOCKED (PR-1); the tarball is ad-hoc
signed for local runs and this is disclosed in the receipt.

Usage: uv run --frozen python poc/phase0/B-release/lifecycle_harness.py \
         [--workdir DIR] [--keep]
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FORMULA_TEMPLATE = REPO / "packaging/homebrew/neral-local.rb"
V1 = "0.1.0-poc-b"
V2 = "0.1.1-poc-b"
TAP_NAME = "neral-local/tap"  # brew taps need <user>/<repo>
FORMULA = "neral-local"


def run(cmd: list[str], env: dict | None = None, **kw) -> subprocess.CompletedProcess:
    merged = {**os.environ, "NERAL_NO_OPEN": "1",
              "PATH": os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin")}
    if env:
        merged.update(env)
    result = subprocess.run(cmd, capture_output=True, text=True, env=merged, **kw)
    return result


def shasum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_version(version: str, workdir: Path) -> tuple[Path, Path]:
    """Build one frozen version; return (artifact_dir, tarball)."""
    receipt = run([sys.executable, "packaging/build.py"],
                  cwd=REPO, env={**os.environ, "NERAL_APP_VERSION": version})
    if receipt.returncode != 0:
        raise RuntimeError(f"build failed for {version}: {receipt.stderr[-800:]}")
    artifact = REPO / "dist" / f"neral-local-{version}-arm64"
    tarball = workdir / f"neral-local-{version}-arm64.tar.gz"
    subprocess.run(["tar", "-czf", str(tarball), "-C", str(artifact.parent),
                    artifact.name], check=True)
    return artifact, tarball


def formula_text(version: str, tarball: Path) -> str:
    text = FORMULA_TEMPLATE.read_text(encoding="utf-8")
    return (text.replace("0.1.0-poc-b", version)
                .replace("REPLACE_WITH_TARBALL", str(tarball))
                .replace("REPLACE_WITH_SHA256", shasum(tarball)))


def brew(*args: str) -> subprocess.CompletedProcess:
    return run(["brew", *args])


def neral_env(workdir: Path) -> dict:
    return {
        "NERAL_NO_OPEN": "1",
        "NERAL_RUNTIME_ROOT": str(workdir / "rt"),
        "NERAL_VAULT_ROOT": str(workdir / "docs" / "Neral"),
    }


def first_interactive(workdir: Path, deadline_s: float = 300) -> dict:
    """Scripted B-11 leg: start the installed Core, poll /healthz."""
    neral = shutil.which("neral")
    started = time.monotonic()
    proc = subprocess.Popen(
        [neral, "start"], cwd=workdir, env={**os.environ, **neral_env(workdir)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while time.monotonic() - started < deadline_s:
            # descriptor file: instance.json in the runtime root
            desc_path = workdir / "rt" / "instance.json"
            if desc_path.is_file():
                try:
                    port = json.loads(desc_path.read_bytes()).get("port")
                except ValueError:
                    port = None
                if port:
                    try:
                        with urllib.request.urlopen(
                                f"http://127.0.0.1:{port}/healthz", timeout=2) as r:
                            if r.status == 200:
                                return {"ok": True, "elapsed_s": round(
                                    time.monotonic() - started, 2), "port": port}
                    except Exception:
                        pass
            if proc.poll() is not None:
                return {"ok": False, "error": f"start exited {proc.returncode}"}
            time.sleep(0.3)
        return {"ok": False, "error": "five-minute deadline exceeded"}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def vault_id(workdir: Path) -> str | None:
    path = workdir / "docs" / "Neral" / "vault.json"
    if not path.is_file():
        return None
    return json.loads(path.read_bytes()).get("vault_id")


def main(argv: list[str]) -> int:
    keep = "--keep" in argv
    workdir = Path(tempfile.mkdtemp(prefix="neral-b-lifecycle-"))
    receipt: dict = {"ok": False, "steps": {}, "tap": TAP_NAME,
                     "disclosures": {
                         "codesign": "BLOCKED — PR-1 not provided; ad-hoc "
                                     "signature for local runs only",
                         "tap": "local test tap; public tap is PR-4-gated",
                     }}
    steps = receipt["steps"]
    try:
        # 1) build v1 + v2 and tarball them
        v1_art, v1_tar = build_version(V1, workdir)
        _, v2_tar = build_version(V2, workdir)
        steps["build"] = {"v1_sha256": shasum(v1_tar), "v2_sha256": shasum(v2_tar)}

        # 2) local test tap: build a source git repo, then `brew tap` it
        # so brew clones it locally (no GitHub round-trip)
        tap_repo = workdir / "tap"
        (tap_repo / "Formula").mkdir(parents=True)
        (tap_repo / "Formula" / f"{FORMULA}.rb").write_text(
            formula_text(V1, v1_tar), encoding="utf-8")
        for git_cmd in (
                ["git", "init", "-q", "-b", "main"], ["git", "add", "."],
                ["git", "-c", "user.name=neral-lifecycle",
                 "-c", "user.email=lifecycle@neral.invalid",
                 "commit", "-qm", "v1"]):
            run(git_cmd, cwd=tap_repo)
        brew_repo = Path(run(["brew", "--repository"]).stdout.strip())
        # brew normalizes the clone dir to homebrew-<repo>
        tap_dir = brew_repo / "Library/Taps" / "neral-local" / "homebrew-tap"
        if tap_dir.parent.exists():
            shutil.rmtree(tap_dir.parent)
        tapped = run(["brew", "tap", TAP_NAME, str(tap_repo)])
        steps["brew_tap"] = {"exit": tapped.returncode,
                             "stderr": tapped.stderr[-300:]}
        if tapped.returncode != 0:
            receipt["fail_step"] = "brew_tap"
            print(json.dumps(receipt, indent=2))
            return 1
        steps["tap_created"] = str(tap_dir)

        # 3) brew install (timed: B-11 install leg) + init + start
        t0 = time.monotonic()
        install = brew("install", "-v", f"{TAP_NAME}/{FORMULA}")
        install_s = round(time.monotonic() - t0, 2)
        steps["brew_install"] = {"exit": install.returncode,
                                 "elapsed_s": install_s,
                                 "stderr": install.stderr[-500:]}
        if install.returncode != 0:
            receipt["fail_step"] = "brew_install"
            print(json.dumps(receipt, indent=2))
            return 1
        which = run(["which", "neral"])
        steps["neral_on_path"] = which.stdout.strip()

        init = run(["neral", "init", "--dir", str(workdir / "docs")],
                   env={**os.environ, **neral_env(workdir)})
        steps["init"] = {"exit": init.returncode,
                         "receipt": init.stdout.strip()[:300]}
        if init.returncode != 0:
            receipt["fail_step"] = "init"
            print(json.dumps(receipt, indent=2))
            return 1
        v1_vault_id = vault_id(workdir)

        # B-11 scripted: install+init+start-to-interactive
        leg = first_interactive(workdir)
        leg["install_s"] = install_s
        leg["total_s"] = round(install_s + leg.get("elapsed_s", 0), 2)
        steps["five_minute"] = leg
        if not leg.get("ok"):
            receipt["fail_step"] = "five_minute"
            print(json.dumps(receipt, indent=2))
            return 1

        # 4) upgrade v1 -> v2 (B-17): formula bump + brew upgrade
        (tap_dir / "Formula" / f"{FORMULA}.rb").write_text(
            formula_text(V2, v2_tar), encoding="utf-8")
        upgrade = brew("upgrade", "-v", f"{TAP_NAME}/{FORMULA}")
        steps["brew_upgrade"] = {"exit": upgrade.returncode,
                                 "stderr": upgrade.stderr[-500:]}
        if upgrade.returncode != 0:
            receipt["fail_step"] = "brew_upgrade"
            print(json.dumps(receipt, indent=2))
            return 1
        version_after = run(["neral", "--version"])
        steps["upgrade"] = {"neral_version": version_after.stdout.strip(),
                            "vault_id_preserved": vault_id(workdir) == v1_vault_id}
        if version_after.stdout.strip() != V2:
            receipt["fail_step"] = "upgrade_version"
            print(json.dumps(receipt, indent=2))
            return 1

        # 5) failed upgrade (B-19): version bump with a corrupt sha256 on
        # a nonexistent artifact -> brew refuses; old version still runs;
        # Vault intact (bump is required: an already-installed version
        # short-circuits without touching the archive)
        broken = (formula_text("0.1.2-poc-b-broken", v2_tar)
                  .replace(shasum(v2_tar), "0" * 64))
        (tap_dir / "Formula" / f"{FORMULA}.rb").write_text(broken, encoding="utf-8")
        failed = brew("upgrade", "-v", f"{TAP_NAME}/{FORMULA}")
        still = run(["neral", "--version"])
        steps["failed_upgrade"] = {
            "brew_exit": failed.returncode,
            "old_version_still_works": still.stdout.strip() == V2,
            "vault_preserved": vault_id(workdir) == v1_vault_id}
        if failed.returncode == 0 or still.stdout.strip() != V2:
            receipt["fail_step"] = "failed_upgrade"
            print(json.dumps(receipt, indent=2))
            return 1

        # 6) uninstall (B-20): binary gone; Vault/Keychain kept
        uninstall = brew("uninstall", f"{TAP_NAME}/{FORMULA}")
        gone = run(["which", "neral"])
        steps["brew_uninstall"] = {"exit": uninstall.returncode,
                                   "neral_gone": gone.returncode != 0,
                                   "vault_preserved": vault_id(workdir) == v1_vault_id}
        if uninstall.returncode != 0 or gone.returncode == 0:
            receipt["fail_step"] = "brew_uninstall"
            print(json.dumps(receipt, indent=2))
            return 1

        # 7) reinstall (B-21): reads old Vault, re-bootstraps session
        (tap_dir / "Formula" / f"{FORMULA}.rb").write_text(
            formula_text(V2, v2_tar), encoding="utf-8")
        reinstall = brew("install", f"{TAP_NAME}/{FORMULA}")
        readback = run(["neral", "init", "--dir", str(workdir / "docs")],
                       env={**os.environ, **neral_env(workdir)})
        steps["reinstall"] = {"exit": reinstall.returncode,
                              "init_exit": readback.returncode,
                              "vault_id_preserved": vault_id(workdir) == v1_vault_id}
        if reinstall.returncode != 0 or readback.returncode != 0:
            receipt["fail_step"] = "reinstall"
            print(json.dumps(receipt, indent=2))
            return 1

        # cleanup the test tap
        shutil.rmtree(tap_dir, ignore_errors=True)
        receipt["ok"] = True
        print(json.dumps(receipt, indent=2))
        return 0
    finally:
        if not keep:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
