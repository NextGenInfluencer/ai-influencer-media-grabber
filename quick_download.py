"""Download the link on the clipboard from the icon by the clock, without opening the app."""
import re
import urllib.parse

from download_support import host_matches, is_instagram_url
from profile_download import is_collection_url

MANY = 10  # more videos behind one link than this is a collection

# Same as an untouched Download screen (templates/index.html).
DEFAULT_OPTIONS = {'quality': 'max', 'forceH264': False, 'extractFrame': True, 'aiBypass': False, 'identifySong': True,
                   'transcribeAudio': False, 'burn_subtitles': False, 'export_subtitles': False}


def sort_link(text):
    """``('single' | 'collection', link)`` for exactly one web link, else ``(None, '')``."""
    link = (text or '').strip()
    if not link or len(link) > 2048 or re.search(r'\s', link):
        return None, ''
    try:
        parts = urllib.parse.urlsplit(link)
        host = parts.hostname or ''
    except ValueError:
        return None, ''
    if parts.scheme.lower() not in ('http', 'https') or parts.username or parts.password \
            or not re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z][a-z0-9-]+', host):
        return None, ''
    return ('collection' if is_collection_url(link) else 'single'), link


def is_one_post(link):
    """The address itself shows a single post; anything else is looked up before downloading."""
    if is_instagram_url(link):
        return True
    parts = urllib.parse.urlsplit(link)
    if host_matches(link, 'youtu.be'):
        return True
    if host_matches(link, 'youtube.com', 'youtube-nocookie.com'):
        return bool(re.match(r'/(watch|shorts/|live/|embed/)', parts.path))
    return host_matches(link, 'tiktok.com') and bool(re.search(r'/(video|photo)/\d+', parts.path))


def has_many(info):
    """yt-dlp found a whole list (profile, album, channel) behind the link."""
    entries = info.get('entries') if isinstance(info, dict) else None
    if not entries:
        return False
    for number, _ in enumerate(entries, 1):
        if number > MANY:
            return True
    return False


def result_message(result):
    """``(title, text)`` of the notification for the last message of a download."""
    error = str(result.get('error') or '')
    if error:
        if 'cancelled by user' in error.lower():
            return 'Download stopped', 'It was stopped before it finished.'
        reason = re.sub(r'^Finished with \d+ failed item\(s\):\s*', '', error)
        reason = re.sub(r'^(ERROR:\s*)?(\[[^\]]+\]\s*)?', '', reason).strip()
        return 'Download failed', (reason[:197] + '...' if len(reason) > 200 else reason) or 'Open the app to see why.'
    saved = int(result.get('saved_count') or 0)
    if saved:
        return 'Download finished', f'Saved {saved} file{"" if saved == 1 else "s"}.'
    if result.get('already_saved'):
        return 'Already downloaded', 'You already have this one in your library.'
    return 'Download finished', 'Nothing new was saved.'
