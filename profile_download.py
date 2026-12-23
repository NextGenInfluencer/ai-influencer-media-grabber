"""Whole Instagram and TikTok profiles, YouTube channels and playlists, expanded into single posts.

The downloader handles the returned posts one by one, so a large profile shows progress,
can be stopped between posts, and loses only the posts that fail.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import yt_dlp
from yt_dlp.extractor.instagram import _pk_to_id

import download_support as support
import playlist_music
from ig_gallery_dl import INSTAGRAM_POST_MARK, LISTED_MARK, TIKTOK_POST_MARK
from media_safety import MEDIA_EXTENSIONS, safe_media_name

PREVIEW_LIMIT = 48
INSTAGRAM_PREVIEW_LIMIT = 24  # two pages; Instagram limits accounts that read quickly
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
    return support.is_instagram_profile_url(url) or is_tiktok_profile_url(url) or is_youtube_collection_url(url)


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


def _instagram_kind(post: dict) -> str:
    if post.get('carousel_media'):
        return 'carousel'
    if post.get('media_type') != 2:
        return 'photo'
    return 'reel' if post.get('product_type') == 'clips' else 'video'


def _instagram_item(post: dict, username: str) -> dict:
    kind = _instagram_kind(post)
    slides = post.get('carousel_media') or [post]
    caption = ' '.join(((post.get('caption') or {}).get('text') or '').split())
    images = (post.get('image_versions2') or slides[0].get('image_versions2') or {}).get('candidates') or [{}]
    complete = all(slide.get('video_versions') or slide.get('video_dash_manifest') or slide.get('media_type') != 2
                   for slide in slides)
    return {
        'id': post['code'],
        'url': f"https://www.instagram.com/{'reel' if kind == 'reel' else 'p'}/{post['code']}/",
        'title': caption[:120] or f'Post by @{username}',
        'thumbnail': images[-1].get('url') or '',
        'type': 'video' if kind in {'reel', 'video'} else 'photo',
        'kind': kind,
        'count': len(slides),
        # Per slide: whether it is a video, and the names earlier versions may have saved it under.
        'slides': [(slide.get('media_type') == 2, {str(slide.get('pk')), _pk_to_id(slide['pk']) if slide.get('pk') else post['code']})
                   for slide in slides],
        'post': post if complete else None,
    }


def _list_instagram(url: str, browser, report: Callable[[dict], Any], limit: int | None, mode: str) -> dict:
    username = support.extract_instagram_username(url)
    tab = support.extract_instagram_profile_tab(url)
    if limit:
        tabs = ['reels' if tab == 'reels' else 'posts']
    else:
        # Reels can be hidden from the main grid, so the Reels tab is read as well.
        tabs = ['posts'] if 'photos' in (mode, tab) or tab == 'posts' else ['posts', 'reels']
    _, session_args = support.cookie_options(browser)
    items: dict[str, dict] = {}
    creator: dict = {}

    def progress(message):
        listed = re.search(LISTED_MARK + r'(\d+)', message['status'])
        if listed:
            report({'status': f'Listing @{username}: {listed[1]} {name} found...'})

    for name in tabs:
        command = support._gallery_dl('-o', 'extractor.instagram.list-only=true',
                                      '-o', 'extractor.instagram.sleep-request=' + ('2-4' if limit else '3-6'), *session_args)
        if limit:
            command.extend(['-o', f'extractor.instagram.list-limit={limit}'])
        code, lines, _ = support._run_gallery_dl([*command, f'https://www.instagram.com/{username}/{name}/'], progress)
        for line in lines:
            if line.startswith(INSTAGRAM_POST_MARK):
                post = json.loads(line[len(INSTAGRAM_POST_MARK):])
                user = post.get('user') or {}
                if user.get('username', '').lower() == username.lower() and len(user) > len(creator):
                    creator = user  # a post made with someone else may name them instead
                if post.get('code'):
                    items.setdefault(post['code'], _instagram_item(post, username))
        if code == 0:
            continue
        if items:
            report({'status': f'Instagram stopped listing @{username}; downloading the {len(items)} posts found so far'})
            continue
        if not support._uses_login_session(browser):
            raise support.LoginRequiredError()
        missing_login = support._missing_instagram_login(browser)
        if missing_login:
            raise missing_login
        raise RuntimeError(f'Instagram did not list any posts for @{username}. The account may be private or renamed, '
                           'or Instagram is limiting your account for a while. Try again later.')
    if not items:
        raise RuntimeError(f'@{username} has no public posts')
    return {'platform': 'instagram', 'username': username, 'title': f'Instagram Profile: @{username}', 'folder': None,
            'avatar': creator.get('profile_pic_url') or '', 'creator': creator.get('full_name') or username, 'items': list(items.values())}


def _list_youtube(url: str, browser, limit: int | None) -> dict:
    cookie_patch, _ = support.cookie_options(browser)
    options: dict[str, Any] = {'quiet': True, 'no_warnings': True, 'skip_download': True,
                               'extract_flat': 'in_playlist', **cookie_patch}
    if limit:
        options['playlistend'] = limit
    items: dict[str, dict] = {}
    unavailable = 0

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
                elif entry.get('title') in {'[Private video]', '[Deleted video]'}:
                    unavailable += 1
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
            'folder': name if is_playlist else None, 'total': info.get('playlist_count'), 'unavailable': unavailable,
            'items': listed[:limit] if limit else listed}


def list_collection(url: str, browser=None, report: Callable[[dict], Any] = lambda message: None,
                    limit: int | None = None, mode: str = 'all') -> dict:
    if support.is_instagram_profile_url(url):
        return _list_instagram(url, browser, report, limit, mode)
    if is_tiktok_profile_url(url):
        return _list_tiktok(url, browser, report, limit)
    return _list_youtube(url, browser, limit)


def _preview_limit(url: str) -> int:
    return INSTAGRAM_PREVIEW_LIMIT if support.is_instagram_profile_url(url) else PREVIEW_LIMIT


def preview_collection(url: str, browser=None) -> dict:
    """Recent posts in the shape the profile card and post picker expect."""
    listing = list_collection(url, browser, limit=_preview_limit(url))
    posts = [{key: item[key] for key in ('id', 'url', 'title', 'thumbnail', 'type', 'kind', 'count') if key in item}
             for item in listing['items']]
    tab = support.extract_instagram_profile_tab(url)
    playlist = {'is_playlist': True, 'total': listing.get('total') or len(posts),
                'folder_name': playlist_music.suggested_name(url, listing['folder'])} if listing['folder'] else {}
    return {
        **playlist,
        'is_profile': True,
        'platform': listing['platform'],
        'username': listing['username'],
        'title': listing['title'],
        'uploader': listing['username'],
        'creator': listing.get('creator') or listing['username'],  # names the folder of the downloads
        'thumbnail': listing.get('avatar') or next((post['thumbnail'] for post in posts if post['thumbnail']), ''),
        'duration': 0,
        'post_count': len(posts),
        'reel_count': sum(post['type'] == 'video' for post in posts),
        'default_mode': tab if tab in {'reels', 'photos'} else 'all',
        'posts': posts,
    }


# --- Expansion into download jobs -------------------------------------------------------------

def _is_saved(names: list[str], item_id: str) -> bool:
    # Files are named "<title>_<id>" (yt-dlp, plus an optional " (1)") or "<id>_<slide> <title>" (TikTok photos).
    return any(re.sub(r' \(\d+\)$', '', name).endswith('_' + item_id) or name.startswith(item_id + '_') or name == item_id
               for name in names)


def saved_media_names(folder: Path, audio_only: bool) -> list[str]:
    folder = Path(folder)
    if not folder.is_dir():
        return []
    wanted = AUDIO_EXTENSIONS if audio_only else set(MEDIA_EXTENSIONS) - AUDIO_EXTENSIONS
    return [file.stem for file in folder.rglob('*')
            if file.suffix.lower() in wanted and not file.stem.endswith('_first_frame')]


def _matches(item: dict, mode: str) -> bool:
    """Photos and videos also match the slides of that kind inside an Instagram carousel."""
    if mode == 'reels':
        return item.get('kind', 'reel' if item['type'] == 'video' else 'photo') == 'reel'
    if mode in {'photos', 'videos'}:
        kinds = {is_video for is_video, _ in item['slides']} if item.get('slides') else {item['type'] == 'video'}
        return (mode == 'videos') in kinds
    return True


def _item_saved(item: dict, names: list[str], only: str | None) -> bool:
    if not item.get('slides'):
        return _is_saved(names, item['id'])
    return all(any(_is_saved(names, name) for name in slide_names) for is_video, slide_names in item['slides']
               if only is None or only == ('video' if is_video else 'photo'))


def expand_collection(url: str, target_dir, browser, report, mode: str = 'all', selected_urls=None,
                      audio_only: bool = False, playlist_folder: str | None = None) -> tuple[list[dict], int]:
    """Return (jobs still to download, number of posts already in the library).

    A playlist goes into one folder inside ``target_dir``, named ``playlist_folder`` or like the playlist.
    """
    tab = support.extract_instagram_profile_tab(url)
    if mode == 'all' and tab in {'reels', 'photos'}:
        mode = tab
    chosen = [u for u in (selected_urls or []) if isinstance(u, str) and u.startswith(('http://', 'https://'))]
    listing = list_collection(url, browser, report, limit=_preview_limit(url) if chosen else None, mode=mode)
    items = listing['items']
    only = None
    if chosen:
        listed = {item['url']: item for item in items}
        items = [listed.get(u) or {'id': _path_parts(u)[-1], 'url': u, 'type': 'video'} for u in chosen]
    else:
        items = [item for item in items if _matches(item, mode)]
        only = {'photos': 'photo', 'videos': 'video'}.get(mode)
    if not items:
        raise RuntimeError(f'No matching posts were found for {listing["username"]}')
    if listing.get('unavailable'):
        report({'status': f"{listing['unavailable']} private or deleted video(s) left out"})
    common = {'slides': only, 'creator': listing.get('creator')}
    if not listing['folder']:
        names = saved_media_names(Path(target_dir), audio_only)
        jobs = [{'url': item['url'], 'folder': None, 'index': None, 'post': item.get('post'), **common}
                for item in items if not _item_saved(item, names, only)]
        return jobs, len(items) - len(jobs)

    folder = playlist_music.folder_name(playlist_folder or listing['folder'])
    if audio_only:
        # Look where this playlist went before too, also when it was called something else or saved by an older version.
        saved = playlist_music.saved_song_ids({str(Path(target_dir) / folder), *playlist_music.used_folders(url), str(
            Path(target_dir).parent / 'YouTube' / safe_media_name(listing['folder']))})
    else:
        names = saved_media_names(Path(target_dir), False)
        saved = {item['id'] for item in items if _is_saved(names, item['id'])}
    positions = {item['id']: number for number, item in enumerate(listing['items'], 1)}
    total = max(listing.get('total') or 0, len(listing['items']))
    jobs = [{'url': item['url'], 'folder': folder, 'index': positions.get(item['id'], number), 'total': total, 'playlist': url, **common}
            for number, item in enumerate(items, 1) if item['id'] not in saved]
    return jobs, len(items) - len(jobs)
