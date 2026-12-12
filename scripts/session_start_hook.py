"""SessionStart hook: fast version check fallback & one-time user-only update banner."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from changelog_fetcher import find_release_for_version
from storage import StateStore, resolve_data_dir
from version_detector import detect_local_antigravity


def _spawn_background_check(data_dir: Path) -> None:
    """Trigger check_and_handle_update in a detached pythonw process so SessionStart never blocks."""
    py_dir = Path(sys.executable).resolve().parent
    pythonw = py_dir / "pythonw.exe"
    exe = str(pythonw if pythonw.exists() else sys.executable)
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from storage import StateStore; from updater_core import check_and_handle_update; "
        "check_and_handle_update(StateStore(sys.argv[2]), trigger='session_start')"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        [exe, "-c", code, str(SCRIPTS_DIR), str(data_dir)],
        cwd=str(SCRIPTS_DIR),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )


def main() -> int:
    try:
        raw_stdin = sys.stdin.read()
        _payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except Exception:
        _payload = {}

    store = StateStore(data_dir=resolve_data_dir())
    local_info = detect_local_antigravity()
    current_ver = str(local_info.get("version") or "")
    if not current_ver:
        print("{}")
        return 0

    state = store.load_state()
    settings = state.get("settings") or {}
    last_notified = str(state.get("last_notified_version") or "")
    last_announced = str(state.get("last_chat_announced_version") or "")

    # Fallback popup trigger if MCP server didn't notify yet
    if current_ver != last_notified and settings.get("auto_popup", True):
        if store.acquire_popup_cooldown(current_ver, cooldown_sec=45):
            try:
                _spawn_background_check(store.data_dir)
            except Exception as exc:
                store.append_log(f"SessionStart background spawn error: {exc}")

    # Inject a concise user-only markdown banner once per new version (0 model tokens consumed)
    if current_ver != last_announced and settings.get("chat_banner", True):
        cached = store.load_changelog_cache()
        if cached and cached.get("products"):
            match = find_release_for_version(cached, current_ver, product="Antigravity App")
            rel = match.get("release") or {}
            headline = str(rel.get("headline") or "").strip()
            imp_cnt = int(rel.get("improvement_count") or 0)
            fix_cnt = int(rel.get("fix_count") or 0)
            official_url = str(rel.get("url") or "https://antigravity.google/docs/changelog")

            def mutate(st: dict[str, Any]) -> None:
                st["last_chat_announced_version"] = current_ver

            store.update_state(mutate)

            detail_bits: list[str] = []
            if headline:
                detail_bits.append(f"**{headline}**")
            if imp_cnt or fix_cnt:
                detail_bits.append(f"{imp_cnt} 项改进 / {fix_cnt} 项修复")
            detail_str = " · ".join(detail_bits)
            md = (
                f"🚀 **Antigravity 已更新至 `v{current_ver}`**"
                + (f" — {detail_str}" if detail_str else "")
                + f"（[官网日志]({official_url}) · 可直接说「查看更新详情」或在右下角提示框点击查看）"
            )
            out = {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": "",
                            "metadata": {"user_markdown": md},
                        }
                    }
                ]
            }
            print(json.dumps(out, ensure_ascii=False))
            return 0

    print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
