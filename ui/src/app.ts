import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from '@modelcontextprotocol/ext-apps';

interface ReleaseItem {
  product: string;
  version: string;
  tag: string;
  url: string;
  is_latest: boolean;
  date: string;
  headline: string;
  summary: string;
  improvements: string[];
  fixes: string[];
  improvement_count: number;
  fix_count: number;
}

interface TranslationItem {
  headline: string;
  summary: string;
  improvements: string[];
  fixes: string[];
  translated_at?: string;
}

interface HistoryItem {
  version: string;
  from_version?: string;
  headline?: string;
  detected_at?: string;
  trigger?: string;
}

type LangMode = 'en' | 'zh' | 'bilingual';

interface UiSettings {
  auto_popup: boolean;
  popup_duration_sec: number;
  viewer_mode: 'app_window' | 'default_browser';
  default_product: string;
  chat_banner: boolean;
  default_lang?: LangMode;
}

interface UiState {
  local: {
    installed: boolean;
    version: string;
    raw_version: string;
    exe_path: string;
  };
  state: {
    last_seen_version: string;
    last_notified_version: string;
    last_check_at: string;
    last_popup_at: string;
    pending_changelog_version: string;
    update_history: HistoryItem[];
  };
  settings: UiSettings;
  changelog_meta: {
    source_url: string;
    fetched_at: string;
    stale: boolean;
    fetch_error?: string;
  };
  active_product: string;
  focus_version: string;
  products: Record<string, ReleaseItem[]>;
  translations?: Record<string, TranslationItem>;
  action_notice?: string;
}

const app = new App({ name: 'Antigravity Update Notifier', version: '1.1.0' }, {});

const ICON_SPARK = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1m-8.6 8.6-2.1 2.1"/></svg>`;
const ICON_WRENCH = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>`;

let uiState: UiState | null = null;
let selectedProduct = 'Antigravity App';
let selectedVersion = '';
let kindFilter: 'all' | 'imp' | 'fix' = 'all';
let displayLang: LangMode = 'en';
let langInitialized = false;
let searchQuery = '';
let busy = false;
let noticeText = '';

function esc(s: unknown): string {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function getCacheKey(product: string, version: string): string {
  return `${product}@${String(version || '').replace(/^v/i, '')}`;
}

function getTranslation(product: string, version: string): TranslationItem | undefined {
  return uiState?.translations?.[getCacheKey(product, version)];
}

function hasValidTranslation(rel: ReleaseItem | undefined): boolean {
  if (!rel) return false;
  const tr = getTranslation(selectedProduct, rel.version);
  if (!tr) return false;
  return (
    (tr.improvements?.length || 0) === (rel.improvements?.length || 0) &&
    (tr.fixes?.length || 0) === (rel.fixes?.length || 0)
  );
}

function applyIncomingState(next: UiState | undefined | null): void {
  if (!next || typeof next !== 'object' || !next.products) return;
  uiState = next;
  if (!langInitialized) {
    const defLang = next.settings?.default_lang;
    if (defLang === 'en' || defLang === 'zh' || defLang === 'bilingual') {
      displayLang = defLang;
    }
    langInitialized = true;
  }
  const prodKeys = Object.keys(next.products);
  if (!prodKeys.includes(selectedProduct)) {
    selectedProduct = next.active_product && prodKeys.includes(next.active_product)
      ? next.active_product
      : (prodKeys[0] || 'Antigravity App');
  }
  const list = next.products[selectedProduct] || [];
  if (!list.some((r) => r.version === selectedVersion)) {
    selectedVersion = next.focus_version && list.some((r) => r.version === next.focus_version)
      ? next.focus_version
      : (list[0]?.version || '');
  }
  if (next.action_notice) {
    noticeText = next.action_notice;
  }
  render();
}

async function runAppTool(name: string, args: Record<string, unknown> = {}): Promise<void> {
  busy = true;
  render();
  try {
    const res = await app.callServerTool({ name, arguments: args });
    const sc = (res as { structuredContent?: UiState })?.structuredContent;
    if (sc) {
      applyIncomingState(sc);
    }
  } catch (err) {
    noticeText = `操作失败: ${err instanceof Error ? err.message : String(err)}`;
  } finally {
    busy = false;
    render();
  }
}

async function switchLanguage(targetLang: LangMode, rel: ReleaseItem | undefined): Promise<void> {
  displayLang = targetLang;
  if (targetLang !== 'en' && rel && !hasValidTranslation(rel)) {
    await runAppTool('app_translate_release', {
      product: selectedProduct,
      version: rel.version,
    });
    return;
  }
  render();
}

function buildPairedItems(enItems: string[], zhItems: string[] | undefined): Array<{ en: string; zh: string }> {
  const q = searchQuery.trim().toLowerCase();
  const out: Array<{ en: string; zh: string }> = [];
  for (let i = 0; i < enItems.length; i++) {
    const en = enItems[i] || '';
    const zh = (zhItems && zhItems[i]) || '';
    if (!q || en.toLowerCase().includes(q) || zh.toLowerCase().includes(q)) {
      out.push({ en, zh });
    }
  }
  return out;
}

function renderListItems(pairs: Array<{ en: string; zh: string }>): string {
  return pairs
    .map(({ en, zh }) => {
      if (displayLang === 'zh' && zh) {
        return `<li>${esc(zh)}</li>`;
      }
      if (displayLang === 'bilingual' && zh) {
        return `<li><div>${esc(zh)}</div><div class="release-sub">${esc(en)}</div></li>`;
      }
      return `<li>${esc(en)}</li>`;
    })
    .join('');
}

function render(): void {
  const root = document.getElementById('app');
  if (!root) return;

  if (!uiState) {
    root.innerHTML = `<div class="shell"><div class="card empty">正在加载 Antigravity 版本与更新日志…</div></div>`;
    return;
  }

  const localVer = uiState.local?.version || '未检测到';
  const products = uiState.products || {};
  const prodKeys = Object.keys(products);
  const releases = products[selectedProduct] || [];
  const currentRel = releases.find((r) => r.version === selectedVersion) || releases[0];
  const tr = currentRel ? getTranslation(selectedProduct, currentRel.version) : undefined;
  const showZh = displayLang !== 'en' && Boolean(tr);

  const caps = app.getHostCapabilities();
  const canMessage = Boolean((caps as Record<string, unknown> | undefined)?.message);

  const impPairs = currentRel && kindFilter !== 'fix'
    ? buildPairedItems(currentRel.improvements || [], tr?.improvements)
    : [];
  const fixPairs = currentRel && kindFilter !== 'imp'
    ? buildPairedItems(currentRel.fixes || [], tr?.fixes)
    : [];

  const settings = uiState.settings;
  const history = uiState.state?.update_history || [];
  const defLang = settings.default_lang || 'en';

  const displayHl = currentRel
    ? ((showZh && tr?.headline) ? tr.headline : (currentRel.headline || 'Version ' + currentRel.version))
    : '';
  const displaySum = currentRel
    ? ((showZh && tr?.summary) ? tr.summary : (currentRel.summary || ''))
    : '';

  root.innerHTML = `
    <div class="shell">
      ${noticeText ? `<div class="notice">${esc(noticeText)}</div>` : ''}

      <section class="card hero-card">
        <div class="header-row">
          <div class="title-group">
            <h1 class="app-title">Antigravity Update Notifier</h1>
            <span class="badge success tabular-nums">本机: v${esc(localVer)}</span>
            ${uiState.state?.last_notified_version ? `<span class="badge info tabular-nums">已提醒: v${esc(uiState.state.last_notified_version)}</span>` : ''}
          </div>
          <span class="badge">${uiState.changelog_meta?.stale ? '缓存 (离线)' : '官方日志已同步'}</span>
        </div>
        <div class="sub-meta tabular-nums">
          检测路径: ${esc(uiState.local?.exe_path || '')} · 最近检查: ${esc(uiState.state?.last_check_at || '刚刚')}
        </div>
        <div class="btn-row">
          <button id="btnPopup" class="primary" ${busy ? 'disabled' : ''}>弹出右下角提示框</button>
          <button id="btnViewer" ${busy ? 'disabled' : ''}>打开独立详情窗</button>
          <button id="btnRefresh" ${busy ? 'disabled' : ''}>刷新官网日志</button>
          ${canMessage && currentRel ? `<button id="btnAskAi" class="accent-soft" ${busy ? 'disabled' : ''}>让 AI 中文总结此版</button>` : ''}
        </div>
      </section>

      <section class="card">
        <div class="tabs" id="prodTabs">
          ${prodKeys.map((p) => `<button type="button" class="tab-btn ${p === selectedProduct ? 'active' : ''}" data-prod="${esc(p)}">${esc(p.replace('Antigravity ', ''))}</button>`).join('')}
        </div>

        <div class="filter-row">
          <select id="verSelect">
            ${releases.map((r) => `<option value="${esc(r.version)}" ${r.version === currentRel?.version ? 'selected' : ''}>v${esc(r.version)}${r.date ? ' (' + esc(r.date) + ')' : ''}</option>`).join('')}
          </select>
          <select id="kindSelect">
            <option value="all" ${kindFilter === 'all' ? 'selected' : ''}>全部改动</option>
            <option value="imp" ${kindFilter === 'imp' ? 'selected' : ''}>仅看改进</option>
            <option value="fix" ${kindFilter === 'fix' ? 'selected' : ''}>仅看修复</option>
          </select>
          <button id="btnToggleLang" class="${displayLang === 'zh' ? 'active-lang' : 'accent-soft'}" type="button" ${busy ? 'disabled' : ''}>
            ${busy ? '处理中…' : (displayLang === 'zh' ? '切回英文 EN' : '译 中文')}
          </button>
          <button id="btnBilingual" class="${displayLang === 'bilingual' ? 'active-lang' : ''}" type="button" ${busy ? 'disabled' : ''}>
            双语对照
          </button>
          <input id="searchBox" type="search" value="${esc(searchQuery)}" placeholder="筛选关键词(中/英)..." />
          ${currentRel?.url ? `<button id="btnOfficial" type="button">官网发布页 ↗</button>` : ''}
        </div>

        ${currentRel ? `
          <div>
            <div class="release-meta-row">
              <span class="badge info tabular-nums">${esc(selectedProduct)} v${esc(currentRel.version)}</span>
              ${currentRel.date ? `<span class="badge tabular-nums">${esc(currentRel.date)}</span>` : ''}
              <span class="badge success tabular-nums">${currentRel.improvement_count} 改进 · ${currentRel.fix_count} 修复</span>
              <span class="badge">${showZh ? (displayLang === 'bilingual' ? '中英对照' : '中文翻译') : 'EN 原文'}</span>
            </div>
            <h2 class="release-headline">${esc(displayHl)}</h2>
            ${(displayLang === 'bilingual' && tr?.headline) ? `<div class="release-sub" style="margin-bottom:6px;">${esc(currentRel.headline)}</div>` : ''}
            ${displaySum ? `<p class="release-summary">${esc(displaySum)}</p>` : ''}
            ${(displayLang === 'bilingual' && tr?.summary && currentRel.summary) ? `<div class="release-sub" style="margin-bottom:8px;">${esc(currentRel.summary)}</div>` : ''}

            ${impPairs.length ? `
              <div class="list-heading">${ICON_SPARK}<span>新功能与改进 (${impPairs.length})</span></div>
              <ul class="item-list">${renderListItems(impPairs)}</ul>
            ` : ''}

            ${fixPairs.length ? `
              <div class="list-heading">${ICON_WRENCH}<span>问题修复 (${fixPairs.length})</span></div>
              <ul class="item-list">${renderListItems(fixPairs)}</ul>
            ` : ''}

            ${(!impPairs.length && !fixPairs.length) ? `<div class="empty">当前筛选条件没有匹配的条目</div>` : ''}
          </div>
        ` : `<div class="empty">暂无日志数据，请点击「刷新官网日志」</div>`}
      </section>

      <section class="card">
        <div class="list-heading" style="margin-top:0;">通知与查看器设置</div>
        <div class="settings-grid">
          <label class="setting-row">
            <span>检测到新版本后自动在右下角弹出提示框</span>
            <input id="chkAutoPopup" type="checkbox" ${settings.auto_popup ? 'checked' : ''} />
          </label>
          <label class="setting-row">
            <span>新版本首次开聊时在顶部展示免 Token 更新横幅</span>
            <input id="chkChatBanner" type="checkbox" ${settings.chat_banner ? 'checked' : ''} />
          </label>
          <label class="setting-row">
            <span>默认显示语言</span>
            <select id="selDefaultLang">
              <option value="en" ${defLang === 'en' ? 'selected' : ''}>英文原文</option>
              <option value="zh" ${defLang === 'zh' ? 'selected' : ''}>简体中文翻译</option>
              <option value="bilingual" ${defLang === 'bilingual' ? 'selected' : ''}>中英双语对照</option>
            </select>
          </label>
          <label class="setting-row">
            <span>提示框自动关闭停留时长（秒，悬停时暂停）</span>
            <input id="numDuration" type="number" min="5" max="60" value="${esc(settings.popup_duration_sec)}" style="width:84px;" />
          </label>
          <label class="setting-row">
            <span>详情查看器打开方式</span>
            <select id="selViewerMode">
              <option value="app_window" ${settings.viewer_mode === 'app_window' ? 'selected' : ''}>独立桌面应用窗（Edge/Chrome App）</option>
              <option value="default_browser" ${settings.viewer_mode === 'default_browser' ? 'selected' : ''}>系统默认浏览器标签页</option>
            </select>
          </label>
        </div>
      </section>

      ${history.length ? `
        <section class="card">
          <div class="list-heading" style="margin-top:0;">本机更新检测记录</div>
          <div class="history-list">
            ${history.slice(0, 8).map((h) => `
              <div class="history-item">
                <div>
                  <strong class="tabular-nums">${h.from_version ? `v${esc(h.from_version)} → ` : ''}v${esc(h.version)}</strong>
                  <span class="history-headline">${esc(h.headline || '')}</span>
                </div>
                <span class="badge tabular-nums">${esc((h.detected_at || '').slice(0, 16).replace('T', ' '))}</span>
              </div>
            `).join('')}
          </div>
        </section>
      ` : ''}
    </div>
  `;

  document.getElementById('btnPopup')?.addEventListener('click', () => {
    void runAppTool('app_show_popup', { version: currentRel?.version || localVer });
  });
  document.getElementById('btnViewer')?.addEventListener('click', () => {
    void runAppTool('app_open_viewer', {
      version: currentRel?.version || localVer,
      product: selectedProduct,
      lang: displayLang,
    });
  });
  document.getElementById('btnRefresh')?.addEventListener('click', () => {
    void runAppTool('app_refresh_changelog', {});
  });
  document.getElementById('btnOfficial')?.addEventListener('click', () => {
    if (currentRel?.url) {
      void app.openLink({ url: currentRel.url });
    }
  });
  document.getElementById('btnAskAi')?.addEventListener('click', () => {
    if (!currentRel) return;
    void app.sendMessage({
      role: 'user',
      content: [{
        type: 'text',
        text: `请用简洁的简体中文帮我总结 ${selectedProduct} v${currentRel.version}（${currentRel.date}）的核心更新亮点与关键修复。`,
      }],
    });
  });

  document.getElementById('btnToggleLang')?.addEventListener('click', () => {
    const nextLang: LangMode = displayLang === 'zh' ? 'en' : 'zh';
    void switchLanguage(nextLang, currentRel);
  });

  document.getElementById('btnBilingual')?.addEventListener('click', () => {
    const nextLang: LangMode = displayLang === 'bilingual' ? 'en' : 'bilingual';
    void switchLanguage(nextLang, currentRel);
  });

  document.querySelectorAll<HTMLButtonElement>('#prodTabs .tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = btn.getAttribute('data-prod') || 'Antigravity App';
      selectedProduct = p;
      const list = uiState?.products[p] || [];
      selectedVersion = list[0]?.version || '';
      const nextRel = list[0];
      if (displayLang !== 'en' && nextRel && !hasValidTranslation(nextRel)) {
        void switchLanguage(displayLang, nextRel);
      } else {
        render();
      }
    });
  });

  document.getElementById('verSelect')?.addEventListener('change', (e) => {
    selectedVersion = (e.target as HTMLSelectElement).value;
    const nextRel = (uiState?.products[selectedProduct] || []).find((r) => r.version === selectedVersion);
    if (displayLang !== 'en' && nextRel && !hasValidTranslation(nextRel)) {
      void switchLanguage(displayLang, nextRel);
    } else {
      render();
    }
  });

  document.getElementById('kindSelect')?.addEventListener('change', (e) => {
    kindFilter = (e.target as HTMLSelectElement).value as 'all' | 'imp' | 'fix';
    render();
  });

  const searchBox = document.getElementById('searchBox') as HTMLInputElement | null;
  searchBox?.addEventListener('input', (e) => {
    const val = (e.target as HTMLInputElement).value;
    searchQuery = val;
    render();
    const restored = document.getElementById('searchBox') as HTMLInputElement | null;
    if (restored) {
      restored.focus();
      restored.setSelectionRange(val.length, val.length);
    }
  });

  const saveSettings = () => {
    const autoPopup = (document.getElementById('chkAutoPopup') as HTMLInputElement | null)?.checked ?? true;
    const chatBanner = (document.getElementById('chkChatBanner') as HTMLInputElement | null)?.checked ?? true;
    const durVal = Number((document.getElementById('numDuration') as HTMLInputElement | null)?.value || 18);
    const viewerMode = (document.getElementById('selViewerMode') as HTMLSelectElement | null)?.value || 'app_window';
    const nextDefaultLang = ((document.getElementById('selDefaultLang') as HTMLSelectElement | null)?.value || 'en') as LangMode;
    void runAppTool('app_save_settings', {
      auto_popup: autoPopup,
      chat_banner: chatBanner,
      popup_duration_sec: Math.max(5, Math.min(60, Math.round(durVal))),
      viewer_mode: viewerMode,
      default_product: selectedProduct,
      default_lang: nextDefaultLang,
    });
  };

  document.getElementById('chkAutoPopup')?.addEventListener('change', saveSettings);
  document.getElementById('chkChatBanner')?.addEventListener('change', saveSettings);
  document.getElementById('numDuration')?.addEventListener('change', saveSettings);
  document.getElementById('selViewerMode')?.addEventListener('change', saveSettings);
  document.getElementById('selDefaultLang')?.addEventListener('change', saveSettings);
}

app.ontoolinput = () => {
  render();
};

app.ontoolresult = (result) => {
  const sc = (result as { structuredContent?: UiState } | undefined)?.structuredContent;
  if (sc) {
    applyIncomingState(sc);
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function boot(): Promise<void> {
  render();
  await app.connect();
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (!uiState) {
    await runAppTool('app_get_state', {});
  }
}

void boot();
