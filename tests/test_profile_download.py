"""Whole TikTok profiles, YouTube channels and playlists (no network)."""
import tests._isolation
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import download_support as ds
import profile_download as pd
from ig_gallery_dl import INSTAGRAM_POST_MARK, LISTED_MARK, TIKTOK_POST_MARK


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
                    'https://youtube.com/channel/UC123/videos', 'https://www.youtube.com/playlist?list=PL1',
                    'https://www.instagram.com/creator/', 'https://www.instagram.com/creator/reels/', '@creator'):
            self.assertTrue(pd.is_collection_url(url), url)
        for url in ('https://www.tiktok.com/@creator/video/123', 'https://www.tiktok.com/@creator/photo/123',
                    'https://vm.tiktok.com/ZN8abc/', 'https://www.tiktok.com/', 'https://www.youtube.com/',
                    'https://www.youtube.com/shorts/abc', 'https://www.youtube.com/watch?v=a&list=PL1',
                    'https://youtu.be/abc', 'https://www.youtube.com/@creator/live',
                    'https://www.instagram.com/p/ABC/', 'https://www.instagram.com/reel/ABC/', 'https://example.com/@creator'):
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


def instagram_post(code, pk, media_type=1, slides=(), clips=False, full=True, user='creator'):
    def media(number, kind):
        return {'pk': str(number), 'media_type': kind, 'image_versions2': {'candidates': [{'url': f'https://cdn/{number}.jpg'}]},
                **({'video_versions': [{'url': f'https://cdn/{number}.mp4', 'width': 720, 'height': 1280}]} if kind == 2 and full else {})}
    post = {'code': code, 'taken_at': 1796904231, 'caption': {'text': f'About {code}'}, **media(pk, media_type),
            'user': {'username': user, 'full_name': user.title()}, 'product_type': 'clips' if clips else 'feed'}
    if slides:
        post['media_type'] = 8
        post['carousel_media'] = [media(pk * 10 + n, kind) for n, kind in enumerate(slides)]
    return post


class InstagramProfileTests(TempDirTestCase):
    URL = 'https://www.instagram.com/creator/'
    POSTS = [instagram_post('PHOTO', 101), instagram_post('MIXED', 102, slides=(1, 2)),
             instagram_post('REEL1', 103, 2, clips=True), instagram_post('COLLAB', 105, 2, clips=True, user='friend')]
    REELS = [instagram_post('REEL1', 103, 2, clips=True, full=False), instagram_post('HIDDEN', 104, 2, clips=True, full=False)]

    def run_with(self, call, posts=(0, POSTS), reels=(0, REELS)):
        self.commands = []

        def run(command, report):
            self.commands.append(command)
            code, found = reels if command[-1].endswith('/reels/') else posts
            report({'status': f'gallery-dl: {LISTED_MARK}{len(found)}'})
            return code, ['[instagram][info] x', *(INSTAGRAM_POST_MARK + json.dumps(post) for post in found)], 0

        with patch.object(ds, '_run_gallery_dl', side_effect=run):
            return call()

    def expand(self, **options):
        return self.run_with(lambda: pd.expand_collection(self.URL, self.tmp, None, lambda message: None, **options))

    def test_profile_covers_every_type_and_reels_hidden_from_the_grid(self):
        jobs, saved = self.expand()
        self.assertEqual([job['url'].split('/')[-3:-1] for job in jobs],
                         [['p', 'PHOTO'], ['p', 'MIXED'], ['reel', 'REEL1'], ['reel', 'COLLAB'], ['reel', 'HIDDEN']])
        self.assertEqual([bool(job['post']) for job in jobs], [True, True, True, True, False])  # only HIDDEN needs a request
        self.assertEqual({job['creator'] for job in jobs}, {'Creator'})
        self.assertEqual(saved, 0)

    def test_choices(self):
        def codes(**options):
            return [(job['url'].split('/')[-2], job['slides']) for job in self.expand(**options)[0]]
        self.assertEqual(codes(mode='photos'), [('PHOTO', 'photo'), ('MIXED', 'photo')])
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(codes(mode='reels'), [('REEL1', None), ('COLLAB', None), ('HIDDEN', None)])
        self.assertEqual(codes(mode='videos'), [('MIXED', 'video'), ('REEL1', 'video'), ('COLLAB', 'video'), ('HIDDEN', 'video')])
        picked = ['https://www.instagram.com/p/MIXED/', 'https://www.instagram.com/p/OLDER/']
        self.assertEqual(codes(mode='selected', selected_urls=picked), [('MIXED', None), ('OLDER', None)])

    def test_posts_saved_by_any_version_are_skipped(self):
        first, second = (pd._pk_to_id(str(n)) for n in (1020, 1021))
        (self.tmp / 'old').mkdir()
        (self.tmp / 'old' / '101.jpg').write_bytes(b'x')  # gallery-dl name used before v5.3.2
        (self.tmp / 'old' / f'01 - Photo by creator_{first}.jpg').write_bytes(b'x')
        jobs, saved = self.expand()
        self.assertEqual(saved, 1)
        self.assertIn('https://www.instagram.com/p/MIXED/', [job['url'] for job in jobs])  # second slide is missing
        (self.tmp / 'old' / f'102_1021.mp4').write_bytes(b'x')
        self.assertEqual(self.expand()[1], 2)

    def test_preview_describes_each_type(self):
        preview = self.run_with(lambda: pd.preview_collection(self.URL))
        self.assertEqual([(post['kind'], post['type'], post['count']) for post in preview['posts']],
                         [('photo', 'photo', 1), ('carousel', 'photo', 2), ('reel', 'video', 1), ('reel', 'video', 1)])
        self.assertNotIn('post', preview['posts'][0])
        self.assertIn(f'extractor.instagram.list-limit={pd.INSTAGRAM_PREVIEW_LIMIT}', self.commands[0])
        reels = self.run_with(lambda: pd.preview_collection(self.URL + 'reels/'))
        self.assertEqual((reels['default_mode'], reels['post_count']), ('reels', 2))

    def test_failures(self):
        with self.assertRaises(ds.LoginRequiredError):
            self.run_with(lambda: pd.list_collection(self.URL, 'none'), posts=(4, []))
        with patch.object(ds, '_missing_instagram_login', return_value=None), \
                patch.object(ds, 'cookie_options', return_value=({}, [])), self.assertRaisesRegex(RuntimeError, 'limiting your account'):
            self.run_with(lambda: pd.list_collection(self.URL, 'firefox'), posts=(4, []))
        partial = self.run_with(lambda: pd.list_collection(self.URL), reels=(4, []))
        self.assertEqual(len(partial['items']), 4)

    def test_files_are_sorted_by_type_and_a_carousel_resumes(self):
        def video(entry, url, browser, stem, options):
            path = stem.with_name(stem.name + '.mp4')
            path.write_bytes(b'v')
            return path

        def image(url, path):
            path.write_bytes(b'i')

        def save(post, **options):
            with patch.object(ds, '_download_video_entry', side_effect=video) as videos, \
                    patch.object(ds, '_download_image', side_effect=image) as images:
                result = ds.instagram_download('https://www.instagram.com/p/x/', self.tmp, None, lambda message: None, post=post, **options)
            files = [Path(entry['filepath']).relative_to(self.tmp).as_posix() for entry in result['entries']]
            return files, videos.call_count + images.call_count

        self.assertRegex(save(self.POSTS[0])[0][0], r'^Creator/Photos/Photo by creator_\w+\.jpg$')
        self.assertRegex(save(self.POSTS[3], creator='Creator')[0][0], r'^Creator/Reels/Video by friend_')
        files, _ = save(self.POSTS[1], slides='photo')
        self.assertEqual(len(files), 1)
        files, fetched = save(self.POSTS[1])
        self.assertEqual(fetched, 1)
        folder = files[0].rsplit('/', 1)[0]
        self.assertRegex(folder, r'^Creator/Carousels/2026-12-10 \w+$')
        self.assertEqual([name.replace(folder, '')[1:5] for name in files], ['01 -', '02 -'])
        self.assertEqual([name[-4:] for name in files], ['.jpg', '.mp4'])


class ExpansionTests(TempDirTestCase):
    def listing(self, folder=None):
        return {'username': 'creator', 'folder': folder, 'items': [
            {'id': '11', 'url': 'https://u/11', 'type': 'video'}, {'id': '12', 'url': 'https://u/12', 'type': 'photo'},
            {'id': '13', 'url': 'https://u/13', 'type': 'video'}]}

    def expand(self, folder=None, **options):
        with patch.object(pd, 'list_collection', return_value=self.listing(folder)):
            jobs, saved = pd.expand_collection('url', self.tmp, None, None, **options)
        return [job['url'] for job in jobs], saved

    def test_modes_and_selection(self):
        self.assertEqual(self.expand(), (['https://u/11', 'https://u/12', 'https://u/13'], 0))
        self.assertEqual(self.expand(mode='photos'), (['https://u/12'], 0))
        self.assertEqual(self.expand(mode='videos'), (['https://u/11', 'https://u/13'], 0))
        self.assertEqual(self.expand(mode='selected', selected_urls=['https://u/13']), (['https://u/13'], 0))

    def test_saved_posts_are_skipped_but_leftovers_are_not(self):
        for name in ('Clip_11.mp4', '12_01 Photo [x].jpg', 'Clip_13.mp4.part', 'Clip_13_first_frame.png', 'Other_113.mp4'):
            (self.tmp / name).write_bytes(b'x')
        self.assertEqual(self.expand(), (['https://u/13'], 2))
        self.assertEqual(self.expand(audio_only=True), (['https://u/11', 'https://u/12', 'https://u/13'], 0))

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

    def test_finished_profile_reports_how_many_files_it_saved_and_where(self):
        final, _ = self.download(count=3, saved=2)
        self.assertEqual((final['saved_count'], final['already_saved']), (3, 2))
        self.assertTrue(Path(final['folder']).samefile(Path(final['file_path']).parent))

    def test_progress_inside_a_post_keeps_the_place_in_the_profile(self):
        def fake(url, target, browser, report, **options):
            report({'status': 'Downloading slide 2/8 (JPG)...'})
            raise RuntimeError('x')

        jobs = [{'url': f'https://www.instagram.com/p/{n}/'} for n in 'AB']
        with patch.object(self.app_module, 'gallery_download', side_effect=fake), \
                patch.object(self.app_module, 'expand_collection', return_value=(jobs, 0)):
            response = self.client.post('/api/download', headers=self.headers, buffered=True, json={
                'url': 'https://www.instagram.com/creator/', 'path': str(self.tmp / 'lib')})
        self.assertIn('[2/2] Downloading slide 2/8 (JPG)...', response.get_data(as_text=True))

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
    def test_instagram_listing_keeps_the_requested_name_and_stops_at_the_limit(self):
        import contextlib
        import io
        from gallery_dl.extractor.instagram import InstagramAPI, InstagramPostsExtractor, InstagramReelsExtractor
        import ig_gallery_dl

        class Stub:
            item = 'newname'
            api = type('Api', (), {'user_feed': lambda self, name: iter(InstagramProfileTests.POSTS)})()
            def config(self, key):
                return {'list-only': True, 'list-limit': '2'}.get(key)

        with patch.object(InstagramAPI, 'user', lambda self, handle: {'id': '1', 'username': 'oldname'}), \
                patch.object(InstagramPostsExtractor, 'items', InstagramPostsExtractor.items), \
                patch.object(InstagramReelsExtractor, 'items', InstagramReelsExtractor.items):
            ig_gallery_dl.patch_gallery_dl_instagram_listing()
            self.assertEqual(InstagramAPI.user(None, 'newname')['username'], 'newname')
            self.assertEqual(InstagramAPI.user(None, 'id:1')['username'], 'oldname')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(list(InstagramPostsExtractor.items(Stub())), [])
        posts = [json.loads(line[len(INSTAGRAM_POST_MARK):]) for line in output.getvalue().splitlines()]
        self.assertEqual([post['code'] for post in posts], ['PHOTO', 'MIXED'])
        self.assertEqual(len(posts[1]['carousel_media']), 2)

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
