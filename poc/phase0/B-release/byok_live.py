"""LOCAL-P0-B B-15 live leg (POC-only): Ollama discovery + one real
completion through the production adapter. No key (Ollama is keyless).
Run with the local Ollama server up; exits 1 if unreachable.
"""
from __future__ import annotations

import json
import sys
import urllib.request

from providers.openai_compat import (
    ProviderConfig, ProviderError, chat_completion, list_models,
)

OLLAMA = "http://127.0.0.1:11434"
MODEL = "qwen3:8b"


def main() -> int:
    try:
        urllib.request.urlopen(f"{OLLAMA}/api/version", timeout=3)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "ollama.unreachable",
                          "detail": str(exc)}))
        return 1
    config = ProviderConfig(provider_type="ollama", base_url=OLLAMA,
                            model=MODEL, timeout_s=240.0)
    models = list_models(config)
    result = chat_completion(config, "Reply with exactly one word: ready")
    receipt = {
        "ok": bool(result["content"]),
        "check": "B-15",
        "models_discovered": len(models),
        "target_model_present": MODEL in models,
        "completion_prefix": result["content"][:80],
        "usage": result.get("usage"),
        "adapter": "providers.openai_compat",
    }
    print(json.dumps(receipt, indent=2, ensure_ascii=False))
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ProviderError as exc:
        print(json.dumps({"ok": False, "error": exc.code,
                          "detail": exc.detail}))
        sys.exit(1)
