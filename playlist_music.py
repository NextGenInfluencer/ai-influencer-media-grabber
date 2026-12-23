"""Playlists: the folder each one is saved in, and title, artist and cover art for songs."""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import threading
from typing import Any, Iterable
import urllib.parse

from mutagen import MutagenError
from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TIT2, TPE1, TRCK, TXXX, WOAS
from PIL import Image, ImageOps
import requests

import download_support as support

MUSIC = 'Music'
COVER_SIZE = 800
MAX_COVER_BYTES = 10 * 1024 * 1024
SOURCE_ID = 'media-grabber-id'
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'{port}{n}' for port in ('COM', 'LPT') for n in range(1, 10))}
_PERSONAL_LISTS = {'WL', 'LL', 'LM'}
# "(Official Music Video)" and the like describe the upload, not the song.
_UPLOAD_NOTE = re.compile(
    r'\s*[(\[](?:official\s*)?(?:music\s*|lyrics?\s*)?(?:video|audio|visuali[sz]er|lyrics?|m/?v)(?:\s*(?:hd|hq|4k))?[)\]]\s*$', re.I)
_lock = threading.RLock()


# --- Folders ----------------------------------------------------------------------------------

def folder_name(name: Any, fallback: str = 'Playlist') -> str:
    """A name Windows accepts for one folder, as close as possible to what was typed."""
    text = re.sub(r'[\\/|]+', '-', str(name or ''))
    text = ''.join(char for char in text if char not in '<>:"?*' and ord(char) >= 32)
    text = ' '.join(text.split())[:100].strip(' .')
    if not text or text.split('.')[0].upper() in _RESERVED:
        return fallback
    return text


def playlist_id(url: str) -> str | None:
    if not support.host_matches(url, 'youtube.com', 'youtu.be', 'youtube-nocookie.com'):
        return None
    return (urllib.parse.parse_qs(urllib.parse.urlsplit(url.strip()).query).get('list') or [None])[0]


def whole_playlist_url(url: str) -> str | None:
    """The playlist a link to one of its videos came from. Mixes never end and personal lists need a login."""
    found = playlist_id(url)
    if not found or support.wants_playlist(url) or found.startswith('RD') or found in _PERSONAL_LISTS:
        return None
    return 'https://www.youtube.com/playlist?list=' + urllib.parse.quote(found)


def _state_file() -> Path:
    return support.data_dir() / 'playlists.json'


def _load() -> dict:
    return support.read_json_with_recovery(_state_file(), dict, lambda data: isinstance(data, dict))


def used_folders(url: str) -> list[str]:
    """Folders this playlist was saved in before, newest first."""
    with _lock:
        saved = _load().get(playlist_id(url) or '')
    return [path for path in saved if isinstance(path, str)] if isinstance(saved, list) else []


def remember_folder(url: str, folder: str | os.PathLike) -> None:
    found, folder = playlist_id(url), os.path.abspath(folder)
    if not found:
        return
    with _lock:
        data = _load()
        data[found] = [folder, *(path for path in used_folders(url) if os.path.normcase(path) != os.path.normcase(folder))][:20]
        support.write_json_with_backup(_state_file(), data, lambda value: isinstance(value, dict))


def suggested_name(url: str, title: str) -> str:
    """The name chosen last time, or the playlist's own."""
    before = used_folders(url)
    return os.path.basename(before[0]) if before else folder_name(title)


# --- Songs ------------------------------------------------------------------------------------

def saved_song_ids(folders: Iterable[str | os.PathLike]) -> set[str]:
    """Video ids of the MP3s in these folders, from their tags, or from names like "Title_<id>"."""
    ids = set()
    for folder in folders:
        for file in Path(folder).glob('*.mp3') if Path(folder).is_dir() else []:
            try:
                ids.update(text for frame in ID3(file).getall('TXXX:' + SOURCE_ID) for text in frame.text)
            except (MutagenError, OSError):
                pass
            named = re.search(r'_([\w-]{11})(?: \(\d+\))?$', file.stem)
            if named:
                ids.add(named[1])
    return ids


def song_details(info: dict) -> tuple[str, str]:
    """(title, artist) from YouTube Music's own fields, an "Artist - Title" name, or the channel."""
    channel = re.sub(r'\s+-\s+Topic$', '', str(info.get('channel') or info.get('uploader') or '')).strip()
    artists = info.get('artists') or ([info['artist']] if info.get('artist') else [])
    if info.get('track'):
        return str(info['track']), ', '.join(map(str, artists)) or channel
    title = str(info.get('title') or '').strip()
    title = _UPLOAD_NOTE.sub('', title) or title
    artist, dash, song = title.partition(' - ')
    if dash and artist.strip() and song.strip():
        return song.strip(), artist.strip()
    return title, ', '.join(map(str, artists)) or channel


def _cover(url: str) -> bytes | None:
    """The thumbnail as a square JPEG. Album art sits in the middle of YouTube's wide pictures."""
    if not str(url or '').startswith('https://'):
        return None
    response = requests.get(url, timeout=15, stream=True)
    response.raise_for_status()
    with Image.open(io.BytesIO(response.raw.read(MAX_COVER_BYTES, decode_content=True))) as image:
        side = min(*image.size, COVER_SIZE)
        output = io.BytesIO()
        ImageOps.fit(image.convert('RGB'), (side, side)).save(output, 'JPEG', quality=90)
    return output.getvalue()


def tag_song(path: str | os.PathLike, info: dict, album: str | None = None, track: int | None = None,
             total: int | None = None) -> None:
    """Write title, artist, cover art and, for a playlist, album and track number into an MP3."""
    title, artist = song_details(info)
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    frames = [TIT2(encoding=3, text=title)]
    if artist:
        frames.append(TPE1(encoding=3, text=artist))
    if album or info.get('album'):
        frames.append(TALB(encoding=3, text=album or str(info['album'])))
    if track:
        frames.append(TRCK(encoding=3, text=f'{track}/{total}' if total else str(track)))
    if info.get('id'):
        frames.append(TXXX(encoding=3, desc=SOURCE_ID, text=str(info['id'])))
    if info.get('webpage_url'):
        frames.append(WOAS(url=str(info['webpage_url'])))
    for frame in frames:
        tags.setall(frame.HashKey, [frame])
    try:
        cover = _cover(info.get('thumbnail') or '')
    except (requests.RequestException, OSError, ValueError):
        cover = None  # a song without a picture is still a good download
    if cover:
        tags.setall('APIC', [APIC(encoding=3, mime='image/jpeg', type=3, desc='Cover', data=cover)])
    tags.save(path, v2_version=3)  # Windows Explorer and older players do not read version 2.4
