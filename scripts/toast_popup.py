"""High-DPI Windows bottom-right clickable toast popup with EN/ZH toggle."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from storage import StateStore, atomic_write_json
from translator import translate_texts_en_to_zh
from viewer_generator import open_viewer_window


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def _enable_dpi_awareness() -> float:
    if os.name != "nt":
        return 1.0
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
        if dpi and dpi >= 96:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def _get_work_area() -> tuple[int, int, int, int]:
    rect = _RECT()
    SPI_GETWORKAREA = 0x0030
    if os.name == "nt" and ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, 1920, 1040


def _truncate(text: str, limit: int = 88) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def launch_toast_detached(payload: dict[str, Any], store: StateStore) -> dict[str, Any]:
    """Write toast payload and spawn detached pythonw.exe process without any console window."""
    payload_path = store.data_dir / "last_toast_payload.json"
    atomic_write_json(payload_path, payload)

    py_dir = Path(sys.executable).resolve().parent
    pythonw = py_dir / "pythonw.exe"
    exe = str(pythonw if pythonw.exists() else sys.executable)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    proc = subprocess.Popen(
        [exe, str(SCRIPTS_DIR / "toast_popup.py"), "--payload", str(payload_path)],
        cwd=str(SCRIPTS_DIR),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    store.append_log(f"Launched toast popup PID={proc.pid} for v{payload.get('version', '')}")
    return {"launched": True, "pid": proc.pid, "payload_path": str(payload_path)}


def show_toast_window(payload: dict[str, Any]) -> int:
    import tkinter as tk

    scale = _enable_dpi_awareness()
    s = lambda px: max(1, int(round(px * scale)))

    version = str(payload.get("version") or "Unknown")
    from_version = str(payload.get("from_version") or "")
    date_str = str(payload.get("date") or "")
    en_headline = str(payload.get("headline") or f"Antigravity v{version} 已发布")
    en_summary = str(payload.get("summary") or "")
    en_improvements: list[str] = list(payload.get("improvements") or [])

    zh_headline = str(payload.get("zh_headline") or "")
    zh_summary = str(payload.get("zh_summary") or "")
    zh_improvements: list[str] = list(payload.get("zh_improvements") or [])
    default_lang = str(payload.get("default_lang") or "en")

    imp_count = int(payload.get("improvement_count") or len(en_improvements))
    fix_count = int(payload.get("fix_count") or 0)
    pending_sync = bool(payload.get("pending_sync", False))
    viewer_path = Path(str(payload.get("viewer_path") or ""))
    viewer_mode = str(payload.get("viewer_mode") or "app_window")
    official_url = str(payload.get("official_url") or "https://antigravity.google/docs/changelog")
    duration_sec = max(5, min(60, int(payload.get("duration_sec") or 18)))

    has_initial_zh = bool(zh_headline.strip() or any(x.strip() for x in zh_improvements))
    initial_lang = "zh" if (default_lang in ("zh", "bilingual") and has_initial_zh) else "en"

    ver_badge_text = (
        f"v{from_version} → v{version}" if (from_version and from_version != version) else f"v{version}"
    )

    BG = "#141821"
    CARD_BORDER = "#2B3445"
    SURFACE = "#1B2230"
    SURFACE_HOVER = "#222B3C"
    TEXT_PRIMARY = "#F3F6FC"
    TEXT_SECONDARY = "#B5C0D4"
    TEXT_MUTED = "#7F8CA3"
    ACCENT = "#4F8CFF"
    ACCENT_HOVER = "#3B7BFF"
    TRANS_BG = "#1E2D47"
    TRANS_FG = "#93C5FD"
    TRANS_ACTIVE_BG = "#12342A"
    TRANS_ACTIVE_FG = "#34D399"
    GREEN_BG = "#12342A"
    GREEN_FG = "#34D399"
    AMBER_BG = "#332611"
    AMBER_FG = "#FBBF24"

    root = tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.0)
    except tk.TclError:
        pass
    root.configure(bg=CARD_BORDER)

    card_w = s(430)
    inner_w = card_w - s(2)

    outer = tk.Frame(root, bg=BG, bd=0, highlightthickness=0)
    outer.pack(fill="both", expand=True, padx=s(1), pady=s(1))

    # Top accent bar
    tk.Frame(outer, bg=ACCENT, height=s(3)).pack(fill="x")

    # Header row
    header = tk.Frame(outer, bg=BG)
    header.pack(fill="x", padx=s(16), pady=(s(12), s(8)))

    title_wrap = tk.Frame(header, bg=BG)
    title_wrap.pack(side="left", fill="x", expand=True)

    tk.Label(
        title_wrap,
        text="✦ Antigravity 已更新",
        font=("Microsoft YaHei UI", 10, "bold"),
        fg=TEXT_PRIMARY,
        bg=BG,
        anchor="w",
    ).pack(side="left")

    tk.Label(
        title_wrap,
        text=f" {ver_badge_text} ",
        font=("Segoe UI", 9, "bold"),
        fg=GREEN_FG,
        bg=GREEN_BG,
        padx=s(7),
        pady=s(2),
    ).pack(side="left", padx=(s(8), 0))

    close_btn = tk.Label(
        header,
        text="✕",
        font=("Segoe UI", 10, "bold"),
        fg=TEXT_MUTED,
        bg=BG,
        cursor="hand2",
        padx=s(6),
        pady=s(2),
    )
    close_btn.pack(side="right")

    # Clickable body frame
    body = tk.Frame(outer, bg=SURFACE, cursor="hand2", highlightthickness=1, highlightbackground="#252E3F")
    body.pack(fill="x", padx=s(14), pady=(0, s(10)))

    body_pad = tk.Frame(body, bg=SURFACE, cursor="hand2")
    body_pad.pack(fill="x", padx=s(12), pady=s(10))

    wrap_px = inner_w - s(56)

    hl_lbl = tk.Label(
        body_pad,
        text="",
        font=("Microsoft YaHei UI", 10, "bold"),
        fg=TEXT_PRIMARY,
        bg=SURFACE,
        justify="left",
        anchor="w",
        wraplength=wrap_px,
        cursor="hand2",
    )
    hl_lbl.pack(fill="x", anchor="w")

    meta_parts: list[str] = []
    if imp_count or fix_count:
        meta_parts.append(f"✨ {imp_count} 项改进  ·  🛠 {fix_count} 项修复")
    if date_str:
        meta_parts.append(date_str)
    meta_text = "  ·  ".join(meta_parts) if meta_parts else "点击查看此版本的详细更新说明"

    meta_lbl = tk.Label(
        body_pad,
        text=meta_text,
        font=("Microsoft YaHei UI", 9),
        fg=ACCENT,
        bg=SURFACE,
        justify="left",
        anchor="w",
        cursor="hand2",
    )
    meta_lbl.pack(fill="x", anchor="w", pady=(s(4), s(6)))

    clickable_widgets: list[tk.Widget] = [body, body_pad, hl_lbl, meta_lbl]

    if pending_sync:
        pend_lbl = tk.Label(
            body_pad,
            text="官网页面日志同步中，点击可查看最新已发布版本条目",
            font=("Microsoft YaHei UI", 8),
            fg=AMBER_FG,
            bg=AMBER_BG,
            justify="left",
            anchor="w",
            padx=s(8),
            pady=s(4),
            wraplength=wrap_px - s(16),
            cursor="hand2",
        )
        pend_lbl.pack(fill="x", anchor="w", pady=(0, s(6)))
        clickable_widgets.append(pend_lbl)

    preview_count = max(1, min(3, len(en_improvements))) if en_improvements else (1 if en_summary else 0)
    bullet_labels: list[tk.Label] = []
    for _ in range(preview_count):
        lbl = tk.Label(
            body_pad,
            text="",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_SECONDARY,
            bg=SURFACE,
            justify="left",
            anchor="w",
            wraplength=wrap_px,
            cursor="hand2",
        )
        lbl.pack(fill="x", anchor="w", pady=(0, s(3)))
        bullet_labels.append(lbl)
        clickable_widgets.append(lbl)

    # Action bar
    footer = tk.Frame(outer, bg=BG)
    footer.pack(fill="x", padx=s(14), pady=(0, s(12)))

    primary_btn = tk.Label(
        footer,
        text="查看详情 →",
        font=("Microsoft YaHei UI", 10, "bold"),
        fg="#FFFFFF",
        bg=ACCENT,
        cursor="hand2",
        padx=s(12),
        pady=s(6),
    )
    primary_btn.pack(side="left")

    translate_btn = tk.Label(
        footer,
        text="译 中文",
        font=("Microsoft YaHei UI", 9, "bold"),
        fg=TRANS_FG,
        bg=TRANS_BG,
        cursor="hand2",
        padx=s(10),
        pady=s(6),
    )
    translate_btn.pack(side="left", padx=(s(8), 0))

    official_btn = tk.Label(
        footer,
        text="官网",
        font=("Microsoft YaHei UI", 9),
        fg=TEXT_SECONDARY,
        bg=SURFACE,
        cursor="hand2",
        padx=s(9),
        pady=s(6),
    )
    official_btn.pack(side="left", padx=(s(8), 0))

    dismiss_btn = tk.Label(
        footer,
        text="知道了",
        font=("Microsoft YaHei UI", 9),
        fg=TEXT_MUTED,
        bg=BG,
        cursor="hand2",
        padx=s(6),
        pady=s(6),
    )
    dismiss_btn.pack(side="right")

    # Bottom auto-close progress bar
    progress_track = tk.Frame(outer, bg="#1E2533", height=s(3))
    progress_track.pack(fill="x", side="bottom")
    progress_fill = tk.Frame(progress_track, bg=ACCENT, height=s(3), width=inner_w)
    progress_fill.place(x=0, y=0, width=inner_w, height=s(3))

    state: dict[str, Any] = {
        "closed": False,
        "paused": False,
        "translating": False,
        "elapsed_ms": 0,
        "lang": initial_lang,
        "zh_headline": zh_headline,
        "zh_summary": zh_summary,
        "zh_improvements": zh_improvements,
    }
    total_ms = duration_sec * 1000

    w_left, w_top, w_right, w_bottom = _get_work_area()
    margin = s(18)

    def relayout_geometry(animate: bool = False) -> tuple[int, int, int]:
        root.update_idletasks()
        req_h = max(s(190), root.winfo_reqheight())
        pos_x = max(w_left + s(8), w_right - card_w - margin)
        target_y = max(w_top + s(8), w_bottom - req_h - margin)
        if not animate:
            root.geometry(f"{card_w}x{req_h}+{pos_x}+{target_y}")
        return req_h, pos_x, target_y

    def render_language_content(relayout: bool = True) -> None:
        is_zh = state["lang"] == "zh"
        if is_zh:
            hl_text = state["zh_headline"] or en_headline
            lines = state["zh_improvements"][:3]
            if not lines and (state["zh_summary"] or en_summary):
                lines = [state["zh_summary"] or en_summary]
            if not lines:
                lines = en_improvements[:3]
            translate_btn.configure(text="原文 EN", fg=TRANS_ACTIVE_FG, bg=TRANS_ACTIVE_BG)
        else:
            hl_text = en_headline
            lines = en_improvements[:3] if en_improvements else ([en_summary] if en_summary else [])
            translate_btn.configure(text="译 中文", fg=TRANS_FG, bg=TRANS_BG)

        hl_lbl.configure(text=_truncate(hl_text, 95))
        for idx, lbl in enumerate(bullet_labels):
            txt = lines[idx] if idx < len(lines) else ""
            lbl.configure(text=f"• {_truncate(txt, 88)}" if txt else "")

        if relayout:
            relayout_geometry(animate=False)

    def close_toast(_evt=None) -> None:
        if state["closed"]:
            return
        state["closed"] = True
        try:
            root.destroy()
        except tk.TclError:
            pass

    def open_details(_evt=None) -> None:
        try:
            if viewer_path.exists():
                open_viewer_window(viewer_path, mode=viewer_mode, url_hash=f"lang={state['lang']}")
            else:
                webbrowser.open(official_url)
        finally:
            close_toast()

    def open_official(_evt=None) -> None:
        try:
            webbrowser.open(official_url)
        finally:
            close_toast()

    def toggle_translate(_evt=None) -> None:
        if state["closed"] or state["translating"]:
            return
        if state["lang"] == "zh":
            state["lang"] = "en"
            render_language_content(relayout=True)
            return

        has_zh = bool(state["zh_headline"] or any(x for x in state["zh_improvements"]))
        if has_zh:
            state["lang"] = "zh"
            render_language_content(relayout=True)
            return

        # Lazy-translate in background thread if offline at launch
        state["translating"] = True
        translate_btn.configure(text="翻译中…", fg=TEXT_SECONDARY, bg=SURFACE)

        def worker() -> None:
            try:
                inputs = [en_headline, en_summary] + en_improvements[:3]
                res = translate_texts_en_to_zh(inputs, timeout=8)
                zh_h = res[0] if len(res) > 0 else ""
                zh_s = res[1] if len(res) > 1 else ""
                zh_imps = res[2:]
                err = None
            except Exception as exc:
                zh_h, zh_s, zh_imps, err = "", "", [], str(exc)

            def apply_res() -> None:
                if state["closed"]:
                    return
                state["translating"] = False
                if err or (not zh_h and not any(zh_imps)):
                    translate_btn.configure(text="译失败", fg=AMBER_FG, bg=AMBER_BG)
                    return
                state["zh_headline"] = zh_h
                state["zh_summary"] = zh_s
                state["zh_improvements"] = zh_imps
                state["lang"] = "zh"
                render_language_content(relayout=True)

            try:
                root.after(0, apply_res)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def set_body_bg(color: str) -> None:
        for w in clickable_widgets:
            try:
                if w.cget("bg") != AMBER_BG:
                    w.configure(bg=color)
            except tk.TclError:
                pass

    for w in clickable_widgets:
        w.bind("<Button-1>", open_details)
        w.bind("<Enter>", lambda _e: set_body_bg(SURFACE_HOVER))
        w.bind("<Leave>", lambda _e: set_body_bg(SURFACE))

    primary_btn.bind("<Button-1>", open_details)
    primary_btn.bind("<Enter>", lambda _e: primary_btn.configure(bg=ACCENT_HOVER))
    primary_btn.bind("<Leave>", lambda _e: primary_btn.configure(bg=ACCENT))

    translate_btn.bind("<Button-1>", toggle_translate)
    official_btn.bind("<Button-1>", open_official)
    official_btn.bind("<Enter>", lambda _e: official_btn.configure(bg=SURFACE_HOVER, fg=TEXT_PRIMARY))
    official_btn.bind("<Leave>", lambda _e: official_btn.configure(bg=SURFACE, fg=TEXT_SECONDARY))

    dismiss_btn.bind("<Button-1>", close_toast)
    dismiss_btn.bind("<Enter>", lambda _e: dismiss_btn.configure(fg=TEXT_PRIMARY))
    dismiss_btn.bind("<Leave>", lambda _e: dismiss_btn.configure(fg=TEXT_MUTED))

    close_btn.bind("<Button-1>", close_toast)
    close_btn.bind("<Enter>", lambda _e: close_btn.configure(fg=TEXT_PRIMARY))
    close_btn.bind("<Leave>", lambda _e: close_btn.configure(fg=TEXT_MUTED))

    root.bind("<Escape>", close_toast)

    render_language_content(relayout=False)
    req_h, pos_x, target_y = relayout_geometry(animate=True)
    start_y = target_y + s(18)
    root.geometry(f"{card_w}x{req_h}+{pos_x}+{start_y}")
    root.deiconify()

    steps = 10
    def animate_in(step: int = 1) -> None:
        if state["closed"]:
            return
        t = step / steps
        cur_y = int(start_y + (target_y - start_y) * t)
        root.geometry(f"{card_w}x{req_h}+{pos_x}+{cur_y}")
        try:
            root.attributes("-alpha", min(0.98, 0.25 + 0.73 * t))
        except tk.TclError:
            pass
        if step < steps:
            root.after(14, lambda: animate_in(step + 1))

    def check_pointer_inside() -> bool:
        try:
            px, py = root.winfo_pointerxy()
            rx = root.winfo_rootx()
            ry = root.winfo_rooty()
            rw = root.winfo_width()
            rh = root.winfo_height()
            return rx <= px <= (rx + rw) and ry <= py <= (ry + rh)
        except tk.TclError:
            return False

    def tick() -> None:
        if state["closed"]:
            return
        state["paused"] = check_pointer_inside() or state["translating"]
        if not state["paused"]:
            state["elapsed_ms"] += 100
            remain_ratio = max(0.0, 1.0 - (state["elapsed_ms"] / total_ms))
            progress_fill.place(x=0, y=0, width=max(0, int(inner_w * remain_ratio)), height=s(3))
            if state["elapsed_ms"] >= total_ms:
                close_toast()
                return
        root.after(100, tick)

    root.after(10, lambda: animate_in(1))
    root.after(150, tick)
    root.mainloop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Update Notifier Toast Popup")
    parser.add_argument("--payload", required=True, help="Path to JSON payload file")
    args = parser.parse_args()

    payload_path = Path(args.payload)
    if not payload_path.exists():
        return 1
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    return show_toast_window(payload)


if __name__ == "__main__":
    sys.exit(main())
