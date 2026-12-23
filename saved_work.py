"""Where the app saves things: one place for work made in the app, readable names, no clutter.

Layout of the media folder (``Documents/Media Grabber`` unless overridden)::

    Instagram/<creator>/clip.mp4            downloads, one folder per site and creator
    Instagram/<creator>/Reels/              Instagram posts are sorted by type: Reels, Photos and
    Instagram/<creator>/Carousels/<post>/   Carousels, with one folder for each carousel
    Instagram/<creator>/Details/clip.url    helper files of a download (link, song, caption, first frame)
    Exports/Captions Studio/My video.mp4    finished Captions Studio videos
    Exports/Media Tools/clip (edited).mp4   Media Tools results
    Exports/Cleaned files/photo.jpg         Metadata Cleaner results
    Exports/Frames/clip.png                 stills grabbed from a video
    Exports/Originals before cleaning/      untouched copies of downloads that were cleaned in place

Files saved by earlier versions stay where they are and are still recognised.
"""
import os
from pathlib import Path
import shutil
import threading

from media_safety import MEDIA_EXTENSIONS, safe_media_name
from storage_utils import replace_with_retry

EXPORTS = 'Exports'
DETAILS = 'Details'
EXPORT_FOLDERS = {
    'captions': 'Captions Studio',
    'tools': 'Media Tools',
    'cleaned': 'Cleaned files',
    'frames': 'Frames',
}
# Folders used for the same purpose by the old 5.x versions.
LEGACY_EXPORT_FOLDERS = {'Conversions': 'tools', 'AI Cleaned': 'cleaned', 'References': 'frames'}
ORIGINALS = 'Originals before cleaning'
# Results of tools that were removed; the files stay and still belong to the user's own work.
REMOVED_TOOL_FOLDERS = frozenset({'AI Studio', 'Characters', 'Driving References', 'Motion Outputs',
                                  'Storyboard Images', 'Storyboard Videos'})
PROJECTS = 'Caption Projects'
STOCK = 'Stock Media'
POST_TYPES = {'Reels': 'reel', 'Photos': 'photo', 'Carousels': 'carousel'}
# App data that is never the user's media.
INTERNAL_FOLDERS = frozenset({'cookies', 'models', 'engines', 'cache', 'creators', 'Fonts'})

_MAX_STEM = 100
_name_lock = threading.Lock()


def export_dir(save_dir, kind):
    """Folder for one kind of export, created on demand."""
    folder = os.path.join(save_dir, EXPORTS, EXPORT_FOLDERS[kind])
    os.makedirs(folder, exist_ok=True)
    return folder


def readable_stem(name, fallback='Untitled'):
    """A file-name stem a person can read, from a project name or an uploaded file name."""
    name = ' '.join(str(name or '').replace('/', '-').replace('\\', '-').split())
    base, extension = os.path.splitext(name)
    if extension.lower() in MEDIA_EXTENSIONS:
        name = base
    if not name:
        return fallback
    if not name.strip(' .'):
        return fallback
    # The dummy suffix keeps dots inside the name ("Vol. 2") from being taken for an extension.
    stem = os.path.splitext(safe_media_name(name[:_MAX_STEM] + '.x'))[0].strip(' .')
    return stem or fallback


def _reserve(folder, stem, extension):
    """Create an empty file under the first free name: ``stem``, ``stem (2)``, ``stem (3)``..."""
    os.makedirs(folder, exist_ok=True)
    with _name_lock:
        number = 1
        while True:
            name = f'{stem}{extension}' if number == 1 else f'{stem} ({number}){extension}'
            path = os.path.join(folder, name)
            try:
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return path
            except FileExistsError:
                number += 1


def move_into(source, folder, stem, extension):
    """Move a finished file into ``folder`` without ever replacing an existing file."""
    target = _reserve(folder, stem, extension)
    try:
        try:
            replace_with_retry(source, target)
        except OSError:  # Another drive.
            shutil.copy2(source, target)
            os.remove(source)
    except BaseException:
        _discard_empty(target)
        raise
    return target


def place_copy(source, folder, stem, extension, *, link=True):
    """Give a finished file a second, findable home.

    A hard link is used where the disk supports it, so the video is not stored twice. Pass
    ``link=False`` when the source will be edited afterwards and the copy must stay untouched.
    """
    target = _reserve(folder, stem, extension)
    temporary = target + '.tmp'
    try:
        try:
            if not link:
                raise OSError('A separate copy was requested')
            os.link(source, temporary)
        except OSError:
            shutil.copy2(source, temporary)
        replace_with_retry(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        _discard_empty(target)
        raise
    return target


def _discard_empty(path):
    try:
        if os.path.getsize(path) == 0:
            os.remove(path)
    except OSError:
        pass


def details_path(media_path, suffix):
    """Path of a helper file (``_song.txt``, ``.url``...) that belongs to a download."""
    folder, name = os.path.split(media_path)
    details = os.path.join(folder, DETAILS)
    os.makedirs(details, exist_ok=True)
    return os.path.join(details, os.path.splitext(name)[0] + suffix)


def helper_candidates(media_path, suffix):
    """Places a helper file can be: the Details folder, or beside the media (earlier versions)."""
    folder, name = os.path.split(media_path)
    helper = os.path.splitext(name)[0] + suffix
    if os.path.basename(folder) == DETAILS:
        return [os.path.join(folder, helper), os.path.join(os.path.dirname(folder), helper)]
    return [os.path.join(folder, DETAILS, helper), os.path.join(folder, helper)]


def post_type(relative_path):
    """``(type, group)`` of an Instagram download from its folder, e.g. ``creator/Carousels/<post>/01.jpg``.

    ``group`` names the carousel a slide belongs to. Both are ``None`` for files saved before sorting.
    """
    folders = relative_path.replace('\\', '/').split('/')[1:-1]
    kind = POST_TYPES.get(folders[0]) if folders else None
    if kind == 'carousel' and len(folders) > 1 and folders[1] != DETAILS:
        return kind, '/'.join(relative_path.replace('\\', '/').split('/')[:3])
    return kind, None


def is_first_frame(name):
    return os.path.splitext(name)[0].endswith('_first_frame')


def classify(folder, relative_path):
    """``(category, place)`` of a library file.

    ``category`` is ``download``, ``export``, ``stock`` or ``frame`` (the automatic first frame of a
    download). ``place`` is the site for a download and the tool for an export.
    ``None`` means the file is part of the app's own working data and is not shown.
    """
    parts = relative_path.replace('\\', '/').split('/')
    name = parts[-1]
    if folder == PROJECTS:
        # Everything in a project folder is working data except its finished videos.
        return ('export', EXPORT_FOLDERS['captions']) if name.startswith('captioned_') else None
    if folder == EXPORTS:
        return 'export', parts[0] if len(parts) > 1 else EXPORTS
    if folder == 'AI Cleaned' and len(parts) > 1 and (
            parts[0] == 'Original Backups' or (parts[0].startswith('Uploaded_') and len(parts) == 2)):
        return 'export', ORIGINALS  # Kept by earlier versions; these were never cleaned.
    if folder in LEGACY_EXPORT_FOLDERS:
        return 'export', EXPORT_FOLDERS[LEGACY_EXPORT_FOLDERS[folder]]
    if folder in REMOVED_TOOL_FOLDERS:
        return 'export', folder
    if folder == STOCK:
        return 'stock', STOCK
    if is_first_frame(name):
        return 'frame', folder
    return 'download', folder
