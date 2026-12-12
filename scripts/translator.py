"""English <-> Simplified Chinese translator with local persistent caching."""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from typing import Any

from storage import StateStore, now_iso

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t"
MAX_BATCH_ITEMS = 8
MAX_BATCH_CHARS = 1800

_TERM_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"反重力"), "Antigravity"),
    (re.compile(r"MCP\s*应用"), "MCP App"),
    (re.compile(r"蜂群"), "Swarm"),
    (re.compile(r"视图使用"), "View Usage"),
    (re.compile(r"查看用法"), "View Usage"),
]


def _post_process_zh(text: str) -> str:
    out = (text or "").strip()
    for pat, repl in _TERM_FIXES:
        out = pat.sub(repl, out)
    return out


def _call_google_translate_single(text: str, timeout: int = 8) -> str:
    clean = (text or "").replace("\r\n", " ").replace("\n", " ").strip()
    if not clean:
        return ""
    body = urllib.parse.urlencode({"q": clean}).encode("utf-8")
    req = urllib.request.Request(
        TRANSLATE_URL,
        data=body,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    segments = data[0] if isinstance(data, list) and data else []
    translated = "".join(str(seg[0]) for seg in segments if isinstance(seg, list) and seg and seg[0])
    return _post_process_zh(translated)


def _translate_batch(items: list[str], timeout: int = 8) -> list[str]:
    if not items:
        return []
    if len(items) == 1:
        return [_call_google_translate_single(items[0], timeout=timeout)]

    sanitized = [(t or "").replace("\r\n", " ").replace("\n", " ").strip() for t in items]
    joined = "\n".join(sanitized)
    body = urllib.parse.urlencode({"q": joined}).encode("utf-8")
    req = urllib.request.Request(
        TRANSLATE_URL,
        data=body,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    segments = data[0] if isinstance(data, list) and data else []
    combined = "".join(str(seg[0]) for seg in segments if isinstance(seg, list) and seg and seg[0])
    lines = [line.strip() for line in combined.splitlines()]

    if len(lines) == len(items):
        return [_post_process_zh(line) for line in lines]

    # Strict 1-to-1 fallback if newline alignment shifted
    return [_call_google_translate_single(item, timeout=timeout) for item in sanitized]


def translate_texts_en_to_zh(texts: list[str], timeout: int = 8) -> list[str]:
    """Batch-translate English strings to Simplified Chinese with strict 1-to-1 ordering."""
    if not texts:
        return []

    results = [""] * len(texts)
    non_empty_indices: list[int] = []
    for idx, text in enumerate(texts):
        clean = (text or "").strip()
        if not clean:
            results[idx] = ""
        elif re.fullmatch(r"[\d\W_]+", clean):
            results[idx] = clean
        else:
            non_empty_indices.append(idx)

    batch_indices: list[int] = []
    batch_texts: list[str] = []
    batch_chars = 0

    def flush() -> None:
        nonlocal batch_indices, batch_texts, batch_chars
        if not batch_texts:
            return
        translated = _translate_batch(batch_texts, timeout=timeout)
        for idx, zh in zip(batch_indices, translated):
            results[idx] = zh
        batch_indices = []
        batch_texts = []
        batch_chars = 0

    for idx in non_empty_indices:
        t = (texts[idx] or "").replace("\r\n", " ").replace("\n", " ").strip()
        if batch_texts and (len(batch_texts) >= MAX_BATCH_ITEMS or (batch_chars + len(t) + 1) > MAX_BATCH_CHARS):
            flush()
        batch_indices.append(idx)
        batch_texts.append(t)
        batch_chars += len(t) + 1

    flush()
    return results


def get_release_cache_key(product: str, version: str) -> str:
    return f"{(product or 'Antigravity App').strip()}@{(version or '').strip().lstrip('vV')}"


def compute_release_hash(release: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "headline": release.get("headline") or "",
            "summary": release.get("summary") or "",
            "improvements": release.get("improvements") or [],
            "fixes": release.get("fixes") or [],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def translate_release(store: StateStore, release: dict[str, Any], force: bool = False, timeout: int = 10) -> dict[str, Any]:
    """Translate full release entry (headline, summary, improvements, fixes) and persist cache."""
    product = str(release.get("product") or "Antigravity App")
    version = str(release.get("version") or "")
    key = get_release_cache_key(product, version)
    rel_hash = compute_release_hash(release)

    cache = store.load_translations_cache()
    existing = cache.get(key)
    if (
        not force
        and isinstance(existing, dict)
        and existing.get("hash") == rel_hash
        and len(existing.get("improvements") or []) == len(release.get("improvements") or [])
        and len(existing.get("fixes") or []) == len(release.get("fixes") or [])
    ):
        return existing

    headline = str(release.get("headline") or "")
    summary = str(release.get("summary") or "")
    improvements = [str(x) for x in (release.get("improvements") or [])]
    fixes = [str(x) for x in (release.get("fixes") or [])]

    all_inputs = [headline, summary] + improvements + fixes
    translated = translate_texts_en_to_zh(all_inputs, timeout=timeout)

    imp_end = 2 + len(improvements)
    entry = {
        "product": product,
        "version": version,
        "hash": rel_hash,
        "headline": translated[0] if len(translated) > 0 else "",
        "summary": translated[1] if len(translated) > 1 else "",
        "improvements": translated[2:imp_end],
        "fixes": translated[imp_end:],
        "translated_at": now_iso(),
    }

    cache[key] = entry
    store.save_translations_cache(cache)
    return entry


def translate_toast_preview(store: StateStore, release: dict[str, Any], timeout: int = 5) -> dict[str, Any]:
    """Fast preview translation for toast popup: reuse full cache if present, else translate top 3 items."""
    product = str(release.get("product") or "Antigravity App")
    version = str(release.get("version") or "")
    key = get_release_cache_key(product, version)
    rel_hash = compute_release_hash(release)

    cache = store.load_translations_cache()
    existing = cache.get(key)
    if isinstance(existing, dict) and existing.get("hash") == rel_hash:
        return {
            "headline": existing.get("headline") or "",
            "summary": existing.get("summary") or "",
            "improvements": list(existing.get("improvements") or [])[:3],
            "from_cache": True,
        }

    headline = str(release.get("headline") or "")
    summary = str(release.get("summary") or "")
    top_imps = [str(x) for x in (release.get("improvements") or [])[:3]]
    translated = translate_texts_en_to_zh([headline, summary] + top_imps, timeout=timeout)
    return {
        "headline": translated[0] if len(translated) > 0 else "",
        "summary": translated[1] if len(translated) > 1 else "",
        "improvements": translated[2:],
        "from_cache": False,
    }


if __name__ == "__main__":
    sample = [
        "Continuing automations, account privacy toggle, and context quota indicator",
        "Enabled scheduled automations on your computer to continue in the same conversation across runs.",
    ]
    print(json.dumps(translate_texts_en_to_zh(sample), ensure_ascii=False, indent=2))
