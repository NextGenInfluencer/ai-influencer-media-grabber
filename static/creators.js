/* Saved creators on the Download screen: who they are, and a button that downloads what they posted
 * since last time. Data comes from /api/creators; downloads go through the normal download list. */
(() => {
  'use strict';

  const FIRST = 4;
  const ASK_ABOVE = 30;       // More posts than this are not downloaded without asking.
  const LISTING_LIMIT = 1000; // creators.LISTING_STEPS: longer profiles are not listed to the end.
  const ICONS = { instagram: 'fa-instagram', tiktok: 'fa-tiktok', youtube: 'fa-youtube' };

  const root = document.getElementById('creators');
  const states = new Map(); // creator id -> { text, busy, isNew, bad, login, pending }
  let creators = [], showAll = false, checkingAll = false, loadToken = 0;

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
  const button = (label, onclick, extra = '', disabled = false) =>
    el('button', { type: 'button', class: `mg-btn is-small ${extra}`, onclick, disabled }, label);
  const iconButton = (label, name, onclick) =>
    el('button', { type: 'button', class: 'mg-btn is-small is-quiet is-icon', title: label, 'aria-label': label, onclick },
      el('i', { class: `fa-solid ${name}`, 'aria-hidden': 'true' }));
  const count = (number, word) => `${number.toLocaleString()} ${word}${number === 1 ? '' : 's'}`;
  const siteIcon = creator => el('i', { class: `fa-brands ${ICONS[creator.site]}`, 'aria-hidden': 'true' });
  const fileUrl = path => `/api/preview_file?path=${encodeURIComponent(path)}`;
  const label = creator => (creator.site === 'youtube' ? creator.name : `@${creator.handle}`);
  const pictureUrl = creator => (creator.picture ? new URL(`/api/creators/${creator.id}/picture`, location.href).href : '');
  const browser = () => document.getElementById('browser').value;

  async function api(url, method = 'GET', body = undefined) {
    const response = await fetch(url, { method, cache: 'no-store',
      ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw Object.assign(new Error(data.error || 'The app did not answer. Try again.'), { login: data.login_required });
    }
    return data;
  }

  function checkedText(timestamp) {
    if (!timestamp) return 'Not checked yet';
    const date = new Date(timestamp * 1000);
    const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 864e5);
    if (days <= 0) return 'Checked today';
    if (days === 1) return 'Checked yesterday';
    if (days < 30) return `Checked ${days} days ago`;
    return `Checked ${date.toLocaleDateString(undefined, { dateStyle: 'medium' })}`;
  }

  // ─── Cards ───
  function shot(thumbnail) {
    const box = el('div');
    const media = thumbnail.type === 'image'
      ? el('img', { src: fileUrl(thumbnail.path), alt: '', loading: 'lazy' })
      : el('video', { src: `${fileUrl(thumbnail.path)}#t=0.5`, preload: 'metadata', muted: true, playsInline: true, tabindex: '-1' });
    media.addEventListener('error', () => media.remove());
    box.append(media);
    return box;
  }

  function picture(creator) {
    const box = el('div', { class: 'creator-picture' });
    if (creator.picture) {
      const image = el('img', { src: `/api/creators/${creator.id}/picture?v=${creator.picture}`, alt: '' });
      image.addEventListener('error', () => image.replaceWith(siteIcon(creator)));
      box.append(image);
    } else if (creator.thumbnails.length) {
      box.append(shot(creator.thumbnails[0]).firstChild);
    } else {
      box.append(siteIcon(creator));
    }
    return box;
  }

  function noteField(creator) {
    const field = el('input', { type: 'text', class: 'creator-note', value: creator.note, maxlength: '200',
      placeholder: 'Add a note', 'aria-label': `Note about ${label(creator)}` });
    field.addEventListener('keydown', event => { if (event.key === 'Enter') field.blur(); });
    field.addEventListener('change', async () => {
      try { creator.note = (await api(`/api/creators/${creator.id}`, 'PATCH', { note: field.value })).note; }
      catch (error) { window.showToast('The note was not saved', error.message); }
    });
    return field;
  }

  function actions(creator, state) {
    if (state.pending) {
      return [button(`Download all ${state.pending.length.toLocaleString()}`, () => downloadPosts(creator, state.pending)),
        button('Only from now on', () => skipPosts(creator, state.pending), 'push')];
    }
    const main = creator.files
      ? button('Get new posts', () => check(creator), 'push', state.busy)
      : button('Download everything', () => downloadProfile(creator), 'push', state.busy);
    return [main,
      creator.folder ? iconButton('Show in folder', 'fa-folder-open', () => window.openFolder(creator.folder)) : null,
      iconButton('Remove from the list', 'fa-xmark', () => remove(creator))];
  }

  function card(creator) {
    const state = states.get(creator.id) || {};
    const summary = [creator.files ? `${count(creator.files, 'file')} saved` : 'Nothing downloaded yet', checkedText(creator.last_checked)];
    const status = el('p', { class: `creator-state ${state.isNew ? 'is-new' : ''} ${state.bad ? 'is-bad' : ''}`, role: 'status' },
      state.text || summary.join('. '));
    if (state.login) status.insertAdjacentHTML('beforeend', window.loginActionsHtml());
    return el('article', { class: 'creator', 'data-id': creator.id },
      el('div', { class: 'creator-top' }, picture(creator),
        el('div', { class: 'creator-who' },
          el('a', { class: 'creator-name', href: creator.url, target: '_blank', rel: 'noreferrer', title: 'Open the profile' }, label(creator)),
          el('div', { class: 'creator-site' }, siteIcon(creator), creator.site_name),
          noteField(creator))),
      creator.thumbnails.length
        ? el('div', { class: 'creator-shots' }, ...creator.thumbnails.map(shot))
        : el('div', { class: 'creator-shots is-empty' }, el('p', { class: 'mg-hint' }, 'Their latest downloads will show here')),
      status,
      el('div', { class: 'creator-foot' }, ...actions(creator, state).filter(Boolean)));
  }

  function render() {
    root.hidden = !creators.length;
    const visible = showAll ? creators : creators.slice(0, FIRST);
    root.replaceChildren(
      el('div', { class: 'creators-head' }, el('h2', { id: 'creatorsTitle' }, 'Creators'),
        creators.filter(creator => creator.files).length > 1
          ? button(checkingAll ? 'Checking…' : 'Check all', checkAll, 'is-quiet', checkingAll) : null),
      el('div', { class: 'creators-list' }, ...visible.map(card)),
      creators.length > FIRST
        ? button(showAll ? 'Show fewer' : `Show all ${creators.length}`, () => { showAll = !showAll; render(); }, 'is-quiet creators-more') : '');
  }

  /** Redraw one card only, so a note being typed on another card is not lost. */
  function setState(creator, state) {
    if (state) states.set(creator.id, state); else states.delete(creator.id);
    const old = root.querySelector(`[data-id="${creator.id}"]`);
    if (old) old.replaceWith(card(creators.find(row => row.id === creator.id) || creator));
  }

  async function load() {
    const token = ++loadToken;
    try {
      const rows = await api('/api/creators');
      if (token !== loadToken) return;
      creators = rows;
      if (root.querySelector('.creator-note:focus')) return; // Redrawn after the next change.
      render();
    } catch (error) {
      console.error('Could not load the saved creators', error);
    }
  }

  // ─── Actions ───
  const accepted = () => window.ensureNoticeAccepted('download_copyright');

  async function downloadPosts(creator, urls) {
    if (!(await accepted())) return;
    if (urls.length >= LISTING_LIMIT) { startProfile(creator); return; }
    const row = window.queuePosts(urls, `${count(urls.length, 'new post')} from ${label(creator)}`, pictureUrl(creator));
    setState(creator, { text: `Downloading ${count(urls.length, 'new post')}. Follow it under Your downloads.`, links: row.dataset.url });
  }

  async function downloadProfile(creator) {
    if (!(await accepted())) return;
    startProfile(creator);
  }

  function startProfile(creator) {
    const row = window.queueProfile(creator.url, { is_profile: true, platform: creator.site, username: label(creator).replace(/^@/, ''), thumbnail: pictureUrl(creator) });
    setState(creator, { text: 'Downloading everything. Follow it under Your downloads.', links: row.dataset.url });
  }

  async function skipPosts(creator, urls) {
    try {
      await api(`/api/creators/${creator.id}/skip`, 'POST', { urls });
      setState(creator, { text: 'Only posts from now on will count as new.' });
    } catch (error) { setState(creator, { text: error.message, bad: true }); }
  }

  async function check(creator) {
    if (states.get(creator.id)?.busy) return;
    setState(creator, { text: 'Looking for new posts…', busy: true });
    try {
      const { urls } = await api(`/api/creators/${creator.id}/check`, 'POST', { browser: browser(), path: document.getElementById('path').value });
      creator.last_checked = Date.now() / 1000;
      if (!urls.length) setState(creator, { text: 'No new posts' });
      else if (urls.length > ASK_ABOVE) {
        const many = urls.length >= LISTING_LIMIT ? `More than ${LISTING_LIMIT.toLocaleString()} posts` : count(urls.length, 'post');
        setState(creator, { text: `${many} you haven't downloaded`, isNew: true, pending: urls });
      } else await downloadPosts(creator, urls);
    } catch (error) {
      setState(creator, { text: error.message, bad: true, login: error.login });
    }
    if (!creator.picture) fetchPicture(creator);
  }

  async function checkAll() {
    checkingAll = true;
    render();
    for (const creator of creators.filter(row => row.files && !states.get(row.id)?.pending)) await check(creator);
    checkingAll = false;
    render();
  }

  /** The card works without a picture, so a failure here is not reported. */
  async function fetchPicture(creator) {
    try {
      await api(`/api/creators/${creator.id}/picture`, 'POST', { browser: browser() });
      await load();
    } catch (error) { console.warn(`No profile picture for ${label(creator)}:`, error.message); }
  }

  async function remove(creator) {
    if (!window.confirm(`Remove ${label(creator)} from your creators? The files you downloaded stay.`)) return;
    try {
      await api(`/api/creators/${creator.id}`, 'DELETE');
      states.delete(creator.id);
      await load();
    } catch (error) { window.showToast('Could not remove the creator', error.message); }
  }

  /** "Save creator" on a profile link, before and after it is downloaded. */
  window.offerCreator = (row, url, info) => {
    if (!info?.is_profile || !ICONS[info.platform] || new URL(url).searchParams.has('list')) return;
    const save = button('Save creator', async () => {
      save.disabled = true;
      try {
        const creator = await api('/api/creators', 'POST', { url, name: info.creator || info.username });
        save.textContent = 'Saved to Creators';
        await load();
        fetchPicture(creator);
      } catch (error) {
        save.disabled = false;
        window.showToast('Could not save the creator', error.message);
      }
    }, 'creator-offer');
    const saved = creators.some(creator => creator.site === info.platform
      && [creator.handle, creator.name.toLowerCase()].includes(String(info.username).toLowerCase()));
    if (!saved) row.querySelector('.task-main').append(save);
  };

  /** Called for every download that finished, failed or was stopped. */
  window.creatorDownloadEnded = links => {
    for (const [id, state] of states) if (state.links === links) states.delete(id);
    load();
  };

  document.addEventListener('DOMContentLoaded', load);
})();
