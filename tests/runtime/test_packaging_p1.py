"""LOCAL-P1-PACKAGING-01 artifact-integrity tests (OD subject 4).

Pins the release-packaging contract without requiring a build: the
PyInstaller spec's datas/hiddenimports must match the tree, the .app
Info.plist must name the real frozen Mach-O, build.command must parse
as bash, the app-version resolver must behave for source and frozen
runs, and — when a build is present — the bundle layout and the
upload kit's checksums must be internally consistent. Tests that need
a built artifact SKIP when dist/ has none (never fail CI on a
source-only checkout).
"""
from __future__ import annotations

import importlib.util
import plistlib
import re
import subprocess
from pathlib import Path

import pytest

from packages.contracts.runtime_contracts import APP_VERSION

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "packaging" / "neral.spec"
PLIST = REPO / "packaging" / "app" / "Info.plist"
BUILD_COMMAND = REPO / "build.command"
DIST = REPO / "dist"


# ---- spec / datas consistency -------------------------------------------


def test_spec_bundles_web_dist_and_version_marker():
    text = SPEC.read_text(encoding="utf-8")
    assert '"../apps/web/dist", "web"' in text, (
        "the spec must bundle the built web dist at _MEIPASS/web "
        "(web_surface's frozen branch reads it)")
    assert '"../build/pyinstaller/neral_version.txt", "."' in text, (
        "the spec must bundle the version marker at _MEIPASS root "
        "(--version and app_version read it)")


def test_spec_hiddenimports_resolve():
    text = SPEC.read_text(encoding="utf-8")
    names = re.findall(r'"([a-z_][a-z0-9_.]+)"', text)
    hidden = [n for n in names if n.count(".") >= 2 or n in
              ("uvicorn", "starlette")]
    assert hidden, "no hiddenimports found in the spec"
    missing = []
    for name in hidden:
        if importlib.util.find_spec(name) is None:
            missing.append(name)
    assert missing == [], f"hiddenimports that do not resolve: {missing}"


def test_frozen_entry_delegates_to_production_cli():
    entry = (REPO / "packaging" / "neral_entry.py").read_text(
        encoding="utf-8")
    assert "from apps.cli.neral_cli.main import main" in entry


# ---- Info.plist / build.command ------------------------------------------


def test_info_plist_names_real_executable_and_version_placeholder():
    data = plistlib.loads(PLIST.read_bytes())
    assert data["CFBundleExecutable"] == "NeralLocal"
    assert data["CFBundleIdentifier"] == "local.neral.app"
    assert data["CFBundleShortVersionString"] == "@VERSION@", (
        "the placeholder must be substituted by build.command per build")


def test_build_command_parses_as_bash_and_never_uses_deep_sign():
    assert BUILD_COMMAND.is_file()
    proc = subprocess.run(["bash", "-n", str(BUILD_COMMAND)],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    text = BUILD_COMMAND.read_text(encoding="utf-8")
    assert "--deep" not in text.replace("NEVER\n# --deep", ""), (
        "codesign --deep fails on _internal/*.dist-info dirs")
    assert "upload-commands.txt" in text, (
        "the upload-ready kit must be produced locally")
    # the kit's upload commands are documentation only: the script must
    # never invoke gh/remote/push itself (OD-P1-PACKAGING-01 decision 1)
    for forbidden in ("gh release create", "git push", "git remote add"):
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or "<<" in line:
                continue
            assert forbidden not in stripped, (
                f"build.command must not execute {forbidden!r}")


# ---- app_version resolver -------------------------------------------------


def test_app_version_source_run_returns_contracts_constant():
    from apps.core.neral_core.app_version import app_version
    assert app_version() == APP_VERSION


def test_app_version_frozen_reads_bundled_marker(monkeypatch, tmp_path):
    import sys

    from apps.core.neral_core import app_version as mod
    marker = tmp_path / "neral_version.txt"
    marker.write_text("9.9.9-test\n", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert mod.app_version() == "9.9.9-test"


def test_app_version_frozen_empty_marker_falls_back(monkeypatch, tmp_path):
    import sys

    from apps.core.neral_core import app_version as mod
    (tmp_path / "neral_version.txt").write_text("\n", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert mod.app_version() == APP_VERSION


# ---- built-artifact layout (skip when not built) --------------------------


def _built_app() -> Path | None:
    app = DIST / "NeralLocal.app"
    return app if (app / "Contents" / "MacOS" / "NeralLocal").is_file() \
        else None


def test_built_app_layout():
    app = _built_app()
    if app is None:
        pytest.skip("no built NeralLocal.app in dist/ (run build.command)")
    contents = app / "Contents"
    plist = plistlib.loads((contents / "Info.plist").read_bytes())
    assert plist["CFBundleExecutable"] == "NeralLocal"
    exe = contents / "MacOS" / plist["CFBundleExecutable"]
    assert exe.is_file() and exe.stat().st_mode & 0o111
    # the bootloader's Frameworks symlink must resolve to the _internal
    # tree (deps + bundled web dist + version marker)
    frameworks = contents / "Frameworks"
    assert frameworks.is_symlink(), "Frameworks must be the symlink"
    internal = (contents / "Frameworks").resolve()
    assert internal.is_dir() and internal.name == "_internal"
    assert (internal / "web" / "index.html").is_file(), (
        "the bundled web dist must be reachable at _MEIPASS/web")
    marker = internal / "neral_version.txt"
    assert marker.is_file()
    assert marker.read_text(encoding="utf-8").strip() \
        == plist["CFBundleShortVersionString"], (
        "the bundled version marker must equal the plist version")


def test_upload_kit_checksums_match():
    kits = sorted(DIST.glob("release-kit-*")) if DIST.is_dir() else []
    if not kits:
        pytest.skip("no release kit in dist/ (run build.command)")
    kit = kits[-1]
    sums = kit / "SHA256SUMS"
    assert sums.is_file()
    checked = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, name = line.split(None, 1)
        name = name.strip()
        target = kit / name
        assert target.is_file(), f"SHA256SUMS names a missing file: {name}"
        import hashlib
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual == digest, f"digest mismatch for {name}"
        checked += 1
    assert checked >= 2, "the kit must checksum at least dmg and zip"
    notes = kit / "RELEASE_NOTES.md"
    assert notes.is_file() and "shasum -a 256 -c" in notes.read_text(
        encoding="utf-8")
    upload = kit / "upload-commands.txt"
    assert upload.is_file()
    upload_text = upload.read_text(encoding="utf-8")
    assert "NOT authorized" in upload_text or "NOT executed" in \
        upload_text, ("the kit must disclose that publishing is not "
                      "authorized by the packaging round")
