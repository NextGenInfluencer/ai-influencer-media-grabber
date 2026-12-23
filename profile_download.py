"""Whole TikTok profiles, YouTube channels and playlists, expanded into single posts.

The downloader handles the returned posts one by one, so a large profile shows progress,
can be stopped between posts, and loses only the posts that fail. Instagram profiles have
their own path in ``download_support``.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import yt_dlp

import download_support as support
from ig_gallery_dl import TIKTOK_POST_MARK
from media_safety import MEDIA_EXTENSIONS, safe_media_name

PREVIEW_LIMIT = 48
MAX_CONSECUTIVE_FAILURES = 10
AUDIO_EXTENSIONS = {'.mp3', '.m4a', '.wav', '.ogg', '.opus', '.flac'}

_YOUTUBE_HOSTS = ('youtube.com', 'youtube-nocookie.com')


def _path_parts(url: str) -> list[str]:
    return [part for part in urllib.parse.urlsplit(url.strip()).path.split('/') if part]


def tiktok_username(url: str) -> str | None:
    """Username from any ``tiktok.com/@user/...`` address."""
    if not support.host_matches(url, 'tiktok.com'):
        return None
    parts = _path_parts(url)
    return parts[0][1:] if parts and parts[0].startswith('@') and len(parts[0]) > 1 else None


def is_tiktok_profile_url(url: str) -> bool:
    return tiktok_username(url) is not None and len(_path_parts(url)) == 1


def is_youtube_collection_url(url: str) -> bool:
    """True for a channel (or one of its tabs) and for a playlist page."""
    if support.wants_playlist(url):
        return True
    if not support.host_matches(url, *_YOUTUBE_HOSTS):
        return False
    parts = _path_parts(url)
    if not parts:
        return False
    if parts[0].startswith('@'):
        return len(parts[0]) > 1 and parts[1:] != ['live']
    return len(parts) >= 2 and parts[0] in {'channel', 'c', 'user'} and parts[2:] != ['live']


def is_collection_url(url: str) -> bool:
    return is_tiktok_profile_url(url) or is_youtube_collection_url(url)


# --- Listing ----------------------------------------------------------------------------------

def _list_tiktok(url: str, browser, report: Callable[[dict], Any], limit: int | None) -> dict:
    username = tiktok_username(url) or ''
    _, session_args = support.cookie_options(browser)
    command = support._gallery_dl('-o', 'extractor.tiktok.list-only=true', *session_args)
    if limit:
        command.extend(['-o', f'extractor.tiktok.tiktok-range=1-{limit}'])
    command.append(f'https://www.tiktok.com/@{username}/posts')

    def progress(message):
        page = re.search(r'\((\d+) items\)', message['status'])
        if page:
            report({'status': f'Listing @{username}: {page[1]} posts found...'})

    code, lines, _ = support._run_gallery_dl(command, progress)
    posts: dict[str, dict] = {}
    for line in lines:
        if not line.startswith(TIKTOK_POST_MARK):
            continue
        post = json.loads(line[len(TIKTOK_POST_MARK):])
        posts.setdefault(post['id'], {
            'id': post['id'],
            'url': f'https://www.tiktok.com/@{username}/{post["type"]}/{post["id"]}',
            'title': ' '.join(post['title'].split())[:120] or f'Post by @{username}',
            'thumbnail': post['thumbnail'],
            'type': post['type'],
        })
    if not posts:
        log = ' '.join(lines[-5:])[-300:]
        if code != 0 or 'error' in log.lower():
            raise RuntimeError(f'TikTok did not list any posts for @{username}. The account may be private, '
                               'renamed or temporarily blocked by TikTok. Try again later.')
        raise RuntimeError(f'@{username} has no public posts')
    items = list(posts.values())
    return {'platform': 'tiktok', 'username': username, 'title': f'TikTok Profile: @{username}',
            'folder': None, 'items': items[:limit] if limit else items}


def _list_youtube(url: str, browser, limit: int | None) -> dict:
    cookie_patch, _ = support.cookie_options(browser)
    options: dict[str, Any] = {'quiet': True, 'no_warnings': True, 'skip_download': True,
                               'extract_flat': 'in_playlist', **cookie_patch}
    if limit:
        options['playlistend'] = limit
    items: dict[str, dict] = {}

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False) or {}
        # A channel's home page lists its tabs (Videos, Shorts, Live) instead of videos.
        pending = [info]
        while pending:
            page = pending.pop(0)
            for entry in page.get('entries') or []:
                support.subprocess.check_cancelled()
                if not isinstance(entry, dict):
                    continue
                if entry.get('entries') is not None:
                    pending.append(entry)
                elif entry.get('ie_key') == 'YoutubeTab':
                    pending.append(ydl.extract_info(entry['url'], download=False) or {})
                elif entry.get('id'):
                    thumbnails = entry.get('thumbnails') or [{}]
                    items.setdefault(entry['id'], {
                        'id': entry['id'],
                        'url': entry.get('url') or f'https://www.youtube.com/watch?v={entry["id"]}',
                        'title': entry.get('title') or 'YouTube video',
                        'thumbnail': thumbnails[-1].get('url') or '',
                        'type': 'video',
                    })
    if not items:
        raise RuntimeError('No public videos were found on this YouTube page')
    is_playlist = support.wants_playlist(url)
    name = info.get('title') if is_playlist else (info.get('channel') or info.get('uploader') or info.get('title'))
    name = name or 'YouTube'
    listed = list(items.values())
    return {'platform': 'youtube', 'username': name,
            'title': f'YouTube {"Playlist" if is_playlist else "Channel"}: {name}',
            'folder': name if is_playlist else None, 'items': listed[:limit] if limit else listed}


def list_collection(url: str, browser=None, report: Callable[[dict], Any] = lambda message: None,
                    limit: int | None = None) -> dict:
    if is_tiktok_profile_url(url):
        return _list_tiktok(url, browser, report, limit)
    return _list_youtube(url, browser, limit)


def preview_collection(url: str, browser=None) -> dict:
    """Recent posts in the shape the profile card and post picker expect."""
    listing = list_collection(url, browser, limit=PREVIEW_LIMIT)
    posts = listing['items']
    return {
        'is_profile': True,
        'platform': listing['platform'],
        'username': listing['username'],
        'title': listing['title'],
        'uploader': listing['username'],
        'thumbnail': next((post['thumbnail'] for post in posts if post['thumbnail']), ''),
        'duration': 0,
        'post_count': len(posts),
        'reel_count': sum(post['type'] == 'video' for post in posts),
        'default_mode': 'all',
        'posts': posts,
    }


# --- Expansion into download jobs -------------------------------------------------------------

def _is_saved(names: list[str], item_id: str) -> bool:
    # Files are named "<title>_<id>" (yt-dlp, plus an optional " (1)") or "<id>_<slide> <title>" (TikTok photos).
    return any(re.sub(r' \(\d+\)$', '', name).endswith('_' + item_id) or name.startswith(item_id + '_')
               for name in names)


def saved_media_names(folder: Path, audio_only: bool) -> list[str]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    wanted = AUDIO_EXTENSIONS if audio_only else set(MEDIA_EXTENSIONS) - AUDIO_EXTENSIONS
    return [file.stem for file in folder.rglob('*')
            if file.suffix.lower() in wanted and not file.stem.endswith('_first_frame')]


def expand_collection(url: str, target_dir, browser, report, mode: str = 'all', selected_urls=None,
                      audio_only: bool = False) -> tuple[list[dict], int]:
    """Return (jobs still to download, number of posts already in the library)."""
    listing = list_collection(url, browser, report)
    items = listing['items']
    chosen = {u for u in (selected_urls or []) if isinstance(u, str)}
    if chosen:
        items = [item for item in items if item['url'] in chosen]
    elif mode == 'photos':
        items = [item for item in items if item['type'] == 'photo']
    elif mode in {'videos', 'reels'}:
        items = [item for item in items if item['type'] == 'video']
    if not items:
        raise RuntimeError(f'No matching posts were found for {listing["username"]}')
    names = saved_media_names(Path(target_dir), audio_only)
    folder = safe_media_name(listing['folder']) if listing['folder'] else None
    jobs = [{'url': item['url'], 'folder': folder, 'index': index if folder else None}
            for index, item in enumerate(items, 1) if not _is_saved(names, item['id'])]
    return jobs, len(items) - len(jobs)
