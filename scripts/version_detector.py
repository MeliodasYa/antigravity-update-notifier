"""Detect local Antigravity.exe installation and precise FileVersion."""

from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any


def get_default_exe_path() -> Path:
    override = os.environ.get("ANTIGRAVITY_EXE_PATH", "").strip()
    if override:
        return Path(override)
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "Programs" / "antigravity" / "Antigravity.exe"
    return Path.home() / "AppData" / "Local" / "Programs" / "antigravity" / "Antigravity.exe"


def normalize_version(raw: str) -> str:
    cleaned = (raw or "").strip().lstrip("vV")
    parts = [int(p) for p in re.findall(r"\d+", cleaned)]
    if not parts:
        return ""
    while len(parts) > 3 and parts[-1] == 0:
        parts.pop()
    return ".".join(str(p) for p in parts[:4])


def parse_version_tuple(version: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", version or "")]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums[:4])


def compare_versions(v1: str, v2: str) -> int:
    """Return -1 if v1 < v2, 0 if equal, 1 if v1 > v2."""
    t1 = parse_version_tuple(v1)
    t2 = parse_version_tuple(v2)
    if t1 < t2:
        return -1
    if t1 > t2:
        return 1
    return 0


class _VS_FIXEDFILEINFO(ctypes.Structure):
    _fields_ = [
        ("dwSignature", ctypes.c_uint32),
        ("dwStrucVersion", ctypes.c_uint32),
        ("dwFileVersionMS", ctypes.c_uint32),
        ("dwFileVersionLS", ctypes.c_uint32),
        ("dwProductVersionMS", ctypes.c_uint32),
        ("dwProductVersionLS", ctypes.c_uint32),
        ("dwFileFlagsMask", ctypes.c_uint32),
        ("dwFileFlags", ctypes.c_uint32),
        ("dwFileOS", ctypes.c_uint32),
        ("dwFileType", ctypes.c_uint32),
        ("dwFileSubtype", ctypes.c_uint32),
        ("dwFileDateMS", ctypes.c_uint32),
        ("dwFileDateLS", ctypes.c_uint32),
    ]


def _win32_file_version(exe_path: Path) -> str:
    version_dll = ctypes.windll.version
    path_str = str(exe_path)
    handle = ctypes.c_uint32(0)
    size = version_dll.GetFileVersionInfoSizeW(path_str, ctypes.byref(handle))
    if not size:
        return ""
    buf = ctypes.create_string_buffer(size)
    if not version_dll.GetFileVersionInfoW(path_str, 0, size, buf):
        return ""
    ptr = ctypes.c_void_p()
    length = ctypes.c_uint32(0)
    if not version_dll.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
        return ""
    if not ptr.value or length.value < ctypes.sizeof(_VS_FIXEDFILEINFO):
        return ""
    info = _VS_FIXEDFILEINFO.from_address(ptr.value)
    if info.dwSignature != 0xFEEF04BD:
        return ""
    major = (info.dwFileVersionMS >> 16) & 0xFFFF
    minor = info.dwFileVersionMS & 0xFFFF
    patch = (info.dwFileVersionLS >> 16) & 0xFFFF
    build = info.dwFileVersionLS & 0xFFFF
    if build:
        return f"{major}.{minor}.{patch}.{build}"
    return f"{major}.{minor}.{patch}"


def _powershell_file_version(exe_path: Path) -> str:
    escaped = str(exe_path).replace("'", "''")
    cmd = f"(Get-Item -LiteralPath '{escaped}').VersionInfo.FileVersion"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=creationflags,
    )
    if res.returncode == 0:
        return res.stdout.strip()
    return ""


def get_exe_file_version(exe_path: Path) -> tuple[str, str]:
    """Return (normalized_version, raw_version)."""
    raw = ""
    if os.name == "nt":
        try:
            raw = _win32_file_version(exe_path)
        except Exception:
            raw = ""
        if not raw:
            try:
                raw = _powershell_file_version(exe_path)
            except Exception:
                raw = ""
    return normalize_version(raw), raw


def detect_local_antigravity(exe_path: Path | None = None) -> dict[str, Any]:
    target = exe_path or get_default_exe_path()
    if not target.exists():
        return {
            "installed": False,
            "version": "",
            "raw_version": "",
            "exe_path": str(target),
            "exe_mtime": 0.0,
            "exe_size": 0,
            "updater_pending": False,
            "pending_info": None,
        }

    stat = target.stat()
    norm_ver, raw_ver = get_exe_file_version(target)

    local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    pending_json = local_app / "antigravity-updater" / "pending" / "update-info.json"
    pending_info: dict[str, Any] | None = None
    if pending_json.exists():
        try:
            data = json.loads(pending_json.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                pending_info = data
        except (OSError, json.JSONDecodeError):
            pending_info = None

    return {
        "installed": True,
        "version": norm_ver,
        "raw_version": raw_ver,
        "exe_path": str(target),
        "exe_mtime": round(stat.st_mtime, 3),
        "exe_size": stat.st_size,
        "updater_pending": pending_info is not None,
        "pending_info": pending_info,
    }


if __name__ == "__main__":
    print(json.dumps(detect_local_antigravity(), ensure_ascii=False, indent=2))
