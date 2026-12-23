"""Whole TikTok profiles, YouTube channels and playlists (no network)."""
import tests._isolation
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import download_support as ds
import profile_download as pd
from ig_gallery_dl import TIKTOK_POST_MARK


def tiktok_line(post_id, kind='video', title='Clip'):
    return TIKTOK_POST_MARK + json.dumps({'id': post_id, 'type': kind, 'title': title, 'thumbnail': 'https://cdn/c.jpg'})


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=tests._isolation.DATA_ROOT)
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)


class UrlTests(unittest.TestCase):
    def test_collections_are_told_apart_from_single_posts(self):
        for url in ('https://www.tiktok.com/@creator', 'https://www.tiktok.com/@creator/?lang=en',
                    'https://www.youtube.com/@creator', 'https://www.youtube.com/@creator/shorts',
                    'https://youtube.com/channel/UC123/videos', 'https://www.youtube.com/playlist?list=PL1'):
            self.assertTrue(pd.is_collection_url(url), url)
        for url in ('https://www.tiktok.com/@creator/video/123', 'https://www.tiktok.com/@creator/photo/123',
                    'https://vm.tiktok.com/ZN8abc/', 'https://www.tiktok.com/', 'https://www.youtube.com/',
                    'https://www.youtube.com/shorts/abc', 'https://www.youtube.com/watch?v=a&list=PL1',
                    'https://youtu.be/abc', 'https://www.youtube.com/@creator/live',
                    'https://www.instagram.com/creator/', 'https://example.com/@creator'):
            self.assertFalse(pd.is_collection_url(url), url)


class ListingTests(TempDirTestCase):
    def test_tiktok_listing(self):
        lines = ['[tiktok][info] page 2 (15 items)', tiktok_line('11', title='Two\nlines "quoted"'),
                 tiktok_line('12', 'photo', ''), tiktok_line('11')]
        reports = []

        def run(command, report):
            self.assertIn('extractor.tiktok.tiktok-range=1-48', command)
            for line in lines:
                report({'status': 'gallery-dl: ' + line})
            return 0, lines, 0

        with patch.object(ds, '_run_gallery_dl', side_effect=run):
            listing = pd.list_collection('https://www.tiktok.com/@creator', report=reports.append, limit=48)
        self.assertEqual([item['url'] for item in listing['items']],
                         ['https://www.tiktok.com/@creator/video/11', 'https://www.tiktok.com/@creator/photo/12'])
        self.assertEqual([item['title'] for item in listing['items']], ['Two lines "quoted"', 'Post by @creator'])
        self.assertEqual(reports, [{'status': 'Listing @creator: 15 posts found...'}])

    def test_empty_tiktok_listing_is_an_error(self):
        for code, lines, expected in ((4, ['[tiktok][error] blocked'], 'did not list any posts'), (0, [], 'no public posts')):
            with patch.object(ds, '_run_gallery_dl', return_value=(code, lines, 0)):
                with self.assertRaisesRegex(RuntimeError, expected):
                    pd.list_collection('https://www.tiktok.com/@creator')

    def test_youtube_channel_home_follows_its_tabs(self):
        pages = {
            'https://www.youtube.com/@creator': {'channel': 'Creator', 'entries': [
                {'ie_key': 'YoutubeTab', 'url': 'tab:videos'}, {'ie_key': 'YoutubeTab', 'url': 'tab:shorts'}]},
            'tab:videos': {'entries': [{'id': 'a', 'url': 'https://www.youtube.com/watch?v=a', 'title': 'A'}]},
            'tab:shorts': {'entries': [{'id': 'b', 'url': 'https://www.youtube.com/shorts/b'}, {'id': 'a'}, None]},
        }

        class FakeYDL:
            def __init__(self, params):
                self.params = params
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                return pages[url]

        with patch.object(pd.yt_dlp, 'YoutubeDL', FakeYDL):
            preview = pd.preview_collection('https://www.youtube.com/@creator')
        self.assertEqual([post['id'] for post in preview['posts']], ['a', 'b'])
        self.assertTrue(preview['is_profile'])
        self.assertEqual((preview['platform'], preview['username']), ('youtube', 'Creator'))


class ExpansionTests(TempDirTestCase):
    def listing(self, folder=None):
        return {'username': 'creator', 'folder': folder, 'items': [
            {'id': '11', 'url': 'u/11', 'type': 'video'}, {'id': '12', 'url': 'u/12', 'type': 'photo'},
            {'id': '13', 'url': 'u/13', 'type': 'video'}]}

    def expand(self, folder=None, **options):
        with patch.object(pd, 'list_collection', return_value=self.listing(folder)):
            jobs, saved = pd.expand_collection('url', self.tmp, None, None, **options)
        return [job['url'] for job in jobs], saved

    def test_modes_and_selection(self):
        self.assertEqual(self.expand(), (['u/11', 'u/12', 'u/13'], 0))
        self.assertEqual(self.expand(mode='photos'), (['u/12'], 0))
        self.assertEqual(self.expand(mode='videos'), (['u/11', 'u/13'], 0))
        self.assertEqual(self.expand(mode='selected', selected_urls=['u/13']), (['u/13'], 0))

    def test_saved_posts_are_skipped_but_leftovers_are_not(self):
        for name in ('Clip_11.mp4', '12_01 Photo [x].jpg', 'Clip_13.mp4.part', 'Clip_13_first_frame.png', 'Other_113.mp4'):
            (self.tmp / name).write_bytes(b'x')
        self.assertEqual(self.expand(), (['u/13'], 2))
        self.assertEqual(self.expand(audio_only=True), (['u/11', 'u/12', 'u/13'], 0))

    def test_playlists_keep_their_folder_and_order(self):
        with patch.object(pd, 'list_collection', return_value=self.listing('My: List')):
            jobs, _ = pd.expand_collection('url', self.tmp, None, None)
        self.assertEqual([(job['folder'], job['index']) for job in jobs], [('My List', 1), ('My List', 2), ('My List', 3)])


class RouteTests(TempDirTestCase):
    @classmethod
    def setUpClass(cls):
        import app_local
        cls.app_module = app_local
        cls.client = app_local.app.test_client()
        cls.client.get('/')
        with cls.client.session_transaction() as session:
            cls.headers = {'X-Media-Token': session['api_token']}

    def download(self, broken=(), count=3, saved=0):
        tmp, calls = self.tmp, []

        class FakeYDL:
            def __init__(self, params):
                self.params = params
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                calls.append(url)
                name = url.rsplit('/', 1)[-1]
                if name in broken:
                    raise RuntimeError('Private video')
                path = tmp / f'{name}.mp3'
                path.write_bytes(b'ID3')
                return {'_type': 'video', 'id': name, 'title': name, 'filepath': str(path)}
            def process_ie_result(self, result, download=True):
                return result
            def prepare_filename(self, result):
                return str(tmp / 'none' / 'x.mp4')

        jobs = [{'url': f'https://www.tiktok.com/@creator/video/{n}', 'folder': None, 'index': None} for n in range(count)]
        with patch.object(self.app_module.yt_dlp, 'YoutubeDL', FakeYDL), \
                patch.object(self.app_module, 'expand_collection', return_value=(jobs, saved)), \
                patch.object(self.app_module, 'add_history_entry'):
            response = self.client.post('/api/download', headers=self.headers, buffered=True, json={
                'url': 'https://www.tiktok.com/@creator', 'path': str(self.tmp / 'lib'),
                'processing_options': {'identifySong': False}})
        events = [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith('data: ')]
        return events[-1], calls

    def test_one_broken_post_does_not_stop_the_profile(self):
        final, calls = self.download(broken={'1'})
        self.assertEqual(len(calls), 3)
        self.assertIn('1 failed item(s)', final['error'])
        self.assertIn('[2/3]', final['error'])

    def test_blocked_profile_stops_early(self):
        final, calls = self.download(broken={str(n) for n in range(30)}, count=30)
        self.assertEqual(len(calls), pd.MAX_CONSECUTIVE_FAILURES)
        self.assertIn('30 failed item(s): Stopped after 10 failures in a row; 20 post(s) were not tried', final['error'])

    def test_finished_profile_reports_what_was_already_saved(self):
        final, calls = self.download(count=0, saved=5)
        self.assertEqual(calls, [])
        self.assertTrue(final['done'])
        self.assertIn('5 already in your library', final['status'])

    def test_unanswered_song_lookup_gives_up(self):
        import asyncio

        class SlowShazam:
            async def recognize(self, path):
                await asyncio.sleep(30)

        with patch.object(self.app_module, 'Shazam', SlowShazam), patch.object(self.app_module, 'SHAZAM_TIMEOUT', 0.05):
            self.assertIsNone(self.app_module.shazam_file('x.mp3'))

    def test_preview_uses_the_profile_card(self):
        with patch.object(self.app_module, 'preview_collection', return_value={'is_profile': True}) as preview:
            response = self.client.post('/api/preview', headers=self.headers,
                                        json={'url': 'https://www.tiktok.com/@creator', 'browser': ''})
        self.assertTrue(response.json['is_profile'])
        preview.assert_called_once()


class GalleryDlPatchTests(unittest.TestCase):
    def test_list_only_prints_posts_without_opening_them(self):
        import contextlib
        import io
        from gallery_dl.extractor.tiktok import TiktokPostsExtractor
        import ig_gallery_dl

        class Stub:
            def config(self, key):
                return key == 'list-only'
            def posts(self):
                return {'https://www.tiktok.com/@c/video/1': {'desc': 'Hi', 'video': {'cover': 'https://c'}},
                        'https://www.tiktok.com/@c/video/2': {'imagePost': {}}}

        with patch.object(TiktokPostsExtractor, 'items', TiktokPostsExtractor.items):
            ig_gallery_dl.patch_gallery_dl_tiktok()
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(list(TiktokPostsExtractor.items(Stub())), [])
        posts = [json.loads(line[len(TIKTOK_POST_MARK):]) for line in output.getvalue().splitlines()]
        self.assertEqual([(p['id'], p['type'], p['title'], p['thumbnail']) for p in posts],
                         [('1', 'video', 'Hi', 'https://c'), ('2', 'photo', '', '')])


if __name__ == '__main__':
    unittest.main()
