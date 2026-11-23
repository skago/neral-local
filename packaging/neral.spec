# PyInstaller spec — LOCAL-P0-B §5.1/§5.2 (arm64, onedir).
# Frozen runtime: apps/cli + apps/core + storage + packages plus the A-frozen
# static web bundle. No .env, fixtures, source maps, Cloud sources, or keys.
a = Analysis(
    ["neral_entry.py"],
    pathex=[".."],
    binaries=[],
    datas=[("../apps/web/dist", "web"),
           ("../build/pyinstaller/neral_version.txt", ".")],
    hiddenimports=[
        "apps.cli.neral_cli.main",
        "apps.cli.neral_cli.commands",
        "apps.cli.neral_cli.control_client",
        "apps.core.neral_core.main",
        "apps.core.neral_core.control",
        "apps.core.neral_core.keychain",
        "apps.core.neral_core.security",
        "apps.core.neral_core.sessions",
        "apps.core.neral_core.web_surface",
        "apps.core.neral_core.runtime_identity",
        "apps.core.neral_core.lifecycle",
        "apps.core.neral_core.logging",
        "apps.core.neral_core.mutation_gate",
        "apps.core.neral_core.recovery",
        "apps.core.neral_core.browser",
        "storage.filesystem.neral_vault.vault",
        "storage.filesystem.neral_vault.backup",
        "storage.filesystem.neral_vault.events",
        "storage.filesystem.neral_vault.io_durable",
        "storage.filesystem.neral_vault.errors",
        "packages.contracts.runtime_contracts",
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
    ],
    excludes=[
        "tkinter", "unittest", "test", "xmlrpc", "pydoc_data",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="neral",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    target_arch="arm64",
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="neral",
)
