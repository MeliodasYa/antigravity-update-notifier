"""Fetch and parse official Antigravity Markdown changelog with local cache."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from storage import StateStore, now_iso
from version_detector import compare_versions, normalize_version

CHANGELOG_URL = "https://antigravity.google/docs/changelog.md"
OFFICIAL_RELEASES_BASE = "https://antigravity.google"
MAX_RELEASES_PER_PRODUCT = 20

PRODUCT_ORDER = [
    "Antigravity App",
    "Antigravity CLI",
    "Antigravity IDE",
    "IDE Extensions",
    "Antigravity SDK",
]

_PRODUCT_RE = re.compile(r"^##\s+(.+?)\s*$")
_RELEASE_RE = re.compile(r'^###\s+\[(v?[^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)\s*$')
_HEADLINE_RE = re.compile(r"^###\s+(.+?)\s*$")
_DATE_RE = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}$"
)
_SECTION_LABEL_RE = re.compile(r"^\*\*([^*]+?):?\*\*:?\s*$")
_BULLET_RE = re.compile(r"^\*\s+(.*)$")


def _clean_md_inline(text: str) -> str:
    # Convert markdown links [label](url) -> label for compact plain-text previews
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "").replace("__", "")
    return re.sub(r"\s+", " ", text).strip()


def _parse_release_block(
    product: str,
    version_label: str,
    rel_url: str,
    block_lines: list[str],
) -> dict[str, Any]:
    norm_ver = normalize_version(version_label) or version_label.lstrip("vV")
    full_url = (
        rel_url
        if rel_url.startswith("http")
        else f"{OFFICIAL_RELEASES_BASE}{rel_url if rel_url.startswith('/') else '/' + rel_url}"
    )

    is_latest = False
    date_str = ""
    headline = ""
    summary_parts: list[str] = []
    improvements: list[str] = []
    fixes: list[str] = []
    other_sections: dict[str, list[str]] = {}

    current_section: str | None = None
    active_list: list[str] | None = None

    for raw_line in block_lines:
        stripped = raw_line.strip()
        if stripped == "---":
            break
        if stripped.startswith("Model launch"):
            # Stop before standalone model launch banner interleaved between releases
            break

        if not headline and stripped == "Latest":
            is_latest = True
            continue
        if not date_str and _DATE_RE.match(stripped):
            date_str = stripped
            continue

        m_head = _HEADLINE_RE.match(stripped)
        if m_head and not headline:
            headline = _clean_md_inline(m_head.group(1))
            continue

        m_sec = _SECTION_LABEL_RE.match(stripped)
        if m_sec:
            sec_name = m_sec.group(1).strip().rstrip(":")
            low = sec_name.lower()
            current_section = sec_name
            if "improvement" in low or "feature" in low or "new" in low:
                active_list = improvements
            elif "fix" in low:
                active_list = fixes
            else:
                active_list = other_sections.setdefault(sec_name, [])
            continue

        m_bul = _BULLET_RE.match(stripped)
        if m_bul and active_list is not None:
            item = _clean_md_inline(m_bul.group(1))
            if item:
                active_list.append(item)
            continue

        if active_list is not None and raw_line.startswith(("  ", "\t")) and stripped:
            # Continuation line of previous bullet
            if active_list:
                active_list[-1] = f"{active_list[-1]} {_clean_md_inline(stripped)}".strip()
            continue

        if not current_section and stripped:
            summary_parts.append(_clean_md_inline(stripped))

    raw_md = "\n".join(
        [f"### [{version_label}]({full_url})"] + block_lines
    ).strip()

    return {
        "product": product,
        "version": norm_ver,
        "tag": version_label if version_label.startswith("v") else f"v{norm_ver}",
        "url": full_url,
        "is_latest": is_latest,
        "date": date_str,
        "headline": headline,
        "summary": " ".join(summary_parts).strip(),
        "improvements": improvements,
        "fixes": fixes,
        "other_sections": other_sections,
        "improvement_count": len(improvements),
        "fix_count": len(fixes),
        "raw_markdown": raw_md,
    }


def parse_changelog_markdown(markdown_text: str) -> dict[str, Any]:
    lines = markdown_text.splitlines()
    products: dict[str, list[dict[str, Any]]] = {}

    current_product: str | None = None
    current_ver_label: str | None = None
    current_url: str = ""
    current_block: list[str] = []

    def flush_release() -> None:
        nonlocal current_ver_label, current_url, current_block
        if current_product and current_ver_label:
            bucket = products.setdefault(current_product, [])
            if len(bucket) < MAX_RELEASES_PER_PRODUCT:
                bucket.append(
                    _parse_release_block(current_product, current_ver_label, current_url, current_block)
                )
        current_ver_label = None
        current_url = ""
        current_block = []

    for line in lines:
        m_prod = _PRODUCT_RE.match(line)
        if m_prod:
            flush_release()
            current_product = m_prod.group(1).strip()
            products.setdefault(current_product, [])
            continue

        if not current_product:
            continue

        m_rel = _RELEASE_RE.match(line.strip())
        if m_rel:
            flush_release()
            current_ver_label = m_rel.group(1).strip()
            current_url = m_rel.group(2).strip()
            current_block = []
            continue

        if current_ver_label is not None:
            current_block.append(line)

    flush_release()

    ordered_products: dict[str, list[dict[str, Any]]] = {}
    for p in PRODUCT_ORDER:
        if p in products:
            ordered_products[p] = products[p]
    for p, items in products.items():
        if p not in ordered_products and items:
            ordered_products[p] = items

    return {
        "source_url": CHANGELOG_URL,
        "fetched_at": now_iso(),
        "fetched_ts": time.time(),
        "products": ordered_products,
    }


def fetch_and_parse_changelog(timeout: int = 12) -> dict[str, Any]:
    req = urllib.request.Request(
        CHANGELOG_URL,
        headers={
            "User-Agent": "Antigravity-Update-Notifier/1.0 (+https://antigravity.google)",
            "Accept": "text/markdown, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_bytes = resp.read()
    text = raw_bytes.decode("utf-8", errors="replace")
    return parse_changelog_markdown(text)


def get_changelog_with_cache(
    store: StateStore,
    force_refresh: bool = False,
    max_age_sec: int = 1800,
) -> dict[str, Any]:
    cached = store.load_changelog_cache()
    now_ts = time.time()
    if cached and not force_refresh:
        fetched_ts = float(cached.get("fetched_ts") or 0.0)
        if (now_ts - fetched_ts) < max_age_sec and cached.get("products"):
            result = dict(cached)
            result["from_cache"] = True
            result["stale"] = False
            return result

    try:
        fresh = fetch_and_parse_changelog(timeout=12)
        if fresh.get("products"):
            store.save_changelog_cache(fresh)
            fresh["from_cache"] = False
            fresh["stale"] = False
            return fresh
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        store.append_log(f"Changelog fetch failed: {exc}")
        if cached:
            fallback = dict(cached)
            fallback["from_cache"] = True
            fallback["stale"] = True
            fallback["fetch_error"] = str(exc)
            return fallback
        return {
            "source_url": CHANGELOG_URL,
            "fetched_at": "",
            "fetched_ts": 0.0,
            "products": {},
            "from_cache": False,
            "stale": True,
            "fetch_error": str(exc),
        }

    return cached or {"source_url": CHANGELOG_URL, "fetched_at": "", "fetched_ts": 0.0, "products": {}}


def find_release_for_version(
    changelog_data: dict[str, Any],
    version: str,
    product: str = "Antigravity App",
    from_version: str = "",
) -> dict[str, Any]:
    products = changelog_data.get("products") or {}
    releases: list[dict[str, Any]] = products.get(product) or []
    target = normalize_version(version)

    exact: dict[str, Any] | None = None
    for rel in releases:
        if normalize_version(rel.get("version", "")) == target:
            exact = rel
            break

    latest = releases[0] if releases else None
    matched = exact or latest

    # Also collect intermediate releases if upgraded across >1 versions
    intermediate: list[dict[str, Any]] = []
    if from_version and target and compare_versions(target, from_version) > 0:
        for rel in releases:
            rv = normalize_version(rel.get("version", ""))
            if rv and compare_versions(rv, from_version) > 0 and compare_versions(rv, target) <= 0:
                intermediate.append(rel)

    return {
        "product": product,
        "requested_version": target,
        "exact_match": exact is not None,
        "release": matched,
        "latest_available": latest,
        "intermediate_releases": intermediate,
        "pending_sync": bool(target and exact is None),
    }


if __name__ == "__main__":
    data = fetch_and_parse_changelog()
    app_list = data.get("products", {}).get("Antigravity App", [])
    summary = [
        {
            "version": r["version"],
            "date": r["date"],
            "headline": r["headline"],
            "improvements": r["improvement_count"],
            "fixes": r["fix_count"],
        }
        for r in app_list[:5]
    ]
    print(json.dumps({"products": list(data["products"].keys()), "top_app": summary}, ensure_ascii=False, indent=2))
