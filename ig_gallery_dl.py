"""Resilient gallery-dl runner wrapper for Instagram profile Reels & extensionless video CDN URLs."""
from __future__ import annotations

import json
import sys

_LOGIN_ERROR_MARKERS = (
    'redirect to login',
    'accounts/login',
    'login_required',
    'login required',
    'checkpoint_required',
    'not logged in',
    '401 unauthorized',
)

_PATCHED = False
TIKTOK_POST_MARK = 'MGPOST '
INSTAGRAM_POST_MARK = 'MGMEDIA '
LISTED_MARK = 'MGLISTED '
INSTAGRAM_FIELDS = ('code', 'pk', 'title', 'media_type', 'product_type', 'taken_at', 'image_versions2', 'video_versions',
                    'video_dash_manifest', 'video_codec', 'has_audio', 'video_duration')


def _is_login_exception(exc: BaseException) -> bool:
    text = str(exc or '').lower()
    return any(marker in text for marker in _LOGIN_ERROR_MARKERS)


def patch_gallery_dl_instagram() -> None:
    """Patch gallery-dl's Instagram extractors idempotently for GraphQL Reels and .mp4 extensions."""
    global _PATCHED
    if _PATCHED:
        return

    from gallery_dl.extractor.common import Message
    from gallery_dl.extractor.instagram import InstagramExtractor, InstagramReelsExtractor

    orig_items = InstagramExtractor.items

    def _patched_items(self):
        for msg, url, kwdict in orig_items(self):
            if (
                msg == Message.Url
                and isinstance(kwdict, dict)
                and (kwdict.get('video_url') or str(url).startswith('ytdl:'))
                and not kwdict.get('extension')
            ):
                kwdict['extension'] = 'mp4'
            yield msg, url, kwdict

    def _patched_reels_posts(self):
        for entry in self.api.user_reels(self.item):
            media = entry.get('media') if isinstance(entry, dict) else None
            if not isinstance(media, dict):
                continue
            if media.get('video_versions') or media.get('video_dash_manifest'):
                normalized = dict(media)
                normalized.setdefault('caption', None)
                if not normalized.get('user'):
                    normalized['user'] = self._user or {}
                normalized.setdefault('product_type', 'clips')
                yield normalized
                continue
            code = media.get('code')
            if not code:
                continue
            try:
                yield from self.api.media(code)
            except Exception as exc:
                if _is_login_exception(exc):
                    raise
                self.log.warning('Skipping media info lookup for reel %s: %s', code, exc)

    InstagramExtractor.items = _patched_items
    InstagramReelsExtractor.posts = _patched_reels_posts
    _PATCHED = True


def _instagram_post(media: dict) -> dict:
    """The parts of a post needed to show it and to save every slide without another request."""
    post = {key: media[key] for key in INSTAGRAM_FIELDS if media.get(key) is not None}
    user = media.get('user') or {}
    post['user'] = {key: user[key] for key in ('pk', 'username', 'full_name', 'profile_pic_url') if user.get(key)}
    if isinstance(media.get('caption'), dict):
        post['caption'] = {'text': media['caption'].get('text') or ''}
    if media.get('carousel_media'):
        post['carousel_media'] = [
            {key: slide[key] for key in INSTAGRAM_FIELDS if slide.get(key) is not None} for slide in media['carousel_media']]
    return post


def patch_gallery_dl_instagram_listing() -> None:
    """Add ``extractor.instagram.list-only``: print a profile's posts instead of downloading them.

    The Posts tab already describes every slide in full. The Reels tab only names its reels, and
    looking each one up takes about nine seconds, so that is left to the reels Posts did not show.
    """
    from gallery_dl.extractor.instagram import InstagramAPI, InstagramPostsExtractor, InstagramReelsExtractor

    original_user = InstagramAPI.user

    def _user(self, handle, *args, **kwargs):
        user = original_user(self, handle, *args, **kwargs)
        # gallery-dl remembers accounts by id, so a renamed account would be requested under its old name.
        if not handle.startswith('id:') and user.get('username') != handle:
            user['username'] = handle
        return user

    def _listing(original_items, feed):
        def _items(self):
            if not self.config('list-only'):
                return original_items(self)
            limit = int(self.config('list-limit') or 0)
            for count, entry in enumerate(getattr(self.api, feed)(self.item), 1):
                print(INSTAGRAM_POST_MARK + json.dumps(_instagram_post(entry.get('media') or entry)), flush=True)
                if count % 12 == 0:
                    print(LISTED_MARK + str(count), flush=True)
                if count == limit:
                    break
            return iter(())
        return _items

    InstagramAPI.user = _user
    InstagramPostsExtractor.items = _listing(InstagramPostsExtractor.items, 'user_feed')
    InstagramReelsExtractor.items = _listing(InstagramReelsExtractor.items, 'user_reels')


def patch_gallery_dl_tiktok() -> None:
    """Add ``extractor.tiktok.list-only``: print a profile's posts without opening each one.

    gallery-dl normally requests every post's own page, about half a second each, although
    the profile listing already holds what the downloader needs.
    """
    from gallery_dl.extractor.tiktok import TiktokPostsExtractor

    original_items = TiktokPostsExtractor.items

    def _items(self):
        if not self.config('list-only'):
            return original_items(self)
        posts = self.posts()
        details = posts if isinstance(posts, dict) else {}
        for url in posts:
            item = details.get(url) or {}
            print(TIKTOK_POST_MARK + json.dumps({
                'id': url.rstrip('/').rsplit('/', 1)[-1],
                'type': 'photo' if 'imagePost' in item else 'video',
                'title': item.get('desc') or '',
                'thumbnail': (item.get('video') or {}).get('cover') or '',
            }), flush=True)
        return iter(())

    TiktokPostsExtractor.items = _items


def main() -> int:
    import gallery_dl

    patch_gallery_dl_instagram()
    patch_gallery_dl_instagram_listing()
    patch_gallery_dl_tiktok()
    return int(gallery_dl.main() or 0)


if __name__ == '__main__':
    sys.exit(main())
