"""Saved creators: a short list of profiles the person follows, and which posts they already have.

Checking a creator lists their newest posts and compares them with every post downloaded before,
so a post whose file was deleted afterwards is not offered again. Nothing is checked on its own.

Files in the app's data folder::

    creators.json            the saved creators
    creators/<id>.jpg        the app's own copy of each profile picture
    downloaded_posts.json    ids of downloaded posts, per site
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Any, Callable, Iterable
import urllib.parse
import uuid

from PIL import Image, ImageOps
import requests
import yt_dlp

import download_support as support
from media_safety import MEDIA_EXTENSIONS, safe_media_name
import profile_download
import saved_work

MAX_NOTE = 200
MAX_PICTURE_BYTES = 15 * 1024 * 1024
PICTURE_SIZE = 320
THUMBNAILS = 4
# A feed is read in growing steps until it reaches posts that were downloaded before.
LISTING_STEPS = (48, 200, 1000)
_TAIL = 5  # Pinned posts come first, so only the end of a listing tells how far back it goes.

SITES = {'instagram': 'Instagram', 'tiktok': 'TikTok', 'youtube': 'YouTube'}
_SHORTCODE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
_lock = threading.RLock()


class CreatorError(ValueError):
    """The message is shown to the person."""


# --- Post ids ---------------------------------------------------------------------------------

def _instagram_id(code: str) -> str:
    """Numeric post id behind ``instagram.com/p/<code>``; file names use either of the two."""
    number = 0
    for letter in code[:11]:  # Codes of private posts carry extra letters after the id.
        number = number * 64 + _SHORTCODE.index(letter)
    return str(number)


def post_ids(site: str, url: str = '', path: str = '') -> set[str]:
    """Ids of the post that a link or a downloaded file belongs to."""
    parts = [part for part in re.split(r'[\\/]', path) if part]
    stem = re.sub(r' \(\d+\)$', '', os.path.splitext(parts[-1])[0]) if parts else ''
    found: set[str] = set()
    if site == 'youtube':
        link = re.search(r'(?:[?&]v=|/shorts/|/live/|/embed/|youtu\.be/)([\w-]{11})(?![\w-])', url)
        name = re.search(r'_([\w-]{11})$', stem)
        found.update(match[1] for match in (link, name) if match)
    elif site in ('instagram', 'tiktok'):
        # Long numbers in the file name or the link are post or slide ids.
        found.update(re.findall(r'(?<!\d)\d{15,20}(?!\d)', f'{stem} {url}'))
        if site == 'instagram':
            codes = re.findall(r'/(?:p|reel|reels|tv)/([\w-]{8,})', url)
            codes += re.findall(r'_([\w-]{11})$', stem, re.ASCII)
            if len(parts) > 2 and parts[-3] == 'Carousels':
                codes += re.findall(r'(?:^| )([\w-]{11})$', parts[-2], re.ASCII)
            found.update(_instagram_id(code) for code in codes if code.isascii())
    return found


def _site_of(url: str) -> str | None:
    folder = support.platform_folder(url)
    return next((site for site, name in SITES.items() if name == folder), None)


# --- Storage ----------------------------------------------------------------------------------

def _creators_file() -> Path:
    return support.data_dir() / 'creators.json'


def _posts_file() -> Path:
    return support.data_dir() / 'downloaded_posts.json'


def picture_path(creator_id: str) -> Path:
    return support.data_dir() / 'creators' / f'{creator_id}.jpg'


def _is_creator_list(data: Any) -> bool:
    return isinstance(data, list) and all(isinstance(item, dict) and item.get('id') for item in data)


def _is_post_index(data: Any) -> bool:
    return isinstance(data, dict) and all(isinstance(ids, list) for ids in data.values())


def _load() -> list[dict]:
    return support.read_json_with_recovery(_creators_file(), list, _is_creator_list)


def _save(rows: list[dict]) -> None:
    support.write_json_with_backup(_creators_file(), rows, _is_creator_list)


def get(creator_id: str) -> dict:
    with _lock:
        for row in _load():
            if row['id'] == creator_id:
                return row
    raise CreatorError('This creator is no longer in your list.')


def update(creator_id: str, **changes) -> dict:
    with _lock:
        rows = _load()
        for row in rows:
            if row['id'] == creator_id:
                row.update(changes)
                _save(rows)
                return row
    raise CreatorError('This creator is no longer in your list.')


def identify(url: str) -> tuple[str, str, str]:
    """``(site, handle, address)`` of a profile link."""
    url = str(url or '').strip()
    if url.startswith(('http://', 'https://')):
        if support.is_instagram_profile_url(url):
            handle = support.extract_instagram_username(url).lower()
            return 'instagram', handle, f'https://www.instagram.com/{handle}/'
        if profile_download.is_tiktok_profile_url(url):
            handle = (profile_download.tiktok_username(url) or '').lower()
            return 'tiktok', handle, f'https://www.tiktok.com/@{handle}'
        if profile_download.is_youtube_collection_url(url) and not support.wants_playlist(url):
            parts = [urllib.parse.unquote(part) for part in urllib.parse.urlsplit(url).path.split('/') if part]
            handle = parts[0].lower() if parts[0].startswith('@') else '/'.join(parts[:2])
            return 'youtube', handle.lstrip('@'), 'https://www.youtube.com/' + urllib.parse.quote(handle, safe='@/')
    raise CreatorError('Only Instagram, TikTok and YouTube profiles can be saved as creators.')


def save_creator(url: str, name: str = '') -> dict:
    site, handle, address = identify(url)
    with _lock:
        rows = _load()
        for row in rows:
            if row['site'] == site and row['handle'] == handle:
                return row
        row = {'id': uuid.uuid4().hex, 'site': site, 'handle': handle, 'url': address,
               'name': ' '.join(str(name or '').split())[:100] or handle,
               'note': '', 'added': time.time(), 'last_checked': None}
        _save([row, *rows])
        return row


def learn_name(creator: dict, name: str | None) -> None:
    """Remember the name a site shows for a creator: Instagram downloads are saved in a folder of that name."""
    name = ' '.join(str(name or '').split())[:100]
    with _lock:
        row = get(creator['id'])
        if name and name != row['name']:
            # A creator can change their name; downloads made before that stay in the old folder.
            update(row['id'], name=name, old_names=[*row.get('old_names', []), row['name']][-20:])


def learn_profile_name(url: str, name: str | None) -> None:
    """``learn_name`` for a profile link, when it belongs to a saved creator."""
    try:
        site, handle, _ = identify(url)
    except CreatorError:
        return
    for row in _load():
        if row['site'] == site and row['handle'] == handle:
            learn_name(row, name)


def set_note(creator_id: str, note: str) -> dict:
    return update(creator_id, note=' '.join(str(note or '').split())[:MAX_NOTE])


def remove(creator_id: str) -> None:
    """Take a creator off the list. Downloads and the record of downloaded posts stay."""
    with _lock:
        get(creator_id)
        _save([row for row in _load() if row['id'] != creator_id])
        picture_path(creator_id).unlink(missing_ok=True)


# --- What was downloaded before ---------------------------------------------------------------

def remember_download(url: str, path: str) -> None:
    """Record the post behind a file that was just downloaded."""
    site = _site_of(url)
    if site:
        _remember(site, post_ids(site, url, path))


def _remember(site: str, ids: Iterable[str]) -> set[str]:
    """Add ids to the record and return everything recorded for the site."""
    with _lock:
        index = support.read_json_with_recovery(_posts_file(), dict, _is_post_index)
        known = set(index.get(site, []))
        if not known.issuperset(ids):
            known.update(ids)
            index[site] = sorted(known)
            support.write_json_with_backup(_posts_file(), index, _is_post_index)
        return known


def skip_posts(creator_id: str, urls: Iterable[str]) -> None:
    """Treat posts as already handled, so only later ones count as new."""
    site = get(creator_id)['site']
    _remember(site, {post for url in urls if isinstance(url, str) for post in post_ids(site, url)})


def downloaded_posts(site: str, save_dirs: Iterable[str | os.PathLike], history: list[dict]) -> set[str]:
    """Every post of a site that was downloaded: recorded, listed in history, or on disk."""
    ids: set[str] = set()
    for entry in history:
        url = str(entry.get('url') or '')
        if entry.get('kind', 'download') == 'download' and _site_of(url) == site:
            ids |= post_ids(site, url, str(entry.get('file_path') or ''))
    for root in {Path(root) / SITES[site] for root in save_dirs}:
        for file in _media_files(root):
            ids |= post_ids(site, path=str(file))
    return _remember(site, ids)


def is_downloaded(url: str, known: dict[str, set[str]]) -> bool:
    site = _site_of(url)
    return bool(site and post_ids(site, url) & known.get(site, set()))


def _media_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [Path(root, name) for root, _, names in os.walk(folder) for name in names
            if os.path.splitext(name)[1].lower() in MEDIA_EXTENSIONS and not saved_work.is_first_frame(name)
            and os.path.basename(root) != saved_work.DETAILS]


# --- Cards ------------------------------------------------------------------------------------

def _folder_names(creator: dict) -> set[str]:
    names = {creator['handle'], creator['name'], *creator.get('old_names', [])}
    if creator['site'] == 'instagram':  # The downloader drops everything after the last dot.
        names |= {safe_media_name(name).rsplit('.', 1)[0] for name in names}
    names |= {safe_media_name(name) for name in names} | {yt_dlp.utils.sanitize_filename(name) for name in names}
    return {name.casefold() for name in names}


def creator_files(creator: dict, save_dir: str | os.PathLike, history: list[dict]) -> list[Path]:
    """Files downloaded from a creator that are still on disk, newest first."""
    names, site_folder = _folder_names(creator), SITES[creator['site']]
    folders = set()
    base = Path(save_dir) / site_folder
    if base.is_dir():
        folders.update(folder for folder in base.iterdir() if folder.is_dir() and folder.name.casefold() in names)
    for entry in history:  # Downloads saved to another folder.
        path = Path(str(entry.get('file_path') or ''))
        for parent in path.parents:
            if parent.name.casefold() in names and parent.parent.name == site_folder:
                folders.add(parent)
    dated = []
    for file in {file for folder in folders for file in _media_files(folder)}:
        try:
            dated.append((file.stat().st_mtime, file))
        except OSError:
            continue
    return [file for _, file in sorted(dated, reverse=True)]


def _thumbnails(site: str, files: list[Path]) -> list[dict]:
    """Newest pictures, one per post, so a carousel does not fill the whole card."""
    chosen, seen = [], set()
    for file in files:
        extension = file.suffix.lower()
        if extension in profile_download.AUDIO_EXTENSIONS:
            continue
        post = str(file.parent) if file.parent.parent.name == 'Carousels' else min(post_ids(site, path=str(file)), default=str(file))
        if post in seen:
            continue
        seen.add(post)
        shown, kind = file, 'image' if extension in support.IMAGE_EXTENSIONS else 'video'
        if kind == 'video':
            for frame in saved_work.helper_candidates(str(file), '_first_frame.png'):
                if os.path.isfile(frame):
                    shown, kind = Path(frame), 'image'
                    break
        chosen.append({'path': str(shown), 'type': kind})
        if len(chosen) == THUMBNAILS:
            break
    return chosen


def cards(save_dir: str | os.PathLike, history: list[dict]) -> list[dict]:
    rows = []
    for creator in _load():
        files = creator_files(creator, save_dir, history)
        picture = picture_path(creator['id'])
        rows.append({**creator, 'site_name': SITES[creator['site']], 'files': len(files),
                     'folder': str(files[0].parent) if files else None,
                     'picture': int(picture.stat().st_mtime) if picture.is_file() else None,
                     'thumbnails': _thumbnails(creator['site'], files)})
    return rows


# --- Profile pictures -------------------------------------------------------------------------

def _youtube_picture(creator: dict, browser) -> tuple[bytes, str]:
    cookie_patch, _ = support.cookie_options(browser)
    options: dict[str, Any] = {'quiet': True, 'no_warnings': True, 'skip_download': True,
                               'extract_flat': 'in_playlist', 'playlistend': 1, **cookie_patch}
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(creator['url'], download=False, process=False) or {}
    pictures = {picture.get('id'): picture.get('url') for picture in info.get('thumbnails') or []}
    # The remaining pictures of a channel are its wide banner.
    square = [picture['url'] for picture in info.get('thumbnails') or []
              if picture.get('url') and picture.get('width') and picture.get('width') == picture.get('height')]
    url = pictures.get('avatar_uncropped') or (square[-1] if square else None)
    if not url:
        raise CreatorError('YouTube did not give a profile picture.')
    return _read_picture(url), str(info.get('channel') or '')


def _read_picture(url: str) -> bytes:
    with requests.get(url, headers=support._HEADERS, timeout=20, stream=True) as response:
        response.raise_for_status()
        return response.raw.read(MAX_PICTURE_BYTES, decode_content=True)


def _instagram_picture(creator: dict, browser) -> tuple[bytes, str]:
    # Instagram refuses gallery-dl's own request for the picture, but its list of posts names it.
    listing = profile_download.list_collection(creator['url'], browser, limit=12)
    url = listing.get('avatar')
    learn_name(creator, listing.get('creator'))
    if not url:
        raise CreatorError('Instagram did not give a profile picture.')
    return _read_picture(url), ''


def _tiktok_picture(creator: dict, browser) -> tuple[bytes, str]:
    _, session_args = support.cookie_options(browser)
    with tempfile.TemporaryDirectory(prefix='mg-picture-') as folder:
        code, lines, _ = support._run_gallery_dl(
            support._gallery_dl('-D', folder, *session_args, creator['url'].rstrip('/') + '/avatar'), lambda message: None)
        files = [file for file in Path(folder).iterdir() if file.is_file() and file.stat().st_size <= MAX_PICTURE_BYTES]
        if files:
            return files[0].read_bytes(), ''
        if support.is_login_error(' '.join(lines[-20:])):
            raise support.LoginRequiredError(SITES[creator['site']])
        raise CreatorError(f'{SITES[creator["site"]]} did not give a profile picture (code {code}).')


_PICTURES = {'instagram': _instagram_picture, 'tiktok': _tiktok_picture, 'youtube': _youtube_picture}


def fetch_picture(creator_id: str, browser=None) -> dict:
    """Save the app's own copy of a profile picture. A picture that was saved before is only replaced by a new one."""
    creator = get(creator_id)
    data, name = _PICTURES[creator['site']](creator, browser)
    with Image.open(io.BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        side = min(PICTURE_SIZE, *image.size)
        picture = ImageOps.fit(image, (side, side))
    target = picture_path(creator_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        learn_name(creator, name)  # Fails if the creator was removed meanwhile.
        temporary = target.with_suffix('.tmp')
        picture.save(temporary, 'JPEG', quality=90)
        os.replace(temporary, target)
        return get(creator_id)


# --- New posts --------------------------------------------------------------------------------

def _feeds(creator: dict, browser) -> list[Callable[[int], list[dict]]]:
    """One listing function per tab of the profile; each returns that tab's posts, newest first."""
    url = creator['url'].rstrip('/')
    if creator['site'] == 'tiktok':
        return [lambda limit: profile_download.list_collection(url, browser, limit=limit)['items']]

    def read_tab(limit, tab):
        try:
            listing = profile_download.list_collection(f'{url}/{tab}', browser, limit=limit)
        except Exception as exc:
            if re.search(r'does not have a .* tab|No public videos were found|has no public posts', str(exc)):
                return []  # Not every profile uses every tab.
            raise
        learn_name(creator, listing.get('creator'))
        return listing['items']
    tabs = ('posts', 'reels') if creator['site'] == 'instagram' else ('videos', 'shorts', 'streams')
    return [lambda limit, tab=tab: read_tab(limit, tab) for tab in tabs]


def new_posts(creator_id: str, known: set[str], browser=None) -> list[str]:
    """Links of the creator's posts that were never downloaded, newest first."""
    creator = get(creator_id)
    site = creator['site']
    fresh: dict[str, str] = {}
    for feed in _feeds(creator, browser):
        posts: list[dict] = []
        for limit in LISTING_STEPS:
            posts = feed(limit)
            reached_known = any(post_ids(site, post['url']) & known for post in posts[-_TAIL:])
            # A listing can be a little shorter than asked for even when more posts follow.
            if reached_known or len(posts) < limit * .75:
                break
        for post in posts:
            ids = post_ids(site, post['url'])
            if ids and not ids & known:
                fresh.setdefault(min(ids), post['url'])
    update(creator_id, last_checked=time.time())
    return list(fresh.values())
