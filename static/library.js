/* Library: one place to find everything the app has saved (downloads, exports, projects, history).
 * Fills #section-gallery of the main page. File data comes from /api/gallery, projects from
 * /api/captions and the save log from /api/history. */
(() => {
  'use strict';

  const PAGE = 60;
  const VIEWS = [['all', 'Everything'], ['downloads', 'Downloads'], ['made', 'Made here'],
    ['projects', 'Projects'], ['liked', 'Liked'], ['history', 'History']];
  const POST_TYPES = [['', 'All posts'], ['reel', 'Reels'], ['photo', 'Photos'], ['carousel', 'Carousels']];
  const FILE_TYPES = [['', 'All types'], ['video', 'Videos'], ['image', 'Photos'], ['audio', 'Audio'], ['frame', 'First frames']];

  const state = { view: 'all', query: '', place: '', creator: '', post: '', type: '' };
  let root, files = [], projects = [], entries = [], posters = new Map();
  let tiles = [], shown = PAGE, open = null, loadToken = 0;

  // ─── Small helpers ───
  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else if (key in node && typeof value !== 'string') node[key] = value;
      else node.setAttribute(key, value);
    }
    node.append(...children.filter(child => child !== null && child !== undefined && child !== false));
    return node;
  }
  const icon = name => el('i', { class: `fa-solid ${name}`, 'aria-hidden': 'true' });
  const button = (label, onclick, extra = '', iconName = '') =>
    el('button', { type: 'button', class: `mg-btn ${extra}`, onclick }, iconName ? icon(iconName) : null, label);
  const toast = (title, message) => window.showToast?.(title, message);

  async function api(url, method = 'GET', body = undefined) {
    const response = await fetch(url, { method, cache: 'no-store',
      ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'The app did not answer. Try again.');
    return data;
  }

  function size(bytes) {
    if (!bytes) return '';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    const power = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
    return `${(bytes / 1024 ** power).toFixed(power > 1 ? 1 : 0)} ${units[power]}`;
  }
  const length = seconds => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

  function day(timestamp) {
    const date = new Date(timestamp * 1000), today = new Date();
    const days = Math.round((new Date(today).setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 864e5);
    if (days <= 0) return 'Today';
    if (days === 1) return 'Yesterday';
    if (days < 7) return 'Earlier this week';
    return date.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  }
  const when = timestamp => new Date(timestamp * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

  const separator = path => (path.includes('\\') ? '\\' : '/');
  const folderOf = path => path.slice(0, Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\')));
  /** "Documents › Media Grabber › Exports": the end of a path, which is the part people recognise. */
  function trail(path, parts = 4) {
    return path.split(/[\\/]/).filter(Boolean).slice(-parts).join(' › ');
  }
  function commonFolder(paths) {
    if (!paths.length) return '';
    const mark = separator(paths[0]);
    let common = folderOf(paths[0]).split(mark);
    for (const path of paths) {
      const parts = folderOf(path).split(mark);
      let same = 0;
      while (same < common.length && common[same] === parts[same]) same += 1;
      common = common.slice(0, same);
    }
    return common.length > 1 ? common.join(mark) : '';
  }

  // ─── Actions on a file ───
  async function showInFolder(path) {
    try {
      const result = await api('/api/open_folder', 'POST', { path });
      if (result.missing) toast('File not found', 'It was moved or deleted. This is the folder it was saved in.');
    } catch (error) { toast('Could not open the folder', error.message); }
  }
  async function openInPlayer(path) {
    try { await api('/api/open_file', 'POST', { path }); } catch (error) { toast('Could not open the file', error.message); }
  }
  async function copyPath(path) {
    try { await navigator.clipboard.writeText(path); toast('Location copied', path); } catch { toast('Location', path); }
  }
  async function setLiked(item, liked) {
    try {
      await api('/api/gallery/like', 'POST', { path: item.full_path, liked });
      item.liked = liked;
      render();
    } catch (error) { toast('Could not save the like', error.message); }
  }

  // ─── Filtering ───
  function reset(view) {
    Object.assign(state, { view, place: '', creator: '', post: '', type: '' });
    shown = PAGE;
  }

  const isDownload = item => item.category === 'download' || item.category === 'frame' || item.category === 'stock';

  function inView(item) {
    if (state.view === 'downloads') return isDownload(item);
    if (state.view === 'made') return item.category === 'export';
    if (state.view === 'liked') return item.liked;
    return true;
  }

  function matches(item, ignore = '') {
    if (!inView(item)) return false;
    // Automatic first frames repeat every video, so they only show when asked for (or liked).
    if (state.type === 'frame' ? item.category !== 'frame' : item.category === 'frame' && !(state.view === 'liked')) return false;
    if (state.type && state.type !== 'frame' && item.type !== state.type) return false;
    if (state.place && ignore !== 'place' && item.place !== state.place) return false;
    if (state.creator && ignore !== 'creator' && item.uploader !== state.creator) return false;
    if (state.post && item.post_type !== state.post) return false;
    if (!state.query) return true;
    const text = `${item.title} ${item.name} ${item.uploader || ''} ${item.place}`.toLowerCase();
    return state.query.toLowerCase().split(/\s+/).every(word => text.includes(word));
  }

  /** One tile per file, except that the slides of a carousel share one. */
  function toTiles(items) {
    const groups = new Map(), result = [];
    for (const item of items) {
      if (!item.group) { result.push([item]); continue; }
      const existing = groups.get(item.group);
      if (existing) existing.push(item);
      else { const tile = [item]; groups.set(item.group, tile); result.push(tile); }
    }
    groups.forEach(tile => tile.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })));
    return result;
  }

  // ─── Building the screen ───
  function build() {
    root = document.getElementById('libraryRoot');
    if (!root || root.childElementCount) return !!root;
    root.append(
      el('div', { class: 'lib-top' },
        el('div', { class: 'mg-choices', id: 'libraryViewChoices', role: 'group', 'aria-label': 'What to show' },
          ...VIEWS.map(([key, label]) => el('button', { type: 'button', class: 'mg-choice', 'data-view': key,
            onclick: () => { reset(key); render(); } }, label))),
        el('input', { type: 'search', class: 'mg-input lib-search', id: 'librarySearch', placeholder: 'Search by name or creator',
          'aria-label': 'Search the library', oninput: event => { state.query = event.target.value.trim(); shown = PAGE; render(); } })),
      el('div', { class: 'lib-filters', id: 'libraryFilters' }),
      el('div', { class: 'lib-where', id: 'libraryWhere' }),
      el('div', { id: 'libraryResults' }));
    return true;
  }

  function select(label, key, options) {
    const node = el('select', { class: 'mg-select', 'aria-label': label,
      onchange: event => {
        state[key] = event.target.value;
        if (key === 'place') { state.creator = ''; state.post = ''; }
        shown = PAGE; render();
      } }, ...options.map(([value, text]) => el('option', { value }, text)));
    node.value = state[key];
    return node;
  }

  const counted = (items, key) => {
    const counts = new Map();
    items.forEach(item => { if (item[key]) counts.set(item[key], (counts.get(item[key]) || 0) + 1); });
    return [...counts].sort((a, b) => a[0].localeCompare(b[0]));
  };

  function renderFilters() {
    const box = document.getElementById('libraryFilters');
    const focused = box.contains(document.activeElement) ? document.activeElement.getAttribute('aria-label') : '';
    box.replaceChildren();
    if (state.view === 'projects' || state.view === 'history') return;
    if (state.view === 'downloads') {
      const places = counted(files.filter(item => matches(item, 'place')), 'place');
      box.append(select('Site', 'place', [['', 'All sites'], ...places.map(([name]) => [name, name])]));
      const creators = counted(files.filter(item => matches(item, 'creator')), 'uploader');
      if (creators.length || state.creator) {
        const names = state.creator && !creators.some(([name]) => name === state.creator) ? [[state.creator, 0], ...creators] : creators;
        box.append(select('Creator', 'creator', [['', 'All creators'], ...names.map(([name, count]) => [name, `${name} (${count})`])]));
      }
      if (state.place === 'Instagram' && (state.post || files.some(item => item.post_type))) {
        box.append(el('div', { class: 'mg-choices', role: 'group', 'aria-label': 'Kind of post' },
          ...POST_TYPES.map(([key, label]) => el('button', { type: 'button', class: 'mg-choice', 'aria-pressed': String(state.post === key),
            onclick: () => { state.post = key; shown = PAGE; render(); } }, label))));
      }
    } else if (state.view === 'made') {
      const places = counted(files.filter(item => matches(item, 'place')), 'place');
      box.append(select('Made with', 'place', [['', 'All tools'], ...places.map(([name]) => [name, name])]));
    }
    box.append(select('File type', 'type', state.view === 'made' ? FILE_TYPES.slice(0, 4) : FILE_TYPES));
    if (focused) [...box.children].find(node => node.getAttribute('aria-label') === focused)?.focus();
  }

  function renderWhere(items) {
    const where = document.getElementById('libraryWhere');
    where.replaceChildren();
    if (state.view === 'history') {
      where.append(el('span', {}, 'Everything the app saved, newest first.'));
      if (entries.length) where.append(button('Clear history', clearHistory, 'is-quiet is-small'));
      return;
    }
    if (state.view === 'projects') {
      where.append(el('span', {}, 'Captions Studio projects are saved as you work. Open one to keep editing.'));
      return;
    }
    const folder = commonFolder(items.map(item => item.full_path));
    const count = items.length === 1 ? '1 file' : `${items.length} files`;
    where.append(el('span', {}, folder ? `${count} in ` : count, folder ? el('strong', { title: folder }, trail(folder)) : null),
      button('Open folder', () => showInFolder(folder), 'is-small', 'fa-folder-open'));
  }

  function picture(item) {
    if (item.type === 'image') return el('img', { src: item.url, alt: '', loading: 'lazy' });
    if (item.type === 'audio') return el('span', { class: 'lib-audio' }, icon('fa-music'));
    const poster = posters.get(item.full_path);
    if (poster) return el('img', { src: poster, alt: '', loading: 'lazy' });
    return el('video', { src: `${item.url}#t=0.5`, preload: 'metadata', muted: true, playsInline: true, tabindex: '-1' });
  }

  function fileTile(tile) {
    const item = tile[0], slides = tile.length > 1 ? tile.length : 0;
    const title = slides || item.post_type === 'carousel' ? `Carousel by ${item.uploader || 'unknown'}` : item.title;
    const from = item.uploader && isDownload(item) ? (state.place ? item.uploader : `${item.uploader} · ${item.place}`) : item.place;
    return el('div', { class: 'lib-tile' },
      el('button', { type: 'button', class: 'lib-thumb', 'aria-label': `Open ${title}`, onclick: () => openDetails(tile, 0) },
        picture(item),
        item.type === 'video' && !slides ? el('span', { class: 'lib-mark' }, icon('fa-play')) : null,
        slides ? el('span', { class: 'lib-mark' }, icon('fa-images'), String(slides)) : null),
      el('div', { class: 'lib-name', title: item.name }, title),
      el('div', { class: 'lib-from' }, el('span', {}, from),
        el('button', { type: 'button', class: 'lib-act', title: 'Show in folder', 'aria-label': `Show ${title} in its folder`,
          onclick: () => showInFolder(item.full_path) }, icon('fa-folder-open')),
        el('button', { type: 'button', class: `lib-act${item.liked ? ' is-on' : ''}`, title: item.liked ? 'Remove like' : 'Like',
          'aria-label': item.liked ? `Remove like from ${title}` : `Like ${title}`, onclick: () => setLiked(item, !item.liked) }, icon('fa-heart'))));
  }

  function empty(title, text, action) {
    return el('div', { class: 'lib-empty' }, el('h3', {}, title), el('p', {}, text), action);
  }
  const clearFilters = () => button('Clear search and filters', () => {
    reset(state.view); state.query = ''; document.getElementById('librarySearch').value = ''; render();
  });

  function nothingHere() {
    if (state.query || state.place || state.creator || state.post || state.type) {
      return empty('Nothing matches', 'Try fewer words, or clear the filters.', clearFilters());
    }
    if (state.view === 'liked') return empty('No liked files yet', 'Press the heart on any file to keep it here.');
    if (state.view === 'made') return empty('Nothing made yet', 'Videos from Captions Studio and Media Tools, cleaned files and grabbed frames appear here.');
    return empty('Nothing saved yet', 'Your downloads appear here as soon as they finish.',
      button('Go to Downloader', () => window.switchTab('downloader'), 'is-main'));
  }

  /** Append items under date headings, a page at a time. */
  function fill(list, timeOf, make, gridClass) {
    const results = document.getElementById('libraryResults');
    results.replaceChildren();
    let heading = '', grid = null;
    list.slice(0, shown).forEach(entry => {
      const label = day(timeOf(entry));
      if (label !== heading) {
        heading = label;
        grid = el('div', { class: gridClass });
        results.append(el('h3', { class: 'lib-day' }, label), grid);
      }
      grid.append(make(entry));
    });
    if (list.length > shown) {
      results.append(el('div', { class: 'lib-more' },
        button(`Show more (${list.length - shown} left)`, () => { shown += PAGE; render(); })));
    }
  }

  function render() {
    if (!root) return;
    root.querySelectorAll('[data-view]').forEach(choice => choice.setAttribute('aria-pressed', String(choice.dataset.view === state.view)));
    renderFilters();
    const results = document.getElementById('libraryResults');
    if (state.view === 'projects') { renderWhere([]); return renderProjects(results); }
    if (state.view === 'history') { renderWhere([]); return renderHistory(results); }
    const items = files.filter(item => matches(item));
    tiles = toTiles(items);
    renderWhere(items);
    if (!tiles.length) return results.replaceChildren(nothingHere());
    fill(tiles, tile => Math.max(...tile.map(item => item.timestamp)), fileTile, 'lib-grid');
  }

  const found = text => state.query.toLowerCase().split(/\s+/).every(word => text.toLowerCase().includes(word));

  function renderProjects(results) {
    const list = projects.filter(project => found(project.name));
    if (!list.length) {
      return results.replaceChildren(state.query ? empty('Nothing matches', 'Try fewer words.', clearFilters())
        : empty('No projects yet', 'Add captions to a video in Captions Studio and the project is kept here.',
          el('a', { class: 'mg-btn is-main', href: '/captions' }, 'Open Captions Studio')));
    }
    fill(list, project => project.updated, project => {
      const name = project.name.replace(/\.(mp4|mov|mkv|webm|avi|m4v|mp3|wav|m4a|flac|ogg)$/i, '');
      const facts = [project.duration ? length(project.duration) : '', project.lines === 1 ? '1 caption' : `${project.lines || 0} captions`,
        project.last_export_path ? 'Exported' : ''].filter(Boolean).join(' · ');
      return el('div', { class: 'lib-tile' },
        el('a', { class: 'lib-thumb', href: `/captions?project=${encodeURIComponent(project.id)}`, 'aria-label': `Open project ${name}` },
          el('video', { src: `/api/captions/${encodeURIComponent(project.id)}/media/preview.mp4#t=0.5`, preload: 'metadata', muted: true, playsInline: true, tabindex: '-1' })),
        el('div', { class: 'lib-name', title: name }, name),
        el('div', { class: 'lib-from' }, el('span', { title: when(project.updated) }, facts),
          project.last_export_path ? el('button', { type: 'button', class: 'lib-act', title: 'Show the exported video in its folder',
            'aria-label': `Show the exported video of ${name} in its folder`, onclick: () => showInFolder(project.last_export_path) }, icon('fa-folder-open')) : null));
    }, 'lib-grid');
  }

  function renderHistory(results) {
    const list = entries.filter(entry => found(`${entry.title || ''} ${entry.uploader || ''} ${entry.platform || ''} ${entry.url || ''}`));
    if (!list.length) {
      return results.replaceChildren(state.query ? empty('Nothing matches', 'Try fewer words.', clearFilters())
        : empty('No history yet', 'Every download and export is listed here, with where it was saved.'));
    }
    fill(list, entry => entry.timestamp || 0, entry => {
      const from = [entry.uploader && entry.uploader !== 'Unknown' ? entry.uploader : '', entry.platform].filter(Boolean).join(' · ');
      return el('div', { class: 'lib-row' },
        el('div', { class: 'lib-row-main' },
          el('div', { class: 'lib-name', title: entry.title || '' }, entry.title || 'Untitled'),
          el('div', { class: 'lib-from' }, el('span', { title: entry.file_path || '' },
            `${from} · ${when(entry.timestamp || 0)}`, entry.file_path && entry.exists ? ` · ${trail(folderOf(entry.file_path), 2)}` : ''))),
        entry.exists ? null : el('span', { class: 'lib-gone' }, 'Moved or deleted'),
        /^https?:\/\//.test(entry.url || '') ? el('a', { class: 'mg-btn is-quiet is-small', href: entry.url, target: '_blank', rel: 'noreferrer' }, 'Original post') : null,
        entry.exists ? button('Show in folder', () => showInFolder(entry.file_path), 'is-small', 'fa-folder-open') : null,
        el('button', { type: 'button', class: 'mg-btn is-quiet is-small is-icon', title: 'Remove from history. The file is kept.',
          'aria-label': `Remove ${entry.title || 'entry'} from history`, onclick: () => forget(entry) }, icon('fa-xmark')));
    }, 'lib-list');
  }

  async function forget(entry) {
    try {
      await api(`/api/history/${encodeURIComponent(entry.id)}`, 'DELETE');
      entries = entries.filter(other => other !== entry);
      render();
    } catch (error) { toast('Could not change the history', error.message); }
  }
  async function clearHistory() {
    if (!window.confirm('Clear the whole history? Your files are kept.')) return;
    try { await api('/api/history', 'DELETE'); entries = []; render(); } catch (error) { toast('Could not clear the history', error.message); }
  }

  // ─── Details of one file ───
  function dialog() {
    let node = document.getElementById('libraryDialog');
    if (node) return node;
    node = el('dialog', { class: 'mg-dialog is-wide lib-dialog', id: 'libraryDialog', 'aria-labelledby': 'libraryDialogTitle',
      onclick: event => { if (event.target === node) node.close(); },
      onclose: () => { open = null; node.replaceChildren(); },
      onkeydown: event => {
        if (event.target.closest('video, audio')) return;
        if (event.key === 'ArrowLeft') step(-1);
        if (event.key === 'ArrowRight') step(1);
      } });
    document.body.append(node);
    return node;
  }

  function step(direction) {
    if (!open) return;
    const slide = open.slide + direction;
    if (open.tile[slide]) return openDetails(open.tile, slide);
    const next = tiles[tiles.indexOf(open.tile) + direction];
    if (next) openDetails(next, direction > 0 ? 0 : next.length - 1);
  }

  function openDetails(tile, slide) {
    const item = tile[slide], node = dialog();
    open = { tile, slide };
    let player = null;
    if (item.type === 'image') player = el('img', { src: item.url, alt: item.title });
    else player = el(item.type === 'audio' ? 'audio' : 'video', { src: item.url, controls: true, autoplay: true, playsInline: true });
    const facts = [item.uploader && isDownload(item) ? item.uploader : '', item.place, size(item.size), when(item.timestamp),
      tile.length > 1 ? `Slide ${slide + 1} of ${tile.length}` : ''].filter(Boolean).join(' · ');
    node.replaceChildren(
      el('div', { class: 'mg-dialog-head' }, el('h2', { id: 'libraryDialogTitle', title: item.name }, item.title),
        el('button', { type: 'button', class: 'mg-btn is-quiet is-icon', 'aria-label': 'Close', onclick: () => node.close() }, icon('fa-xmark'))),
      el('div', { class: 'lib-stage' },
        el('button', { type: 'button', class: 'mg-btn is-icon', 'aria-label': 'Previous', onclick: () => step(-1) }, icon('fa-chevron-left')),
        el('div', { class: 'lib-player' }, player),
        el('button', { type: 'button', class: 'mg-btn is-icon', 'aria-label': 'Next', onclick: () => step(1) }, icon('fa-chevron-right'))),
      el('div', { class: 'lib-facts' }, el('span', {}, facts),
        el('span', { class: 'lib-path' }, 'Saved in ', el('strong', { title: item.full_path }, trail(folderOf(item.full_path), 5)),
          el('button', { type: 'button', class: 'mg-link', onclick: () => copyPath(item.full_path) }, 'Copy location'))),
      el('div', { class: 'mg-dialog-foot' },
        button('Delete', () => remove(item), 'is-quiet is-danger push'),
        item.source_url ? el('a', { class: 'mg-btn is-quiet', href: item.source_url, target: '_blank', rel: 'noreferrer' }, 'Original post') : null,
        item.type === 'video' ? button('Save this frame', () => grabFrame(item, player), 'is-quiet') : null,
        item.type === 'video' ? el('a', { class: 'mg-btn', href: `/captions?import=${encodeURIComponent(item.full_path)}` }, 'Add captions') : null,
        button('Play in my player', () => openInPlayer(item.full_path)),
        button('Show in folder', () => showInFolder(item.full_path), 'is-main', 'fa-folder-open')));
    if (!node.open) node.showModal();
  }

  async function grabFrame(item, player) {
    try {
      await api('/api/grab_frame', 'POST', { path: item.full_path, timestamp: player.currentTime || 0 });
      toast('Frame saved', 'It is in Library, under Made here.');
      load();
    } catch (error) { toast('Could not save the frame', error.message); }
  }

  async function remove(item) {
    if (!window.confirm(`Move "${item.name}" to the Recycle Bin?`)) return;
    try {
      await api('/api/gallery/delete', 'POST', { path: item.full_path });
      dialog().close();
      await load();
    } catch (error) { toast('Could not delete the file', error.message); }
  }

  // ─── Loading ───
  async function load() {
    if (!build()) return;
    const token = ++loadToken;
    const results = document.getElementById('libraryResults');
    if (!results.childElementCount) results.append(el('p', { class: 'mg-hint' }, 'Loading your files…'));
    const [gallery, captions, history] = await Promise.allSettled([api('/api/gallery'), api('/api/captions'), api('/api/history')]);
    if (token !== loadToken) return;
    if (gallery.status === 'rejected') {
      return results.replaceChildren(empty('The library could not be loaded', gallery.reason.message, button('Try again', load)));
    }
    files = gallery.value;
    projects = captions.status === 'fulfilled' ? captions.value : [];
    entries = history.status === 'fulfilled' ? history.value : [];
    posters = new Map();
    const frames = new Map(files.filter(item => item.category === 'frame').map(item => [item.full_path, item.url]));
    for (const item of files) {
      if (item.type !== 'video') continue;
      const mark = separator(item.full_path), folder = folderOf(item.full_path);
      const name = `${item.full_path.slice(folder.length + 1).replace(/\.[^.]+$/, '')}_first_frame.png`;
      const poster = frames.get(`${folder}${mark}Details${mark}${name}`) || frames.get(`${folder}${mark}${name}`);
      if (poster) posters.set(item.full_path, poster);
    }
    render();
  }

  /** Called by the page whenever something new was saved; only refreshes when Library is on screen. */
  window.loadGallery = () => {
    const section = document.getElementById('section-gallery');
    if (section && !section.classList.contains('hidden')) load();
  };
  window.loadHistory = window.loadGallery;
  /** Open Library on one of its views, e.g. from the old #history link. */
  window.showLibraryView = view => { if (view && view !== state.view) reset(view); };
})();
