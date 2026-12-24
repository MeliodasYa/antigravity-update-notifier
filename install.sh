#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${1:-$HOME/.gemini/config/plugins/antigravity-update-notifier}"
DATA_DIR="$HOME/.gemini/antigravity/plugin_data/antigravity-update-notifier"

PYTHON_BIN="$(command -v python3 || command -v python || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "Error: python3 not found in PATH." >&2
  exit 1
fi

mkdir -p "$TARGET_DIR" "$DATA_DIR"
if [[ "$SRC_DIR" != "$TARGET_DIR" ]]; then
  tar -C "$SRC_DIR" \
    --exclude='.git' \
    --exclude='ui/node_modules' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.zip' \
    -cf - . | tar -C "$TARGET_DIR" -xf -
fi

"$PYTHON_BIN" - "$TARGET_DIR" "$DATA_DIR" "$PYTHON_BIN" <<'PY'
import json
import shlex
import sys
from pathlib import Path

target = Path(sys.argv[1]).resolve()
data_dir = Path(sys.argv[2]).resolve()
py = sys.argv[3]

mcp_cfg = {
    "mcpServers": {
        "notifier": {
            "command": py,
            "args": ["-u", str(target / "scripts" / "mcp_server.py"), f"--data-dir={data_dir}"],
            "env": {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        }
    }
}
hooks_cfg = {
    "antigravity-update-check": {
        "SessionStart": [
            {
                "type": "command",
                "command": f"{shlex.quote(py)} -X utf8 -u scripts/session_start_hook.py",
                "timeout": 10,
            }
        ]
    }
}

(target / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(target / "hooks.json").write_text(json.dumps(hooks_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY

echo "Installed antigravity-update-notifier to: $TARGET_DIR"
echo "  Data dir: $DATA_DIR"
echo "  Python  : $PYTHON_BIN"
