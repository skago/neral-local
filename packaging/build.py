"""LOCAL-P0-B §5.3 build pipeline (local arm64 leg; CI legs come with PR-3).

Fail-closed: asserts `uname -m == arm64`, builds via PyInstaller onedir,
assembles the §5.2 artifact layout, verifies arm64-only via `lipo`/`file`,
and emits SHA256SUMS + a CycloneDX-shaped SBOM generated from the build
environment (syft CI leg disclosed as PR-3-gated).

Usage: uv run --frozen python packaging/build.py [--out DIR]
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# NERAL_APP_VERSION lets the lifecycle harness build v1/v2 upgrade pairs.
APP_VERSION = os.environ.get("NERAL_APP_VERSION", "0.1.0-poc-b")
REQUIRED_MODULES = ("apps", "storage", "packages", "uvicorn", "starlette")


def fail(message: str) -> None:
    print(json.dumps({"ok": False, "error": message}))
    sys.exit(1)


def shasum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def assert_arm64() -> None:
    machine = platform.machine()
    if machine != "arm64":
        fail(f"runner is not arm64: {machine}")
    release, _version = platform.mac_ver()[0], platform.mac_ver()[1]
    if not platform.mac_ver()[0]:
        fail("not macOS")


def build(onedir_out: Path) -> None:
    # Frozen --version source: bundled next to _MEIPASS root by the spec.
    workpath = REPO / "build" / "pyinstaller"
    workpath.mkdir(parents=True, exist_ok=True)
    (workpath / "neral_version.txt").write_text(APP_VERSION + "\n",
                                                encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(REPO / "packaging/neral.spec"),
         "--noconfirm", "--distpath", str(onedir_out),
         "--workpath", str(REPO / "build" / "pyinstaller")],
        cwd=REPO, capture_output=True, text=True)
    if result.returncode != 0:
        fail(f"pyinstaller failed: {result.stderr[-2000:]}")


def assert_arm64_only(executable: Path) -> dict:
    lipo = subprocess.run(["lipo", "-archs", str(executable)],
                          capture_output=True, text=True)
    file_out = subprocess.run(["file", "-b", str(executable)],
                              capture_output=True, text=True)
    archs = lipo.stdout.split()
    if lipo.returncode != 0 or set(archs) != {"arm64"}:
        fail(f"unexpected archs: {archs} file={file_out.stdout.strip()}")
    return {"lipo_archs": archs, "file": file_out.stdout.strip()}


def assemble(onedir_out: Path) -> Path:
    artifact = REPO / "dist" / f"neral-local-{APP_VERSION}-arm64"
    if artifact.exists():
        import shutil
        shutil.rmtree(artifact)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copytree(onedir_out / "neral", artifact)
    for name in ("LICENSE", "README.md"):
        source = REPO / name
        if source.is_file():
            shutil.copy2(source, artifact / name)
    return artifact


def write_checksums(artifact: Path) -> Path:
    lines = []
    for path in sorted(p for p in artifact.rglob("*") if p.is_file()):
        rel = path.relative_to(artifact)
        lines.append(f"{shasum(path)}  {rel}")
    sums = artifact / "SHA256SUMS"
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sums


def build_sbom(artifact: Path) -> Path:
    """CycloneDX-shaped SBOM from the build environment's Python metadata
    plus the bundled Mach-O inventory. Full syft SBOM is the PR-3 CI leg."""
    components = []
    for dist in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"] or ""):
        name = dist.metadata["Name"]
        if not name:
            continue
        components.append({
            "type": "library", "name": name,
            "version": dist.metadata["Version"],
            "purl": f"pkg:pypi/{name.lower()}@{dist.metadata['Version']}",
        })
    binaries = []
    for path in artifact.rglob("*"):
        if path.is_file() and path.suffix in (".so", ".dylib", "") \
                and path.stat().st_mode & 0o111:
            binaries.append({
                "type": "application", "name": path.name,
                "sha256": shasum(path),
                "size_bytes": path.stat().st_size,
            })
    sbom = {
        "bomFormat": "CycloneDX", "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "component": {"type": "application", "name": "neral-local",
                          "version": APP_VERSION},
            "properties": [{"name": "neral:sbom-generator",
                            "value": "packaging/build.py (build-env metadata; "
                                     "syft deferred to PR-3 CI leg)"},
                           {"name": "neral:app_version",
                            "value": APP_VERSION}],
        },
        "components": components,
        "neralBinaries": binaries,
    }
    sbom_path = artifact / "SBOM.cdx.json"
    sbom_path.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
    return sbom_path


def main(argv: list[str]) -> int:
    assert_arm64()
    sys.path.insert(0, str(REPO))
    for module in REQUIRED_MODULES:
        try:
            __import__(module)
        except ImportError:
            fail(f"build env missing required module: {module}")

    onedir_out = REPO / "dist" / "pyinstaller"
    build(onedir_out)
    executable = onedir_out / "neral" / "neral"
    if not executable.is_file():
        fail("entry executable missing after build")
    arch = assert_arm64_only(executable)
    artifact = assemble(onedir_out)
    executable = artifact / "neral"
    arch = assert_arm64_only(executable)
    sums = write_checksums(artifact)
    sbom = build_sbom(artifact)
    receipt = {
        "ok": True,
        "app_version": APP_VERSION,
        "artifact": str(artifact.relative_to(REPO)),
        "arch": arch,
        "entry_sha256": shasum(executable),
        "files": len(list(artifact.rglob("*"))),
        "sha256sums_sha256": shasum(sums),
        "sbom_sha256": shasum(sbom),
        "python": sys.version.split()[0],
        "macos": platform.mac_ver()[0],
    }
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
