"""Generate offline self-contained release-notes.html viewer with EN/ZH/Bilingual toggle."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from storage import StateStore, atomic_write_text, now_iso
from version_detector import compare_versions, normalize_version

BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Antigravity Release Notes Viewer</title>
<style>
  :root {
    color-scheme: light dark;
    --bg: #f5f5f7;
    --surface: #ffffff;
    --surface-2: #f5f5f7;
    --glass: rgba(255, 255, 255, 0.76);
    --text: #1d1d1f;
    --text-2: rgba(29, 29, 31, 0.68);
    --text-3: rgba(29, 29, 31, 0.45);
    --border: rgba(60, 60, 67, 0.12);
    --fill: rgba(118, 118, 128, 0.12);
    --fill-hover: rgba(120, 120, 128, 0.18);
    --accent: #0071e3;
    --accent-hover: #0077ed;
    --accent-soft: rgba(0, 113, 227, 0.12);
    --green: #248a3d;
    --green-soft: rgba(52, 199, 89, 0.14);
    --amber: #c96a00;
    --amber-soft: rgba(255, 149, 0, 0.14);
    --shadow: 0 1px 2px rgba(0, 0, 0, 0.04), 0 8px 24px rgba(0, 0, 0, 0.05);
    --ease-spring: cubic-bezier(0.22, 1, 0.36, 1);
  }
  [data-theme="dark"] {
    --bg: #000000;
    --surface: #1c1c1e;
    --surface-2: #2c2c2e;
    --glass: rgba(28, 28, 30, 0.76);
    --text: #f5f5f7;
    --text-2: rgba(245, 245, 247, 0.68);
    --text-3: rgba(245, 245, 247, 0.45);
    --border: rgba(255, 255, 255, 0.12);
    --fill: rgba(118, 118, 128, 0.24);
    --fill-hover: rgba(120, 120, 128, 0.32);
    --accent: #0a84ff;
    --accent-hover: #409cff;
    --accent-soft: rgba(10, 132, 255, 0.18);
    --green: #30d158;
    --green-soft: rgba(48, 209, 88, 0.18);
    --amber: #ff9f0a;
    --amber-soft: rgba(255, 159, 10, 0.18);
    --shadow: 0 2px 8px rgba(0, 0, 0, 0.3), 0 12px 32px rgba(0, 0, 0, 0.36);
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "PingFang SC", "Segoe UI", sans-serif;
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: optimizeLegibility;
  }
  .topbar {
    position: sticky; top: 0; z-index: 20;
    background: var(--glass);
    backdrop-filter: blur(20px) saturate(180%);
    -webkit-backdrop-filter: blur(20px) saturate(180%);
    border-bottom: 1px solid var(--border);
    padding: 10px 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    flex-wrap: wrap;
  }
  .brand {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  .logo-dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: var(--accent);
    box-shadow: 0 0 0 4px var(--accent-soft);
  }
  .brand-title { font-size: 16px; font-weight: 600; letter-spacing: -0.02em; }
  .pill {
    display: inline-flex; align-items: center; gap: 5px;
    padding: 3px 10px; border-radius: 9999px;
    font-size: 12px; font-weight: 500;
    font-variant-numeric: tabular-nums;
    background: var(--fill); color: var(--text-2);
    border: 0;
  }
  .pill.green { background: var(--green-soft); color: var(--green); }
  .pill.accent { background: var(--accent-soft); color: var(--accent); }
  .pill.amber { background: var(--amber-soft); color: var(--amber); }
  .actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  button, a.btn {
    border: 0;
    background: var(--fill);
    color: var(--text);
    border-radius: 9999px;
    padding: 6px 13px;
    font-family: inherit;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px;
    transition: background .18s var(--ease-spring), transform .18s var(--ease-spring), opacity .18s;
  }
  button:hover:not(:disabled), a.btn:hover { background: var(--fill-hover); }
  button:active:not(:disabled), a.btn:active { transform: scale(0.98); }
  button:disabled { opacity: 0.48; cursor: default; }
  button.primary, a.btn.primary {
    background: var(--accent); color: #fff;
  }
  button.primary:hover:not(:disabled), a.btn.primary:hover {
    background: var(--accent-hover);
  }
  button.active-toggle {
    background: var(--green-soft); color: var(--green);
  }
  .tabs-bar {
    background: var(--glass);
    backdrop-filter: blur(20px) saturate(180%);
    -webkit-backdrop-filter: blur(20px) saturate(180%);
    border-bottom: 1px solid var(--border);
    padding: 8px 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  }
  .tabs {
    display: inline-flex; gap: 2px; flex-wrap: wrap;
    padding: 2px; border-radius: 10px;
    background: var(--fill);
  }
  .tab {
    padding: 5px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 500;
    background: transparent; color: var(--text-2);
  }
  .tab.active {
    background: var(--surface); color: var(--text);
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1), 0 1px 1px rgba(0, 0, 0, 0.04);
  }
  .controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .filter-seg {
    display: inline-flex; gap: 2px; padding: 2px; border-radius: 10px;
    background: var(--fill);
  }
  .search-input {
    background: var(--fill);
    color: var(--text);
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 6px 12px;
    font-family: inherit;
    font-size: 13px;
    width: 230px;
    outline: none;
    transition: background .18s, border-color .18s, box-shadow .18s;
  }
  .search-input:focus {
    background: var(--surface);
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }
  .layout {
    max-width: 1180px;
    margin: 18px auto;
    padding: 0 20px 36px;
    display: grid;
    grid-template-columns: 260px 1fr;
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 820px) {
    .layout { grid-template-columns: 1fr; }
    .sidebar { display: flex; overflow-x: auto; gap: 8px; padding: 10px !important; }
    .ver-item { min-width: 175px; margin-bottom: 0 !important; }
  }
  .sidebar {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 10px;
    box-shadow: var(--shadow);
    max-height: calc(100vh - 150px);
    overflow-y: auto;
    position: sticky; top: 120px;
  }
  .ver-item {
    width: 100%;
    text-align: left;
    display: flex; flex-direction: column; align-items: flex-start; gap: 3px;
    padding: 10px 12px;
    margin-bottom: 4px;
    border-radius: 10px;
    background: transparent;
    border: 1px solid transparent;
    font-variant-numeric: tabular-nums;
  }
  .ver-item:hover { background: var(--fill); }
  .ver-item.active {
    background: var(--accent-soft);
    border-color: transparent;
  }
  .ver-row { display: flex; align-items: center; justify-content: space-between; width: 100%; gap: 6px; }
  .ver-num { font-size: 14px; font-weight: 600; color: var(--text); font-variant-numeric: tabular-nums; }
  .ver-date { font-size: 11.5px; color: var(--text-3); font-variant-numeric: tabular-nums; }
  .ver-hl {
    font-size: 12px; color: var(--text-2);
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .main-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 24px 26px;
    box-shadow: var(--shadow);
  }
  .notice-banner {
    background: var(--amber-soft);
    color: var(--amber);
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 16px;
  }
  .release-head {
    display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; flex-wrap: wrap;
    border-bottom: 1px solid var(--border);
    padding-bottom: 16px;
    margin-bottom: 18px;
  }
  .release-title { font-size: 24px; font-weight: 700; letter-spacing: -0.03em; margin: 8px 0 6px; }
  .release-title-sub { font-size: 14px; font-weight: 400; color: var(--text-3); margin: 0 0 8px; }
  .release-summary { color: var(--text-2); margin: 0; font-size: 14.5px; }
  .release-summary-sub { color: var(--text-3); margin: 4px 0 0; font-size: 13px; }
  .section-block { margin-top: 22px; }
  .section-title {
    font-size: 14.5px; font-weight: 600; letter-spacing: -0.015em; margin: 0 0 10px;
    display: flex; align-items: center; gap: 7px;
    font-variant-numeric: tabular-nums;
  }
  .section-title svg { width: 16px; height: 16px; color: var(--accent); flex-shrink: 0; }
  ul.items {
    margin: 0; padding: 0; list-style: none;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }
  ul.items li {
    padding: 11px 15px;
    font-size: 13.8px;
    color: var(--text);
    position: relative;
  }
  ul.items li + li::before {
    content: "";
    position: absolute;
    top: 0; left: 15px; right: 0;
    height: 1px;
    background: var(--border);
  }
  .item-en-sub {
    margin-top: 5px;
    font-size: 12.4px;
    color: var(--text-3);
    border-top: 1px solid var(--border);
    padding-top: 5px;
  }
  .empty-state {
    text-align: center; color: var(--text-3); padding: 36px 16px; font-size: 14px;
  }
  .toast-msg {
    position: fixed; right: 20px; bottom: 20px; z-index: 50;
    background: var(--glass);
    backdrop-filter: blur(20px) saturate(180%);
    -webkit-backdrop-filter: blur(20px) saturate(180%);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 9px 15px; border-radius: 9999px;
    box-shadow: var(--shadow);
    font-size: 13px; font-weight: 500; opacity: 0; pointer-events: none; transition: opacity .2s;
  }
  .toast-msg.show { opacity: 1; }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <span class="logo-dot"></span>
      <span class="brand-title">Antigravity 更新详情查看器</span>
      <span id="installedBadge" class="pill green"></span>
      <span id="upgradeBadge" class="pill accent" style="display:none"></span>
    </div>
    <div class="actions">
      <button id="translateBtn" type="button">译为中文</button>
      <button id="bilingualBtn" type="button">双语对照</button>
      <button id="copyBtn" type="button">复制本版 Markdown</button>
      <a id="officialLink" class="btn primary" href="https://antigravity.google/docs/changelog" target="_blank" rel="noopener">官网完整日志 ↗</a>
      <button id="themeBtn" type="button">切换浅/深色</button>
    </div>
  </div>

  <div class="tabs-bar">
    <div id="productTabs" class="tabs"></div>
    <div class="controls">
      <div class="filter-seg">
        <button id="filterAll" class="tab active" type="button">全部</button>
        <button id="filterImp" class="tab" type="button">改进</button>
        <button id="filterFix" class="tab" type="button">修复</button>
      </div>
      <input id="searchInput" class="search-input" type="search" placeholder="搜索更新内容关键词(中/英)..." />
    </div>
  </div>

  <div class="layout">
    <aside id="sidebar" class="sidebar"></aside>
    <main id="mainCard" class="main-card"></main>
  </div>

  <div id="toastMsg" class="toast-msg"></div>

<script>
const PAYLOAD = __PAYLOAD_JSON__;
const TRANSLATIONS = Object.assign({}, PAYLOAD.translations || {});

const preferredDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
document.documentElement.setAttribute('data-theme', preferredDark ? 'dark' : 'light');

function readInitialLang() {
  const m = (window.location.hash || '').match(/lang=(en|zh|bilingual)/);
  if (m) return m[1];
  const def = PAYLOAD.default_lang || 'en';
  return (def === 'zh' || def === 'bilingual' || def === 'en') ? def : 'en';
}

const state = {
  product: PAYLOAD.active_product || 'Antigravity App',
  version: PAYLOAD.focus_version || '',
  filter: 'all',
  query: '',
  lang: readInitialLang(),
  translating: false,
};

const productKeys = Object.keys(PAYLOAD.products || {});
if (!productKeys.includes(state.product) && productKeys.length > 0) {
  state.product = productKeys[0];
}

function getCacheKey(prod, ver) {
  return `${prod}@${String(ver || '').replace(/^v/i, '')}`;
}

function getReleases(prod) {
  return (PAYLOAD.products && PAYLOAD.products[prod]) || [];
}

function ensureVersionSelected() {
  const list = getReleases(state.product);
  if (!list.length) { state.version = ''; return; }
  if (!list.some(r => r.version === state.version)) {
    state.version = list[0].version;
  }
}

function escapeHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function showToast(msg) {
  const el = document.getElementById('toastMsg');
  el.textContent = msg;
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 2400);
}

function postProcessZh(text) {
  return String(text || '')
    .replace(/反重力/g, 'Antigravity')
    .replace(/MCP\s*应用/g, 'MCP App')
    .replace(/蜂群/g, 'Swarm')
    .replace(/视图使用|查看用法/g, 'View Usage')
    .trim();
}

async function translateSingle(text) {
  const clean = String(text || '').replace(/\r?\n/g, ' ').trim();
  if (!clean) return '';
  const body = new URLSearchParams({ q: clean });
  const resp = await fetch('https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
    body: body.toString(),
  });
  if (!resp.ok) throw new Error('HTTP ' + resp.status);
  const data = await resp.json();
  const segs = Array.isArray(data && data[0]) ? data[0] : [];
  return postProcessZh(segs.map(s => (s && s[0]) || '').join(''));
}

async function translateBatch(items) {
  if (!items.length) return [];
  if (items.length === 1) return [await translateSingle(items[0])];
  const cleanList = items.map(t => String(t || '').replace(/\r?\n/g, ' ').trim());
  const body = new URLSearchParams({ q: cleanList.join('\n') });
  const resp = await fetch('https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
    body: body.toString(),
  });
  if (!resp.ok) throw new Error('HTTP ' + resp.status);
  const data = await resp.json();
  const segs = Array.isArray(data && data[0]) ? data[0] : [];
  const combined = segs.map(s => (s && s[0]) || '').join('');
  const lines = combined.split(/\r?\n/).map(x => x.trim());
  if (lines.length === cleanList.length) {
    return lines.map(postProcessZh);
  }
  const out = [];
  for (const item of cleanList) {
    out.push(await translateSingle(item));
  }
  return out;
}

async function translateStrings(texts) {
  const results = new Array(texts.length).fill('');
  const pendingIdx = [];
  for (let i = 0; i < texts.length; i++) {
    const t = String(texts[i] || '').trim();
    if (!t) results[i] = '';
    else pendingIdx.push(i);
  }
  let bIdx = [];
  let bTxt = [];
  let bChars = 0;
  const flush = async () => {
    if (!bTxt.length) return;
    const translated = await translateBatch(bTxt);
    for (let k = 0; k < bIdx.length; k++) {
      results[bIdx[k]] = translated[k] || '';
    }
    bIdx = []; bTxt = []; bChars = 0;
  };
  for (const idx of pendingIdx) {
    const t = String(texts[idx] || '').replace(/\r?\n/g, ' ').trim();
    if (bTxt.length && (bTxt.length >= 8 || (bChars + t.length + 1) > 1800)) {
      await flush();
    }
    bIdx.push(idx);
    bTxt.push(t);
    bChars += t.length + 1;
  }
  await flush();
  return results;
}

async function ensureReleaseTranslated(prod, rel) {
  if (!rel) return null;
  const key = getCacheKey(prod, rel.version);
  const cached = TRANSLATIONS[key];
  if (
    cached &&
    Array.isArray(cached.improvements) && cached.improvements.length === (rel.improvements || []).length &&
    Array.isArray(cached.fixes) && cached.fixes.length === (rel.fixes || []).length
  ) {
    return cached;
  }
  state.translating = true;
  renderTopButtons();
  try {
    const imps = rel.improvements || [];
    const fixes = rel.fixes || [];
    const allInputs = [rel.headline || '', rel.summary || '', ...imps, ...fixes];
    const translated = await translateStrings(allInputs);
    const impEnd = 2 + imps.length;
    const entry = {
      product: prod,
      version: rel.version,
      headline: translated[0] || '',
      summary: translated[1] || '',
      improvements: translated.slice(2, impEnd),
      fixes: translated.slice(impEnd),
    };
    TRANSLATIONS[key] = entry;
    return entry;
  } finally {
    state.translating = false;
    renderTopButtons();
  }
}

function renderTopButtons() {
  const trBtn = document.getElementById('translateBtn');
  const biBtn = document.getElementById('bilingualBtn');
  trBtn.disabled = state.translating;
  biBtn.disabled = state.translating;

  if (state.translating) {
    trBtn.textContent = '翻译中…';
    trBtn.className = '';
    biBtn.className = '';
    return;
  }
  if (state.lang === 'zh') {
    trBtn.textContent = '切回英文 EN';
    trBtn.className = 'active-toggle';
    biBtn.className = '';
  } else if (state.lang === 'bilingual') {
    trBtn.textContent = '仅看中文';
    trBtn.className = '';
    biBtn.className = 'active-toggle';
  } else {
    trBtn.textContent = '译为中文';
    trBtn.className = '';
    biBtn.className = '';
  }
}

function renderTopBadges() {
  const inst = PAYLOAD.current_version ? ('本机当前: v' + PAYLOAD.current_version) : '未检测到本地客户端';
  document.getElementById('installedBadge').textContent = inst;
  const upEl = document.getElementById('upgradeBadge');
  if (PAYLOAD.from_version && PAYLOAD.current_version && PAYLOAD.from_version !== PAYLOAD.current_version) {
    upEl.textContent = '本次升级: v' + PAYLOAD.from_version + ' → v' + PAYLOAD.current_version;
    upEl.style.display = 'inline-flex';
  } else {
    upEl.style.display = 'none';
  }
}

function renderProductTabs() {
  const wrap = document.getElementById('productTabs');
  wrap.innerHTML = '';
  productKeys.forEach(prod => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'tab' + (prod === state.product ? ' active' : '');
    btn.textContent = prod.replace('Antigravity ', '');
    btn.title = prod;
    btn.onclick = async () => {
      state.product = prod;
      state.version = '';
      ensureVersionSelected();
      await maybeAutoTranslateCurrent();
      renderAll();
    };
    wrap.appendChild(btn);
  });
}

function renderSidebar() {
  const sb = document.getElementById('sidebar');
  const list = getReleases(state.product);
  if (!list.length) {
    sb.innerHTML = '<div class="empty-state">暂无该产品日志数据</div>';
    return;
  }
  sb.innerHTML = list.map(r => {
    const active = r.version === state.version ? ' active' : '';
    const isInstalled = state.product === 'Antigravity App' && r.version === PAYLOAD.current_version;
    const isHighlighted = (PAYLOAD.highlighted_versions || []).includes(r.version) && state.product === 'Antigravity App';
    const badge = isInstalled
      ? '<span class="pill green">当前</span>'
      : (isHighlighted ? '<span class="pill accent">新增</span>' : (r.is_latest ? '<span class="pill">最新</span>' : ''));
    const tr = TRANSLATIONS[getCacheKey(state.product, r.version)];
    const hlText = (state.lang !== 'en' && tr && tr.headline) ? tr.headline : (r.headline || r.summary || '');
    return `
      <button type="button" class="ver-item${active}" data-ver="${escapeHtml(r.version)}">
        <div class="ver-row">
          <span class="ver-num">v${escapeHtml(r.version)}</span>
          ${badge}
        </div>
        <div class="ver-date">${escapeHtml(r.date || '')} · ${r.improvement_count} 改进 / ${r.fix_count} 修复</div>
        <div class="ver-hl">${escapeHtml(hlText)}</div>
      </button>
    `;
  }).join('');
  sb.querySelectorAll('.ver-item').forEach(btn => {
    btn.onclick = async () => {
      state.version = btn.getAttribute('data-ver') || '';
      await maybeAutoTranslateCurrent();
      renderAll();
    };
  });
}

function buildPairedItems(enItems, zhItems) {
  const q = state.query.trim().toLowerCase();
  const pairs = [];
  for (let i = 0; i < enItems.length; i++) {
    const en = enItems[i] || '';
    const zh = (zhItems && zhItems[i]) || '';
    if (!q || en.toLowerCase().includes(q) || zh.toLowerCase().includes(q)) {
      pairs.push({ en, zh });
    }
  }
  return pairs;
}

function renderListItems(pairs) {
  return pairs.map(({ en, zh }) => {
    if (state.lang === 'zh' && zh) {
      return `<li>${escapeHtml(zh)}</li>`;
    }
    if (state.lang === 'bilingual' && zh) {
      return `<li><div>${escapeHtml(zh)}</div><div class="item-en-sub">${escapeHtml(en)}</div></li>`;
    }
    return `<li>${escapeHtml(en)}</li>`;
  }).join('');
}

function renderMain() {
  const card = document.getElementById('mainCard');
  const list = getReleases(state.product);
  const rel = list.find(r => r.version === state.version) || list[0];
  if (!rel) {
    card.innerHTML = '<div class="empty-state">未获取到官方更新日志，请检查网络后重试。</div>';
    return;
  }

  document.getElementById('officialLink').href = rel.url || 'https://antigravity.google/docs/changelog';

  const tr = TRANSLATIONS[getCacheKey(state.product, rel.version)];
  const showZh = state.lang !== 'en' && Boolean(tr);

  let pendingBanner = '';
  if (PAYLOAD.pending_sync && state.product === 'Antigravity App') {
    pendingBanner = `<div class="notice-banner">本机已更新到 v${escapeHtml(PAYLOAD.current_version)}，官方网页版更新日志可能正在同步中，以下暂展示官网最新可用条目（v${escapeHtml(rel.version)}）。</div>`;
  }

  const impPairs = state.filter === 'fix' ? [] : buildPairedItems(rel.improvements || [], tr ? tr.improvements : []);
  const fixPairs = state.filter === 'imp' ? [] : buildPairedItems(rel.fixes || [], tr ? tr.fixes : []);

  let sectionsHtml = '';
  const sparkIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1"/></svg>';
  const wrenchIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>';
  if (impPairs.length) {
    sectionsHtml += `
      <section class="section-block">
        <h3 class="section-title">${sparkIcon}<span>新功能与改进 (${impPairs.length})</span></h3>
        <ul class="items">${renderListItems(impPairs)}</ul>
      </section>
    `;
  }
  if (fixPairs.length) {
    sectionsHtml += `
      <section class="section-block">
        <h3 class="section-title">${wrenchIcon}<span>问题修复 (${fixPairs.length})</span></h3>
        <ul class="items">${renderListItems(fixPairs)}</ul>
      </section>
    `;
  }
  if (!impPairs.length && !fixPairs.length) {
    sectionsHtml = '<div class="empty-state">当前筛选/搜索条件下无匹配条目。</div>';
  }

  const enHl = rel.headline || ('Version ' + rel.version);
  const displayHl = (showZh && tr.headline) ? tr.headline : enHl;
  const subHlHtml = (state.lang === 'bilingual' && tr && tr.headline)
    ? `<div class="release-title-sub">${escapeHtml(enHl)}</div>`
    : '';

  const enSum = rel.summary || '';
  const displaySum = (showZh && tr.summary) ? tr.summary : enSum;
  const subSumHtml = (state.lang === 'bilingual' && tr && tr.summary && enSum)
    ? `<p class="release-summary-sub">${escapeHtml(enSum)}</p>`
    : '';

  const langBadge = showZh
    ? `<span class="pill green">${state.lang === 'bilingual' ? '中英对照' : '中文翻译'}</span>`
    : `<span class="pill">EN 原文</span>`;

  card.innerHTML = `
    ${pendingBanner}
    <div class="release-head">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="pill accent">${escapeHtml(state.product)}</span>
          <span class="pill">v${escapeHtml(rel.version)}</span>
          ${rel.date ? `<span class="pill">${escapeHtml(rel.date)}</span>` : ''}
          <span class="pill green">${rel.improvement_count} 项改进 · ${rel.fix_count} 项修复</span>
          ${langBadge}
        </div>
        <h1 class="release-title">${escapeHtml(displayHl)}</h1>
        ${subHlHtml}
        ${displaySum ? `<p class="release-summary">${escapeHtml(displaySum)}</p>` : ''}
        ${subSumHtml}
      </div>
    </div>
    ${sectionsHtml}
  `;
}

async function maybeAutoTranslateCurrent() {
  if (state.lang === 'en') return;
  const list = getReleases(state.product);
  const rel = list.find(r => r.version === state.version) || list[0];
  if (!rel) return;
  try {
    await ensureReleaseTranslated(state.product, rel);
  } catch (err) {
    showToast('实时翻译失败，暂显示英文原文');
  }
}

function renderAll() {
  ensureVersionSelected();
  renderTopButtons();
  renderTopBadges();
  renderProductTabs();
  renderSidebar();
  renderMain();
}

document.getElementById('translateBtn').onclick = async () => {
  const list = getReleases(state.product);
  const rel = list.find(r => r.version === state.version) || list[0];
  if (state.lang === 'zh') {
    state.lang = 'en';
    renderAll();
    return;
  }
  state.lang = 'zh';
  if (rel) {
    try {
      await ensureReleaseTranslated(state.product, rel);
    } catch {
      state.lang = 'en';
      showToast('翻译请求失败，请检查网络连接');
    }
  }
  renderAll();
};

document.getElementById('bilingualBtn').onclick = async () => {
  const list = getReleases(state.product);
  const rel = list.find(r => r.version === state.version) || list[0];
  if (state.lang === 'bilingual') {
    state.lang = 'en';
    renderAll();
    return;
  }
  state.lang = 'bilingual';
  if (rel) {
    try {
      await ensureReleaseTranslated(state.product, rel);
    } catch {
      state.lang = 'en';
      showToast('翻译请求失败，请检查网络连接');
    }
  }
  renderAll();
};

document.getElementById('themeBtn').onclick = () => {
  const cur = document.documentElement.getAttribute('data-theme');
  document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
};

document.getElementById('copyBtn').onclick = async () => {
  const list = getReleases(state.product);
  const rel = list.find(r => r.version === state.version) || list[0];
  if (!rel) return;
  const tr = TRANSLATIONS[getCacheKey(state.product, rel.version)];
  let text = rel.raw_markdown || '';
  if (state.lang !== 'en' && tr) {
    const lines = [`### ${state.product} v${rel.version} (${rel.date || ''})`, `**${tr.headline || rel.headline}**`];
    if (tr.summary || rel.summary) lines.push(tr.summary || rel.summary);
    if ((rel.improvements || []).length) {
      lines.push('', '**新功能与改进：**');
      (rel.improvements || []).forEach((en, idx) => {
        const zh = (tr.improvements || [])[idx] || en;
        lines.push(state.lang === 'bilingual' ? `- ${zh}\n  (${en})` : `- ${zh}`);
      });
    }
    if ((rel.fixes || []).length) {
      lines.push('', '**问题修复：**');
      (rel.fixes || []).forEach((en, idx) => {
        const zh = (tr.fixes || [])[idx] || en;
        lines.push(state.lang === 'bilingual' ? `- ${zh}\n  (${en})` : `- ${zh}`);
      });
    }
    text = lines.join('\n');
  }

  try {
    await navigator.clipboard.writeText(text);
    showToast('已复制 v' + rel.version + ' 更新日志 Markdown');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
    showToast('已复制 v' + rel.version + ' 更新日志 Markdown');
  }
};

function bindFilter(id, mode) {
  document.getElementById(id).onclick = () => {
    state.filter = mode;
    ['filterAll', 'filterImp', 'filterFix'].forEach(k => {
      document.getElementById(k).classList.toggle('active', k === id);
    });
    renderMain();
  };
}
bindFilter('filterAll', 'all');
bindFilter('filterImp', 'imp');
bindFilter('filterFix', 'fix');

document.getElementById('searchInput').addEventListener('input', (e) => {
  state.query = e.target.value || '';
  renderMain();
});

renderAll();
if (state.lang !== 'en') {
  void maybeAutoTranslateCurrent().then(() => renderAll());
}
</script>
</body>
</html>
"""


def generate_viewer_html(
    store: StateStore,
    changelog_data: dict[str, Any],
    current_version: str = "",
    focus_version: str | None = None,
    from_version: str | None = None,
    product: str = "Antigravity App",
    translations: dict[str, Any] | None = None,
    default_lang: str | None = None,
) -> Path:
    products = changelog_data.get("products") or {}
    app_releases = products.get("Antigravity App") or []

    norm_cur = normalize_version(current_version)
    norm_focus = normalize_version(focus_version or "") or norm_cur
    norm_from = normalize_version(from_version or "")

    exact_found = any(normalize_version(r.get("version", "")) == norm_cur for r in app_releases) if norm_cur else True
    highlighted: list[str] = []
    if norm_cur and norm_from and compare_versions(norm_cur, norm_from) > 0:
        for r in app_releases:
            rv = normalize_version(r.get("version", ""))
            if rv and compare_versions(rv, norm_from) > 0 and compare_versions(rv, norm_cur) <= 0:
                highlighted.append(rv)

    if translations is None:
        translations = store.load_translations_cache()
    if default_lang is None:
        default_lang = str((store.load_state().get("settings") or {}).get("default_lang") or "en")

    payload = {
        "generated_at": now_iso(),
        "current_version": norm_cur,
        "focus_version": norm_focus,
        "from_version": norm_from,
        "active_product": product if product in products else ("Antigravity App" if "Antigravity App" in products else (next(iter(products), "Antigravity App"))),
        "pending_sync": bool(norm_cur and not exact_found),
        "highlighted_versions": highlighted,
        "default_lang": default_lang,
        "translations": translations,
        "products": products,
    }

    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__PAYLOAD_JSON__", safe_json)

    out_path = store.viewer_dir / "release-notes.html"
    atomic_write_text(out_path, html)
    return out_path


def find_app_browser() -> str | None:
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def open_viewer_window(html_path: Path, mode: str = "app_window", url_hash: str = "") -> dict[str, Any]:
    hash_suffix = f"#{url_hash.lstrip('#')}" if url_hash else ""
    uri = html_path.resolve().as_uri() + hash_suffix
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)

    if mode == "app_window":
        browser = find_app_browser()
        if browser:
            subprocess.Popen(
                [
                    browser,
                    f"--app={uri}",
                    "--window-size=1060,760",
                    "--new-window",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            return {"opened": True, "mode": "app_window", "browser": browser, "path": str(html_path), "uri": uri}

    os.startfile(str(html_path))  # type: ignore[attr-defined]
    return {"opened": True, "mode": "default_browser", "path": str(html_path)}
