"""PyInstaller entry for the `neral` executable (LOCAL-P0-B §5.2).

Frozen CLI entrypoint: delegates to the production CLI composition root.
The frozen binary resolves bundled assets via sys._MEIPASS (see
web_surface.WEB_DIST); no repo layout is required at runtime.
"""
import sys

from apps.cli.neral_cli.main import main

if __name__ == "__main__":
    sys.exit(main())
