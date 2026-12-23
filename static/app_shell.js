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
  const tab = window.matchMedia('(display-mode: browser)').matches; // a normal browser tab, not the app's own window
  // Where "Cancel" in the exit question opens the window again
  const place = () => window.currentPlace?.() || window.location.pathname + window.location.hash;
  const nativeFetch = window.__nativeFetch || window.fetch.bind(window);
  let messageNumber = 0, refreshing = false;

  const tokenTag = () => document.querySelector('meta[name="media-token"]');

  function tellApp(leaving) {
    messageNumber += 1;
    return nativeFetch('/api/heartbeat', {
      method: 'POST',
      keepalive: true,
      headers: { 'Content-Type': 'application/json', 'X-Media-Token': tokenTag()?.content || '' },
      body: JSON.stringify({ id: pageId, n: messageNumber, page, tab, place: place(), waiting: window.waitingDownloads?.() || 0, leaving }),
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

  // Copy of the choices kept in this browser, so the app can hand them to another window later. The app
  // accepts only the same known names; drafts and anything else stay here.
  const PREFERENCE = /^(setting_|preferred_|captionStyle$|agy\.pipelineDefaults\.v1$|mg\.notice\.)/;
  let savedPreferences = '{}';

  async function copyPreferences() {
    const found = Object.keys(localStorage).filter(key => PREFERENCE.test(key)).sort();
    const body = JSON.stringify(Object.fromEntries(found.map(key => [key, localStorage.getItem(key)])));
    if (body === savedPreferences) return;
    const response = await nativeFetch('/api/preferences', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Media-Token': tokenTag()?.content || '' }, body,
    });
    if (response.ok) savedPreferences = body;
  }

  async function heartbeat() {
    try {
      let response = await tellApp(false);
      if (response.status === 403 && await refreshToken()) response = await tellApp(false);
      if (!response.ok) return;
      const { link } = await response.json();
      if (link) window.showDownloadLink?.(link);
      await copyPreferences();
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

  // --- "Exit Media Grabber?", asked by the app's own window when X is clicked ---
  let exitQuestion = null;
  window.exitQuestionOpen = () => Boolean(exitQuestion?.open);
  window.showExitQuestion = ({ id, lines, remember }) => {
    exitQuestion?.remove();
    const dialog = exitQuestion = document.createElement('dialog');
    dialog.className = 'mg-dialog exit-question';
    dialog.setAttribute('aria-labelledby', 'exitQuestionTitle');
    dialog.innerHTML = `
      <form method="dialog">
        <div class="mg-dialog-head"><h2 id="exitQuestionTitle">Exit Media Grabber?</h2></div>
        <div class="mg-dialog-body"></div>
        <div class="mg-dialog-foot">
          <label class="mg-check push"><input type="checkbox"><span>Remember my choice</span></label>
          <button class="mg-btn is-quiet" value="cancel">Cancel</button>
          <button class="mg-btn" value="exit">Exit</button>
          <button class="mg-btn is-main" value="keep" autofocus>Keep running</button>
        </div>
      </form>`;
    dialog.querySelector('.mg-dialog-body').append(...lines.map(line => {
      const paragraph = document.createElement('p');
      paragraph.textContent = line;
      return paragraph;
    }));
    dialog.querySelector('.mg-check').hidden = !remember;
    // Esc closes the dialog without a value, which means Cancel. Keys must not reach the page's shortcuts.
    dialog.addEventListener('keydown', event => event.stopPropagation());
    dialog.addEventListener('close', () => {
      dialog.remove();
      nativeFetch('/api/exit_answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Media-Token': tokenTag()?.content || '' },
        body: JSON.stringify({ id, choice: dialog.returnValue || 'cancel', remember: dialog.querySelector('input').checked }),
      }).catch(() => {});
    });
    document.body.append(dialog);
    dialog.showModal();
    return true;
  };

  initHeartbeat();
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initShell);
  } else {
    initShell();
  }
})();
