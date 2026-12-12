"""Shared update detection, changelog resolution, translation caching, viewer generation, and toast orchestration."""

from __future__ import annotations

from typing import Any

from changelog_fetcher import find_release_for_version, get_changelog_with_cache
from storage import StateStore, now_iso
from toast_popup import launch_toast_detached
from translator import translate_release, translate_toast_preview
from version_detector import compare_versions, detect_local_antigravity, normalize_version
from viewer_generator import generate_viewer_html, open_viewer_window


def _safe_pretranslate_release(store: StateStore, release: dict[str, Any] | None) -> None:
    if not release or not release.get("version"):
        return
    try:
        translate_release(store, release, force=False, timeout=8)
    except Exception as exc:
        store.append_log(f"Pretranslate release failed (non-fatal): {exc}")


def build_toast_payload(
    store: StateStore,
    version: str,
    from_version: str,
    match_info: dict[str, Any],
    viewer_path: str,
) -> dict[str, Any]:
    state = store.load_state()
    settings = state.get("settings") or {}
    rel = match_info.get("release") or {}
    pending_sync = bool(match_info.get("pending_sync", False))
    improvements = list(rel.get("improvements") or [])

    zh_preview = {"headline": "", "summary": "", "improvements": []}
    if rel:
        try:
            zh_preview = translate_toast_preview(store, rel, timeout=5)
        except Exception as exc:
            store.append_log(f"Toast preview translate failed (non-fatal): {exc}")

    return {
        "version": version,
        "from_version": from_version,
        "date": rel.get("date") or "",
        "headline": rel.get("headline") or f"Antigravity v{version} 已更新",
        "summary": rel.get("summary") or "",
        "improvements": improvements,
        "zh_headline": zh_preview.get("headline") or "",
        "zh_summary": zh_preview.get("summary") or "",
        "zh_improvements": list(zh_preview.get("improvements") or []),
        "default_lang": str(settings.get("default_lang") or "en"),
        "improvement_count": int(rel.get("improvement_count") or len(improvements)),
        "fix_count": int(rel.get("fix_count") or len(rel.get("fixes") or [])),
        "pending_sync": pending_sync,
        "viewer_path": viewer_path,
        "viewer_mode": str(settings.get("viewer_mode") or "app_window"),
        "official_url": rel.get("url") or "https://antigravity.google/docs/changelog",
        "duration_sec": int(settings.get("popup_duration_sec") or 18),
    }


def _record_history_entry(
    state: dict[str, Any],
    version: str,
    from_version: str,
    headline: str,
    trigger: str,
) -> None:
    history = state.get("update_history")
    if not isinstance(history, list):
        history = []
    if history and str(history[0].get("version") or "") == version:
        history[0]["headline"] = headline or history[0].get("headline", "")
        history[0]["last_seen_at"] = now_iso()
    else:
        history.insert(
            0,
            {
                "version": version,
                "from_version": from_version,
                "headline": headline,
                "detected_at": now_iso(),
                "trigger": trigger,
            },
        )
    state["update_history"] = history[:30]


def check_and_handle_update(
    store: StateStore,
    trigger: str = "startup",
    force_popup: bool = False,
    force_refresh: bool = False,
) -> dict[str, Any]:
    local_info = detect_local_antigravity()
    current_version = str(local_info.get("version") or "")
    exe_mtime = float(local_info.get("exe_mtime") or 0.0)

    state = store.load_state()
    settings = state.get("settings") or {}
    last_notified = str(state.get("last_notified_version") or "")
    last_seen = str(state.get("last_seen_version") or "")
    pending_ver = str(state.get("pending_changelog_version") or "")

    version_changed = bool(current_version and current_version != last_notified)
    need_pending_retry = bool(pending_ver and current_version == pending_ver)
    should_fetch = force_refresh or version_changed or need_pending_retry or (store.load_changelog_cache() is None)

    changelog_data = get_changelog_with_cache(
        store,
        force_refresh=force_refresh or version_changed or need_pending_retry,
        max_age_sec=1800,
    ) if should_fetch else (store.load_changelog_cache() or get_changelog_with_cache(store, force_refresh=False))

    default_product = str(settings.get("default_product") or "Antigravity App")
    from_version = last_notified if (last_notified and last_notified != current_version) else ""

    match_info = find_release_for_version(
        changelog_data,
        current_version,
        product="Antigravity App",
        from_version=from_version,
    )
    rel = match_info.get("release") or {}

    if version_changed or force_popup or force_refresh:
        _safe_pretranslate_release(store, rel)

    viewer_path = generate_viewer_html(
        store,
        changelog_data,
        current_version=current_version,
        focus_version=current_version or (rel.get("version") or ""),
        from_version=from_version,
        product=default_product,
    )

    popup_launched = False
    popup_reason = "no_new_version"

    should_popup = force_popup or (version_changed and bool(settings.get("auto_popup", True)))
    if should_popup and current_version:
        if force_popup or store.acquire_popup_cooldown(current_version, cooldown_sec=45):
            payload = build_toast_payload(
                store,
                version=current_version,
                from_version=from_version,
                match_info=match_info,
                viewer_path=str(viewer_path),
            )
            launch_toast_detached(payload, store)
            popup_launched = True
            popup_reason = "forced" if force_popup else "version_updated"
        else:
            popup_reason = "cooldown_skipped"
    elif version_changed and not settings.get("auto_popup", True):
        popup_reason = "auto_popup_disabled"

    def mutate(st: dict[str, Any]) -> None:
        st["last_check_at"] = now_iso()
        if current_version:
            st["last_seen_version"] = current_version
            st["last_seen_exe_mtime"] = exe_mtime
            if match_info.get("pending_sync"):
                st["pending_changelog_version"] = current_version
            else:
                st["pending_changelog_version"] = ""
            if version_changed:
                _record_history_entry(
                    st,
                    version=current_version,
                    from_version=from_version,
                    headline=str(rel.get("headline") or ""),
                    trigger=trigger,
                )
            if popup_launched or (version_changed and not settings.get("auto_popup", True)):
                st["last_notified_version"] = current_version
            if popup_launched:
                st["last_popup_at"] = now_iso()

    updated_state = store.update_state(mutate)
    store.append_log(
        f"Check ({trigger}): current={current_version or 'none'} last_notified={last_notified or 'none'} "
        f"popup={popup_launched} ({popup_reason})"
    )

    return {
        "local": local_info,
        "current_version": current_version,
        "previous_version": from_version or last_seen,
        "version_changed": version_changed,
        "popup_launched": popup_launched,
        "popup_reason": popup_reason,
        "viewer_path": str(viewer_path),
        "match_info": match_info,
        "changelog_fetched_at": changelog_data.get("fetched_at") or "",
        "changelog_stale": bool(changelog_data.get("stale", False)),
        "state": updated_state,
    }


def show_popup_for_version(
    store: StateStore,
    version: str | None = None,
    from_version: str | None = None,
    mark_notified: bool = True,
) -> dict[str, Any]:
    local_info = detect_local_antigravity()
    target_ver = normalize_version(version or "") or str(local_info.get("version") or "")
    changelog_data = get_changelog_with_cache(store, force_refresh=False, max_age_sec=1800)

    state = store.load_state()
    prev_ver = normalize_version(from_version or "")
    if not prev_ver:
        prev_ver = str(state.get("last_notified_version") or "")
        if prev_ver == target_ver:
            app_releases = (changelog_data.get("products") or {}).get("Antigravity App") or []
            for idx, r in enumerate(app_releases):
                if normalize_version(r.get("version", "")) == target_ver and idx + 1 < len(app_releases):
                    prev_ver = normalize_version(app_releases[idx + 1].get("version", ""))
                    break
            if prev_ver == target_ver:
                prev_ver = ""

    match_info = find_release_for_version(
        changelog_data,
        target_ver,
        product="Antigravity App",
        from_version=prev_ver,
    )
    rel = match_info.get("release") or {}
    if not target_ver and rel:
        target_ver = str(rel.get("version") or "")

    _safe_pretranslate_release(store, rel)

    viewer_path = generate_viewer_html(
        store,
        changelog_data,
        current_version=str(local_info.get("version") or target_ver),
        focus_version=target_ver,
        from_version=prev_ver,
        product="Antigravity App",
    )

    payload = build_toast_payload(
        store,
        version=target_ver,
        from_version=prev_ver,
        match_info=match_info,
        viewer_path=str(viewer_path),
    )
    launch_res = launch_toast_detached(payload, store)

    if mark_notified and local_info.get("version"):
        cur_local = str(local_info["version"])
        def mutate(st: dict[str, Any]) -> None:
            st["last_seen_version"] = cur_local
            st["last_notified_version"] = cur_local
            st["last_seen_exe_mtime"] = float(local_info.get("exe_mtime") or 0.0)
            st["last_popup_at"] = now_iso()
            _record_history_entry(
                st,
                version=cur_local,
                from_version=prev_ver if compare_versions(cur_local, prev_ver) > 0 else "",
                headline=str(rel.get("headline") or ""),
                trigger="popup",
            )
        store.update_state(mutate)

    return {
        "launched": launch_res["launched"],
        "pid": launch_res["pid"],
        "version": target_ver,
        "from_version": prev_ver,
        "headline": payload["headline"],
        "viewer_path": str(viewer_path),
    }


def open_viewer_for_version(
    store: StateStore,
    version: str | None = None,
    product: str | None = None,
    lang: str | None = None,
) -> dict[str, Any]:
    local_info = detect_local_antigravity()
    cur_ver = str(local_info.get("version") or "")
    state = store.load_state()
    settings = state.get("settings") or {}
    chosen_product = product or str(settings.get("default_product") or "Antigravity App")
    viewer_mode = str(settings.get("viewer_mode") or "app_window")

    changelog_data = get_changelog_with_cache(store, force_refresh=False, max_age_sec=1800)
    match_info = find_release_for_version(
        changelog_data,
        version or cur_ver,
        product=chosen_product,
    )
    if lang in ("zh", "bilingual"):
        _safe_pretranslate_release(store, match_info.get("release"))

    html_path = generate_viewer_html(
        store,
        changelog_data,
        current_version=cur_ver,
        focus_version=version or cur_ver,
        from_version="",
        product=chosen_product,
    )
    url_hash = f"lang={lang}" if lang in ("en", "zh", "bilingual") else ""
    return open_viewer_window(html_path, mode=viewer_mode, url_hash=url_hash)
