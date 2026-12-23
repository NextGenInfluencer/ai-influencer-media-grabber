/* Shared app shell: #tab links and header popover menus. */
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

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initShell);
  } else {
    initShell();
  }
})();
