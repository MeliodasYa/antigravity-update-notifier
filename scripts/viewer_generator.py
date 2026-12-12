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
<title>Antigravity 更新详情查看器</title>
<style>
  :root {
    --bg: #f5f7fb;
    --surface: #ffffff;
    --surface-2: #eef2f8;
    --text: #111827;
    --text-2: #4b5563;
    --text-3: #6b7280;
    --border: #e5e7eb;
    --accent: #2563eb;
    --accent-soft: rgba(37, 99, 235, 0.12);
    --green: #059669;
    --green-soft: rgba(5, 150, 105, 0.12);
    --amber: #d97706;
    --amber-soft: rgba(217, 119, 6, 0.12);
    --shadow: 0 8px 28px rgba(15, 23, 42, 0.06);
  }
  [data-theme="dark"] {
    --bg: #0d1117;
    --surface: #151b26;
    --surface-2: #1c2433;
    --text: #f3f4f6;
    --text-2: #cbd5e1;
    --text-3: #94a3b8;
    --border: #263042;
    --accent: #60a5fa;
    --accent-soft: rgba(96, 165, 250, 0.15);
    --green: #34d399;
    --green-soft: rgba(52, 211, 153, 0.15);
    --amber: #fbbf24;
    --amber-soft: rgba(251, 191, 36, 0.15);
    --shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Microsoft YaHei UI", "Segoe UI", system-ui, -apple-system, sans-serif;
    line-height: 1.55;
  }
  .topbar {
    position: sticky; top: 0; z-index: 20;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    flex-wrap: wrap;
  }
  .brand {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  .logo-dot {
    width: 10px; height: 10px; border-radius: 50%;
    background: linear-gradient(135deg, #3b82f6, #10b981);
    box-shadow: 0 0 0 4px var(--accent-soft);
  }
  .brand-title { font-size: 16px; font-weight: 700; }
  .pill {
    display: inline-flex; align-items: center; gap: 5px;
    padding: 3px 10px; border-radius: 999px;
    font-size: 12px; font-weight: 600;
    background: var(--surface-2); color: var(--text-2);
    border: 1px solid var(--border);
  }
  .pill.green { background: var(--green-soft); color: var(--green); border-color: transparent; }
  .pill.accent { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
  .pill.amber { background: var(--amber-soft); color: var(--amber); border-color: transparent; }
  .actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  button, a.btn {
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px;
    transition: background .15s, border-color .15s, transform .08s;
  }
  button:hover:not(:disabled), a.btn:hover { border-color: var(--accent); }
  button:disabled { opacity: 0.6; cursor: default; }
  button.primary, a.btn.primary {
    background: var(--accent); color: #fff; border-color: transparent;
  }
  button.active-toggle {
    background: var(--green-soft); color: var(--green); border-color: var(--green);
  }
  .tabs-bar {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 8px 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; }
  .tab {
    padding: 6px 12px; border-radius: 8px; font-size: 13px; font-weight: 600;
    background: transparent; border: 1px solid transparent; color: var(--text-2);
  }
  .tab.active {
    background: var(--accent-soft); color: var(--accent); border-color: transparent;
  }
  .controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .search-input {
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 13px;
    width: 220px;
    outline: none;
  }
  .search-input:focus { border-color: var(--accent); }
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
    padding: 12px;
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
    margin-bottom: 6px;
    border-radius: 10px;
    background: transparent;
    border: 1px solid transparent;
  }
  .ver-item:hover { background: var(--surface-2); }
  .ver-item.active {
    background: var(--accent-soft);
    border-color: var(--accent);
  }
  .ver-row { display: flex; align-items: center; justify-content: space-between; width: 100%; gap: 6px; }
  .ver-num { font-size: 14px; font-weight: 700; color: var(--text); }
  .ver-date { font-size: 11.5px; color: var(--text-3); }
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
    font-weight: 600;
    margin-bottom: 16px;
  }
  .release-head {
    display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; flex-wrap: wrap;
    border-bottom: 1px solid var(--border);
    padding-bottom: 16px;
    margin-bottom: 18px;
  }
  .release-title { font-size: 22px; font-weight: 800; margin: 6px 0 6px; }
  .release-title-sub { font-size: 14px; font-weight: 500; color: var(--text-3); margin: 0 0 8px; }
  .release-summary { color: var(--text-2); margin: 0; font-size: 14.5px; }
  .release-summary-sub { color: var(--text-3); margin: 4px 0 0; font-size: 13px; }
  .section-block { margin-top: 20px; }
  .section-title {
    font-size: 15px; font-weight: 700; margin: 0 0 10px;
    display: flex; align-items: center; gap: 8px;
  }
  ul.items {
    margin: 0; padding-left: 0; list-style: none;
    display: grid; gap: 8px;
  }
  ul.items li {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 13.8px;
    color: var(--text);
  }
  .item-en-sub {
    margin-top: 5px;
    font-size: 12.4px;
    color: var(--text-3);
    border-top: 1px dashed var(--border);
    padding-top: 5px;
  }
  .empty-state {
    text-align: center; color: var(--text-3); padding: 36px 16px; font-size: 14px;
  }
  .toast-msg {
    position: fixed; right: 20px; bottom: 20px; z-index: 50;
    background: #111827; color: #fff; padding: 9px 14px; border-radius: 10px;
    font-size: 13px; font-weight: 600; opacity: 0; pointer-events: none; transition: opacity .2s;
  }
  .toast-msg.show { opacity: 1; }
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
      <button id="filterAll" class="tab active" type="button">全部</button>
      <button id="filterImp" class="tab" type="button">改进</button>
      <button id="filterFix" class="tab" type="button">修复</button>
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
  if (impPairs.length) {
    sectionsHtml += `
      <section class="section-block">
        <h3 class="section-title">✨ 新功能与改进 (${impPairs.length})</h3>
        <ul class="items">${renderListItems(impPairs)}</ul>
      </section>
    `;
  }
  if (fixPairs.length) {
    sectionsHtml += `
      <section class="section-block">
        <h3 class="section-title">🛠 问题修复 (${fixPairs.length})</h3>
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
