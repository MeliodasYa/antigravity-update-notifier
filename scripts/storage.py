"""Persistent state, cache, locking, and logging helpers for antigravity-update-notifier."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PLUGIN_NAME = "antigravity-update-notifier"

DEFAULT_SETTINGS: dict[str, Any] = {
    "auto_popup": True,
    "popup_duration_sec": 18,
    "viewer_mode": "app_window",
    "default_product": "Antigravity App",
    "chat_banner": True,
    "default_lang": "en",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def resolve_data_dir(cli_arg: str | None = None) -> Path:
    raw = (cli_arg or "").strip() or os.environ.get("PLUGIN_DATA", "").strip()
    if raw and "${PLUGIN_DATA}" not in raw:
        p = Path(raw)
    else:
        p = Path.home() / ".gemini" / "antigravity" / "plugin_data" / PLUGIN_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


class StateStore:
    """Thread-safe JSON state & changelog cache store."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = resolve_data_dir(str(data_dir) if data_dir else None)
        self.state_path = self.data_dir / "state.json"
        self.cache_path = self.data_dir / "changelog_cache.json"
        self.translations_path = self.data_dir / "translations_cache.json"
        self.lock_path = self.data_dir / "popup.lock"
        self.log_path = self.data_dir / "plugin.log"
        self.viewer_dir = self.data_dir / "viewer"
        self.viewer_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def append_log(self, msg: str) -> None:
        line = f"[{now_iso()}] {msg}\n"
        try:
            with self._lock:
                with self.log_path.open("a", encoding="utf-8") as fh:
                    fh.write(line)
        except OSError:
            pass

    def _default_state(self) -> dict[str, Any]:
        return {
            "last_seen_version": "",
            "last_notified_version": "",
            "last_chat_announced_version": "",
            "last_seen_exe_mtime": 0.0,
            "pending_changelog_version": "",
            "last_check_at": "",
            "last_popup_at": "",
            "update_history": [],
            "settings": dict(DEFAULT_SETTINGS),
        }

    def load_state(self) -> dict[str, Any]:
        with self._lock:
            state = self._default_state()
            if self.state_path.exists():
                try:
                    raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        for k, v in raw.items():
                            if k == "settings" and isinstance(v, dict):
                                merged = dict(DEFAULT_SETTINGS)
                                merged.update(v)
                                state["settings"] = merged
                            else:
                                state[k] = v
                except (OSError, json.JSONDecodeError) as exc:
                    self.append_log(f"Failed to read state.json: {exc}")
            return state

    def save_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            settings = dict(DEFAULT_SETTINGS)
            if isinstance(state.get("settings"), dict):
                settings.update(state["settings"])
            state["settings"] = settings
            history = state.get("update_history")
            if isinstance(history, list) and len(history) > 30:
                state["update_history"] = history[:30]
            atomic_write_json(self.state_path, state)

    def update_state(self, mutator) -> dict[str, Any]:
        with self._lock:
            state = self.load_state()
            mutator(state)
            self.save_state(state)
            return state

    def load_changelog_cache(self) -> dict[str, Any] | None:
        with self._lock:
            if not self.cache_path.exists():
                return None
            try:
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
                return raw if isinstance(raw, dict) else None
            except (OSError, json.JSONDecodeError) as exc:
                self.append_log(f"Failed to read changelog_cache.json: {exc}")
                return None

    def save_changelog_cache(self, cache_data: dict[str, Any]) -> None:
        with self._lock:
            atomic_write_json(self.cache_path, cache_data)

    def load_translations_cache(self) -> dict[str, Any]:
        with self._lock:
            if not self.translations_path.exists():
                return {}
            try:
                raw = json.loads(self.translations_path.read_text(encoding="utf-8"))
                return raw if isinstance(raw, dict) else {}
            except (OSError, json.JSONDecodeError) as exc:
                self.append_log(f"Failed to read translations_cache.json: {exc}")
                return {}

    def save_translations_cache(self, translations: dict[str, Any]) -> None:
        with self._lock:
            atomic_write_json(self.translations_path, translations)

    def acquire_popup_cooldown(self, version: str, cooldown_sec: int = 30) -> bool:
        """Prevent duplicate popups from MCP server & SessionStart hook racing."""
        now = time.time()
        with self._lock:
            if self.lock_path.exists():
                try:
                    raw = json.loads(self.lock_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        prev_ver = str(raw.get("version") or "")
                        prev_ts = float(raw.get("ts") or 0.0)
                        if prev_ver == version and (now - prev_ts) < cooldown_sec:
                            return False
                except (OSError, ValueError, json.JSONDecodeError):
                    pass
            try:
                atomic_write_json(self.lock_path, {"version": version, "ts": now, "at": now_iso()})
            except OSError:
                return True
            return True
