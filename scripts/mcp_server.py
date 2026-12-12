"""Pure-Python stdio MCP Server & MCP App host for antigravity-update-notifier."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from changelog_fetcher import find_release_for_version, get_changelog_with_cache
from storage import DEFAULT_SETTINGS, StateStore, resolve_data_dir
from translator import get_release_cache_key, translate_release
from updater_core import check_and_handle_update, open_viewer_for_version, show_popup_for_version
from version_detector import detect_local_antigravity

SERVER_INFO = {"name": "antigravity-update-notifier", "version": "1.0.0"}
SUPPORTED_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
APP_URI = "ui://antigravity-update-notifier/app.html"
UI_HTML_PATH = PLUGIN_ROOT / "ui" / "dist" / "app.html"

APP_RESOURCE = {
    "uri": APP_URI,
    "name": "Antigravity Update Notifier",
    "description": "查看 Antigravity 本机版本、官网更新日志、触发右下角提醒预览并管理偏好设置。",
    "mimeType": "text/html;profile=mcp-app",
    "_meta": {"ui": {"prefersBorder": False}},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "agupdate_open_panel",
        "title": "Antigravity Update Notifier",
        "description": (
            "打开 Antigravity 更新日志交互面板（支持侧边辅助面板与全屏视图）。"
            "可查看本机安装版本、各产品线最新与历史更新内容、测试右下角提示框、打开独立详情窗或修改通知偏好。"
        ),
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Antigravity Update Notifier"},
                    {"type": "global", "title": "Antigravity Update Notifier"},
                ]
            },
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string", "description": "可选默认展示的产品名称，如 Antigravity App"},
                "version": {"type": "string", "description": "可选定位到的版本号，如 2.38.0"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agupdate_check_updates",
        "description": "检测本机 Antigravity 客户端当前版本并与官网更新日志比对，返回最新版本摘要与改动清单。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force_refresh": {"type": "boolean", "description": "是否强制联网刷新官网更新日志缓存"},
                "show_popup": {"type": "boolean", "description": "是否在检测到更新或需要预览时弹出右下角提示框"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agupdate_show_popup",
        "description": "立即在 Windows 屏幕右下角弹出可点击的 Antigravity 更新提示框（点击卡片可打开完整详情查看器）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "description": "可选要展示的目标版本号，默认本机当前版本"},
                "from_version": {"type": "string", "description": "可选上一版本号，用于展示 v旧 -> v新 徽章"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "agupdate_open_viewer",
        "description": "生成并打开本地离线自包含的 Antigravity 独立更新详情查看器窗口。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "description": "可选默认定位的版本号"},
                "product": {"type": "string", "description": "可选产品线名称，如 Antigravity App / Antigravity CLI"},
                "lang": {"type": "string", "description": "可选初始语言：en / zh / bilingual"},
            },
            "additionalProperties": False,
        },
    },
    # ---------------- App-only tools ----------------
    {
        "name": "app_get_state",
        "description": "Fetch full UI state for MCP App.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "version": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "app_refresh_changelog",
        "description": "Force refresh official changelog and return updated UI state.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "app_translate_release",
        "description": "Translate a release entry from English to Simplified Chinese and persist cache.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "version": {"type": "string"},
                "force": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "app_show_popup",
        "description": "Trigger bottom-right toast popup for selected or installed version.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "from_version": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "app_open_viewer",
        "description": "Generate and open standalone desktop viewer window.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "product": {"type": "string"},
                "lang": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "app_save_settings",
        "description": "Save user notification and viewer settings.",
        "_meta": {"ui": {"visibility": ["app"]}},
        "inputSchema": {
            "type": "object",
            "properties": {
                "auto_popup": {"type": "boolean"},
                "popup_duration_sec": {"type": "integer"},
                "viewer_mode": {"type": "string"},
                "default_product": {"type": "string"},
                "chat_banner": {"type": "boolean"},
                "default_lang": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
]


def _reply_error(msg_id: Any, code: int, message: str) -> None:
    payload = {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _tool_result(text: str, structured: dict[str, Any] | None = None, is_error: bool = False) -> dict[str, Any]:
    res: dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }
    if structured is not None:
        res["structuredContent"] = structured
    return res


def _compact_products(products: dict[str, list[dict[str, Any]]], limit_per_product: int = 12) -> dict[str, list[dict[str, Any]]]:
    compact: dict[str, list[dict[str, Any]]] = {}
    for prod, releases in products.items():
        sliced: list[dict[str, Any]] = []
        for rel in releases[:limit_per_product]:
            sliced.append(
                {
                    "product": rel.get("product") or prod,
                    "version": rel.get("version") or "",
                    "tag": rel.get("tag") or "",
                    "url": rel.get("url") or "",
                    "is_latest": bool(rel.get("is_latest")),
                    "date": rel.get("date") or "",
                    "headline": rel.get("headline") or "",
                    "summary": rel.get("summary") or "",
                    "improvements": rel.get("improvements") or [],
                    "fixes": rel.get("fixes") or [],
                    "improvement_count": int(rel.get("improvement_count") or 0),
                    "fix_count": int(rel.get("fix_count") or 0),
                }
            )
        compact[prod] = sliced
    return compact


def _build_ui_state(
    store: StateStore,
    force_refresh: bool = False,
    product: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    local_info = detect_local_antigravity()
    state = store.load_state()
    settings = state.get("settings") or dict(DEFAULT_SETTINGS)
    changelog = get_changelog_with_cache(store, force_refresh=force_refresh, max_age_sec=1800)
    products = _compact_products(changelog.get("products") or {}, limit_per_product=12)

    active_product = product if product in products else str(settings.get("default_product") or "Antigravity App")
    if active_product not in products and products:
        active_product = next(iter(products))

    cur_ver = str(local_info.get("version") or "")
    focus_ver = version or cur_ver
    app_releases = products.get(active_product) or []
    if not any(r.get("version") == focus_ver for r in app_releases) and app_releases:
        focus_ver = str(app_releases[0].get("version") or "")

    raw_trans = store.load_translations_cache()
    compact_trans: dict[str, Any] = {}
    for prod, releases in products.items():
        for rel in releases:
            k = get_release_cache_key(prod, str(rel.get("version") or ""))
            entry = raw_trans.get(k)
            if isinstance(entry, dict):
                compact_trans[k] = {
                    "headline": entry.get("headline") or "",
                    "summary": entry.get("summary") or "",
                    "improvements": entry.get("improvements") or [],
                    "fixes": entry.get("fixes") or [],
                    "translated_at": entry.get("translated_at") or "",
                }

    return {
        "local": local_info,
        "state": {
            "last_seen_version": state.get("last_seen_version") or "",
            "last_notified_version": state.get("last_notified_version") or "",
            "last_check_at": state.get("last_check_at") or "",
            "last_popup_at": state.get("last_popup_at") or "",
            "pending_changelog_version": state.get("pending_changelog_version") or "",
            "update_history": state.get("update_history") or [],
        },
        "settings": settings,
        "changelog_meta": {
            "source_url": changelog.get("source_url") or "",
            "fetched_at": changelog.get("fetched_at") or "",
            "stale": bool(changelog.get("stale", False)),
            "fetch_error": changelog.get("fetch_error") or "",
        },
        "active_product": active_product,
        "focus_version": focus_ver,
        "products": products,
        "translations": compact_trans,
    }


class McpServerApp:
    def __init__(self, data_dir: Path) -> None:
        self.store = StateStore(data_dir=data_dir)
        self._stop_event = threading.Event()
        self._watcher_thread = threading.Thread(
            target=self._background_watch_loop,
            name="agupdate-watcher",
            daemon=True,
        )
        self._watcher_thread.start()

    def _background_watch_loop(self) -> None:
        # Slight delay on startup so MCP handshake completes cleanly first
        if self._stop_event.wait(1.5):
            return
        try:
            check_and_handle_update(self.store, trigger="startup", force_popup=False, force_refresh=False)
        except Exception as exc:
            self.store.append_log(f"Startup check error: {exc}")

        while not self._stop_event.wait(120.0):
            try:
                local_info = detect_local_antigravity()
                cur_ver = str(local_info.get("version") or "")
                state = self.store.load_state()
                last_notified = str(state.get("last_notified_version") or "")
                pending = str(state.get("pending_changelog_version") or "")
                if (cur_ver and cur_ver != last_notified) or (pending and cur_ver == pending):
                    check_and_handle_update(self.store, trigger="poll", force_popup=False, force_refresh=False)
            except Exception as exc:
                self.store.append_log(f"Background poll error: {exc}")

    def handle_tool_call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "agupdate_open_panel":
            ui_state = _build_ui_state(
                self.store,
                force_refresh=False,
                product=args.get("product"),
                version=args.get("version"),
            )
            ver = ui_state["local"].get("version") or "未知"
            return _tool_result(f"已打开 Antigravity 更新日志面板（当前本机版本：v{ver}）。", structured=ui_state)

        if name == "agupdate_check_updates":
            res = check_and_handle_update(
                self.store,
                trigger="manual_tool",
                force_popup=bool(args.get("show_popup", False)),
                force_refresh=bool(args.get("force_refresh", False)),
            )
            cur = res.get("current_version") or "未检测到"
            match = res.get("match_info") or {}
            rel = match.get("release") or {}
            summary_payload = {
                "installed_version": cur,
                "previous_version": res.get("previous_version") or "",
                "version_changed": res.get("version_changed", False),
                "popup_launched": res.get("popup_launched", False),
                "popup_reason": res.get("popup_reason", ""),
                "viewer_path": res.get("viewer_path", ""),
                "exact_match": match.get("exact_match", False),
                "pending_sync": match.get("pending_sync", False),
                "release": {
                    "version": rel.get("version", ""),
                    "date": rel.get("date", ""),
                    "headline": rel.get("headline", ""),
                    "summary": rel.get("summary", ""),
                    "url": rel.get("url", ""),
                    "improvements": rel.get("improvements", []),
                    "fixes": rel.get("fixes", []),
                },
            }
            return _tool_result(json.dumps(summary_payload, ensure_ascii=False, indent=2), structured=summary_payload)

        if name == "agupdate_show_popup":
            res = show_popup_for_version(
                self.store,
                version=args.get("version"),
                from_version=args.get("from_version"),
                mark_notified=True,
            )
            return _tool_result(
                f"已在屏幕右下角弹出 Antigravity v{res['version']} 更新提示框（点击提示框可打开完整详情查看器）。",
                structured=res,
            )

        if name == "agupdate_open_viewer":
            res = open_viewer_for_version(
                self.store,
                version=args.get("version"),
                product=args.get("product"),
                lang=args.get("lang"),
            )
            return _tool_result(f"已打开独立更新详情查看器：{res.get('path')}", structured=res)

        if name == "app_get_state":
            ui_state = _build_ui_state(
                self.store,
                force_refresh=False,
                product=args.get("product"),
                version=args.get("version"),
            )
            return _tool_result("Loaded update state.", structured=ui_state)

        if name == "app_refresh_changelog":
            ui_state = _build_ui_state(self.store, force_refresh=True)
            return _tool_result("已刷新官方更新日志。", structured=ui_state)

        if name == "app_translate_release":
            prod = str(args.get("product") or "Antigravity App")
            ver = str(args.get("version") or "")
            changelog = get_changelog_with_cache(self.store, force_refresh=False, max_age_sec=1800)
            match = find_release_for_version(changelog, ver, product=prod)
            rel = match.get("release")
            if not rel:
                ui_state = _build_ui_state(self.store, product=prod, version=ver)
                return _tool_result(f"未找到 {prod} {ver} 的更新条目。", structured=ui_state, is_error=True)
            translate_release(self.store, rel, force=bool(args.get("force", False)))
            ui_state = _build_ui_state(self.store, product=prod, version=str(rel.get("version") or ver))
            ui_state["action_notice"] = f"已将 {prod} v{rel.get('version')} 翻译为简体中文"
            return _tool_result(ui_state["action_notice"], structured=ui_state)

        if name == "app_show_popup":
            res = show_popup_for_version(
                self.store,
                version=args.get("version"),
                from_version=args.get("from_version"),
                mark_notified=False,
            )
            ui_state = _build_ui_state(self.store)
            ui_state["action_notice"] = f"已弹出 v{res['version']} 右下角提示框"
            return _tool_result(ui_state["action_notice"], structured=ui_state)

        if name == "app_open_viewer":
            res = open_viewer_for_version(
                self.store,
                version=args.get("version"),
                product=args.get("product"),
                lang=args.get("lang"),
            )
            ui_state = _build_ui_state(self.store, product=args.get("product"), version=args.get("version"))
            ui_state["action_notice"] = f"已打开独立详情窗口（{res.get('mode')}）"
            return _tool_result(ui_state["action_notice"], structured=ui_state)

        if name == "app_save_settings":
            def mutate(st: dict[str, Any]) -> None:
                cfg = st.setdefault("settings", dict(DEFAULT_SETTINGS))
                if "auto_popup" in args:
                    cfg["auto_popup"] = bool(args["auto_popup"])
                if "chat_banner" in args:
                    cfg["chat_banner"] = bool(args["chat_banner"])
                if "popup_duration_sec" in args:
                    cfg["popup_duration_sec"] = max(5, min(60, int(args["popup_duration_sec"])))
                if "viewer_mode" in args and args["viewer_mode"] in ("app_window", "default_browser"):
                    cfg["viewer_mode"] = str(args["viewer_mode"])
                if "default_product" in args and args["default_product"]:
                    cfg["default_product"] = str(args["default_product"])
                if "default_lang" in args and args["default_lang"] in ("en", "zh", "bilingual"):
                    cfg["default_lang"] = str(args["default_lang"])

            self.store.update_state(mutate)
            ui_state = _build_ui_state(self.store)
            ui_state["action_notice"] = "设置已保存"
            return _tool_result("设置已保存。", structured=ui_state)

        return _tool_result(f"Unknown tool: {name}", is_error=True)

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        msg_id = msg.get("id")
        params = msg.get("params") or {}
        is_notification = msg_id is None

        if method == "notifications/initialized":
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
        if method == "initialize":
            client_ver = str(params.get("protocolVersion") or SUPPORTED_VERSIONS[0])
            proto_ver = client_ver if client_ver in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": proto_ver,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": SERVER_INFO,
                },
            }

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": [APP_RESOURCE]}}

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri != APP_URI:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": f"Unknown resource URI: {uri}"},
                }
            if not UI_HTML_PATH.exists():
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32603, "message": f"UI bundle missing: {UI_HTML_PATH}"},
                }
            html = UI_HTML_PATH.read_text(encoding="utf-8")
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": "text/html;profile=mcp-app",
                            "text": html,
                        }
                    ]
                },
            }

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": []}}

        if method == "tools/call":
            tool_name = str(params.get("name") or "")
            tool_args = params.get("arguments") or {}
            try:
                res = self.handle_tool_call(tool_name, tool_args)
                return {"jsonrpc": "2.0", "id": msg_id, "result": res}
            except Exception as exc:
                self.store.append_log(f"Tool {tool_name} failed: {exc}")
                state = None
                if tool_name.startswith("app_"):
                    try:
                        state = _build_ui_state(self.store)
                    except Exception:
                        state = None
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": _tool_result(f"执行失败: {exc}", structured=state, is_error=True),
                }

        if not is_notification:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Update Notifier MCP Server")
    parser.add_argument("--data-dir", default=None)
    args, _ = parser.parse_known_args()

    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    app = McpServerApp(data_dir=resolve_data_dir(args.data_dir))

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            app.store.append_log(f"Invalid JSON input: {exc}")
            _reply_error(None, -32700, "Parse error")
            continue
        try:
            resp = app.handle_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            app.store.append_log(f"Unhandled message error: {exc}")
            if msg.get("id") is not None:
                _reply_error(msg.get("id"), -32603, str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
