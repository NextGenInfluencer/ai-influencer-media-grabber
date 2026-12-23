/* Shared app shell: #tab links, header popover menus, and telling the app which windows are open. */
(() => {
  'use strict';

  const VALID_TABS = new Set(['downloader', 'converter', 'cleaner', 'gallery', 'history', 'settings']);

  function handleHashNavigation() {
    if (window.location.pathname !== '/') return;
    const hash = window.location.hash.replace(/^#/, '');
    if (VALID_TABS.has(hash) && typeof window.switchTab === 'function') {
      window.switchTab(hash);
    }
  }

  function initShell() {
    handleHashNavigation();
    window.addEventListener('hashchange', handleHashNavigation);

    // Header popover menus: only one open at a time, close on outside click / Esc / item action.
    document.addEventListener('click', (event) => {
      const clickedMenu = event.target.closest('details.header-menu');
      document.querySelectorAll('details.header-menu[open]').forEach((menu) => {
        if (menu !== clickedMenu) menu.open = false;
      });
      if (clickedMenu) {
        const panelAction = event.target.closest('.header-menu-panel button, .header-menu-panel a');
        if (panelAction) {
          setTimeout(() => {
            clickedMenu.open = false;
          }, 0);
        }
      }
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        document.querySelectorAll('details.header-menu[open]').forEach((menu) => {
          menu.open = false;
        });
      }
    });
  }

  // --- Tell the app this window is open, and when it closes ---
  // The app asks "exit or keep running?" once the last window is gone.
  const pageId = (crypto.randomUUID?.() || String(Math.random()).slice(2));
  const page = window.location.pathname === '/' ? 'home' : 'other';
  const nativeFetch = window.__nativeFetch || window.fetch.bind(window);
  let messageNumber = 0, refreshing = false;

  const tokenTag = () => document.querySelector('meta[name="media-token"]');

  function tellApp(leaving) {
    messageNumber += 1;
    return nativeFetch('/api/heartbeat', {
      method: 'POST',
      keepalive: true,
      headers: { 'Content-Type': 'application/json', 'X-Media-Token': tokenTag()?.content || '' },
      body: JSON.stringify({ id: pageId, n: messageNumber, page, waiting: window.waitingDownloads?.() || 0, leaving }),
    });
  }

  /** After a restart the app no longer knows the old token. */
  async function refreshToken() {
    if (refreshing) return false;
    refreshing = true;
    try {
      const response = await nativeFetch('/', { cache: 'no-store' });
      const fresh = new DOMParser().parseFromString(await response.text(), 'text/html').querySelector('meta[name="media-token"]');
      if (!fresh || !tokenTag()) return false;
      tokenTag().content = fresh.content;
      return true;
    } finally {
      refreshing = false;
    }
  }

  async function heartbeat() {
    try {
      let response = await tellApp(false);
      if (response.status === 403 && await refreshToken()) response = await tellApp(false);
      if (!response.ok) return;
      const { link } = await response.json();
      if (link) window.showDownloadLink?.(link);
    } catch { /* the app is restarting or closed */ }
  }

  function initHeartbeat() {
    heartbeat();
    setInterval(heartbeat, 4000);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') heartbeat(); });
    window.addEventListener('focus', heartbeat);
    window.addEventListener('pagehide', () => { tellApp(true).catch(() => {}); });
    window.addEventListener('pageshow', (event) => { if (event.persisted) heartbeat(); });
  }

  initHeartbeat();
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initShell);
  } else {
    initShell();
  }
})();
