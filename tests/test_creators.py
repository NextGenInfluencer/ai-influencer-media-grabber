"""Saved creators and the record of downloaded posts (no network)."""
import tests._isolation
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import app_local
import creators
import download_support as ds
import profile_download as pd

CODE, PK = 'DDoYz5oxABC', creators._instagram_id('DDoYz5oxABC')


def tiktok(post_id):
    return {'id': str(post_id), 'url': f'https://www.tiktok.com/@anna/video/{post_id}', 'title': '', 'thumbnail': '', 'type': 'video'}


class CreatorTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=tests._isolation.DATA_ROOT)
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        patcher = patch.object(ds, 'data_dir', return_value=self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def media(self, *parts):
        file = self.tmp.joinpath(*parts)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'x')
        return file


class PostIdTests(unittest.TestCase):
    def test_instagram_code_and_number_are_the_same_post(self):
        from gallery_dl.extractor.instagram import shortcode_from_id
        self.assertEqual(shortcode_from_id(PK), CODE)
        self.assertEqual(creators._instagram_id(CODE + 'privateSuffix'), PK)
        for url, path in ((f'https://www.instagram.com/p/{CODE}/?img_index=1', ''),
                          (f'https://www.instagram.com/anna/reel/{CODE}/', ''),
                          ('', f'Instagram/anna/Carousels/2026-12-20 {CODE}/02 - Hi_DDoYz5oxABD.jpg'),
                          ('', f'Instagram/anna/{PK}_{int(PK) + 1}.jpg'),
                          ('', f'Instagram\\anna\\Reels\\Video by anna_{CODE} (1).mp4'),
                          ('', f'Instagram/anna/Carousels/2026-12-20 {CODE}/01.jpg')):
            self.assertIn(PK, creators.post_ids('instagram', url, path), (url, path))

    def test_tiktok_and_youtube_ids(self):
        post = '7300000000000000001'
        for url, path in ((f'https://www.tiktok.com/@anna/video/{post}', ''), ('', f'TikTok/anna/Hi_{post}.mp4'),
                          ('', f'TikTok/anna/{post}_01 Hi.jpg')):
            self.assertEqual(creators.post_ids('tiktok', url, path), {post})
        for url, path in (('https://www.youtube.com/watch?v=a_b-c123456&t=3', ''), ('https://youtu.be/a_b-c123456', ''),
                          ('https://www.youtube.com/shorts/a_b-c123456', ''), ('', 'YouTube/Anna/Song_a_b-c123456 (2).mp4')):
            self.assertEqual(creators.post_ids('youtube', url, path), {'a_b-c123456'}, (url, path))


class ListTests(CreatorTestCase):
    def test_one_entry_per_profile(self):
        first = creators.save_creator('https://www.instagram.com/Anna/reels/', 'Anna')
        self.assertEqual(creators.save_creator('https://instagram.com/anna')['id'], first['id'])
        self.assertEqual(first['url'], 'https://www.instagram.com/anna/')
        self.assertEqual(creators.identify('https://www.youtube.com/@Anna/shorts')[2], 'https://www.youtube.com/@anna')
        self.assertEqual(creators.identify('https://www.youtube.com/channel/UCaB')[2], 'https://www.youtube.com/channel/UCaB')
        for url in (f'https://www.instagram.com/p/{CODE}/', 'https://www.youtube.com/playlist?list=PL1', 'https://x.com/anna', None):
            with self.assertRaises(creators.CreatorError):
                creators.identify(url)

    def test_card_shows_files_and_one_picture_per_post(self):
        creators.save_creator('https://www.instagram.com/anna/')
        for number in (1, 2):
            self.media('Instagram', 'anna', 'Carousels', f'2026-12-20 {CODE}', f'0{number}.jpg')
        reel = self.media('Instagram', 'anna', 'Reels', f'{int(PK) + 9}.mp4')
        frame = self.media('Instagram', 'anna', 'Reels', 'Details', f'{int(PK) + 9}_first_frame.png')
        self.media('Instagram', 'someone else', '1.jpg')
        os.utime(reel, (1, 1))
        card, = creators.cards(self.tmp, [])
        self.assertEqual(card['files'], 3)
        self.assertEqual([Path(shot['path']).name for shot in card['thumbnails']][1:], [frame.name])
        self.assertEqual(len(card['thumbnails']), 2)
        elsewhere = self.tmp / 'other disk'
        file = self.media('other disk', 'Instagram', 'anna', 'b.jpg')
        self.assertIn(file, creators.creator_files(creators.get(card['id']), elsewhere / 'none', [{'file_path': str(file)}]))

    def test_downloads_are_found_under_the_display_name(self):
        creator = creators.save_creator('https://www.instagram.com/anna.films/')
        listing = {'items': [{'url': f'https://www.instagram.com/p/{CODE}/'}], 'creator': 'Anna | Films ✨', 'avatar': ''}
        self.media('Instagram', ds.safe_media_name('Anna | Films ✨'), 'Reels', f'Hi_{CODE}.mp4')
        self.assertEqual(creators.cards(self.tmp, [])[0]['files'], 0)
        with patch.object(pd, 'list_collection', return_value=listing):
            creators.new_posts(creator['id'], set())
        self.assertEqual(creators.cards(self.tmp, [])[0]['files'], 1)
        # After a change of name both folders count, and "Dr. Anna" is saved in "Dr".
        creators.learn_profile_name('https://www.instagram.com/anna.films/reels/', 'Dr. Anna')
        self.media('Instagram', 'Dr', 'Photos', 'b.jpg')
        self.assertEqual(creators.cards(self.tmp, [])[0]['files'], 2)
        creators.learn_profile_name('https://www.instagram.com/someone/', 'Someone')
        self.assertEqual(len(creators.cards(self.tmp, [])), 1)

    def test_removing_keeps_downloads(self):
        creator = creators.save_creator('https://www.tiktok.com/@anna')
        file = self.media('TikTok', 'anna', 'a_7300000000000000001.mp4')
        creators.remember_download('https://www.tiktok.com/@anna/video/7300000000000000001', str(file))
        creators.remove(creator['id'])
        self.assertTrue(file.exists())
        self.assertEqual(creators.cards(self.tmp, []), [])
        self.assertIn('7300000000000000001', creators.downloaded_posts('tiktok', [], []))

    def test_picture_is_copied_and_survives_a_failed_refresh(self):
        creator = creators.save_creator('https://www.tiktok.com/@anna')
        data = io.BytesIO()
        Image.new('RGBA', (900, 600), 'red').save(data, 'PNG')

        def run(command, report):
            self.assertEqual(command[-1], 'https://www.tiktok.com/@anna/avatar')
            Path(command[command.index('-D') + 1], 'a.png').write_bytes(data.getvalue())
            return 0, [], 0
        with patch.object(ds, '_run_gallery_dl', side_effect=run):
            creators.fetch_picture(creator['id'])
        with Image.open(creators.picture_path(creator['id'])) as picture:
            self.assertEqual((picture.format, picture.size), ('JPEG', (320, 320)))
        with patch.object(ds, '_run_gallery_dl', return_value=(4, ['error'], 0)), self.assertRaises(creators.CreatorError):
            creators.fetch_picture(creator['id'])
        self.assertTrue(creators.picture_path(creator['id']).exists())


class NewPostTests(CreatorTestCase):
    def setUp(self):
        super().setUp()
        self.creator = creators.save_creator('https://www.tiktok.com/@anna')
        self.posts = [tiktok(7300000000000000000 + n) for n in range(300, 0, -1)]
        self.limits = []

    def check(self, known):
        def listing(url, browser, limit):
            self.limits.append(limit)
            return {'items': self.posts[:limit]}
        with patch.object(pd, 'list_collection', side_effect=listing):
            return creators.new_posts(self.creator['id'], known)

    def test_only_posts_not_downloaded_before(self):
        known = {post['id'] for post in self.posts[3:]}
        self.assertEqual(self.check(known), [post['url'] for post in self.posts[:3]])
        self.assertEqual(self.limits, [48])
        self.assertIsNotNone(creators.get(self.creator['id'])['last_checked'])

    def test_a_known_pinned_post_does_not_end_the_listing(self):
        known = {self.posts[0]['id'], *(post['id'] for post in self.posts[120:])}
        self.assertEqual(len(self.check(known)), 119)
        self.assertEqual(self.limits, [48, 200])

    def test_deleted_files_stay_known(self):
        file = self.media('TikTok', 'anna', f'a_{self.posts[0]["id"]}.mp4')
        history = [{'url': self.posts[1]['url'], 'file_path': 'gone.mp4', 'kind': 'download'},
                   {'url': '', 'file_path': f'a_{self.posts[2]["id"]}.mp4', 'kind': 'export'}]
        creators.downloaded_posts('tiktok', [self.tmp], history)
        file.unlink()
        known = creators.downloaded_posts('tiktok', [self.tmp], [])
        self.assertEqual(known, {self.posts[0]['id'], self.posts[1]['id']})

    def test_skipped_posts_are_not_offered_again(self):
        creators.skip_posts(self.creator['id'], self.check(set()))
        self.assertEqual(self.check(creators.downloaded_posts('tiktok', [], [])), [])

    def test_instagram_reads_both_tabs_once_per_post(self):
        creator = creators.save_creator('https://www.instagram.com/anna/')
        reel, photo = {'url': f'https://www.instagram.com/reel/{CODE}/'}, {'url': 'https://www.instagram.com/p/DDoYz5oxABD/'}
        tabs = {'https://www.instagram.com/anna/posts': [{'url': f'https://www.instagram.com/p/{CODE}/'}, photo],
                'https://www.instagram.com/anna/reels': [reel]}

        def listing(url, browser, limit):
            if not tabs[url]:
                raise RuntimeError('@anna has no public posts')
            return {'items': tabs[url]}
        with patch.object(pd, 'list_collection', side_effect=listing):
            self.assertEqual(creators.new_posts(creator['id'], set()), [f'https://www.instagram.com/p/{CODE}/', photo['url']])
            tabs['https://www.instagram.com/anna/reels'] = []
            self.assertEqual(len(creators.new_posts(creator['id'], set())), 2)

    def test_instagram_picture_comes_from_the_post_list(self):
        creator = creators.save_creator('https://www.instagram.com/anna/')
        data = io.BytesIO()
        Image.new('RGB', (150, 150), 'red').save(data, 'JPEG')
        with patch.object(pd, 'list_collection', return_value={'items': [], 'avatar': 'https://cdn/a.jpg'}), \
                patch.object(creators, '_read_picture', return_value=data.getvalue()) as read:
            creators.fetch_picture(creator['id'])
        read.assert_called_once_with('https://cdn/a.jpg')
        with Image.open(creators.picture_path(creator['id'])) as picture:
            self.assertEqual(picture.size, (150, 150))  # Small pictures are not blown up.
        with patch.object(pd, 'list_collection', return_value={'items': [], 'avatar': ''}), self.assertRaises(creators.CreatorError):
            creators.fetch_picture(creator['id'])

    def test_youtube_channel_without_shorts(self):
        creator = creators.save_creator('https://www.youtube.com/@anna')

        def listing(url, browser, limit):
            if url.endswith('/videos'):
                return {'items': [{'url': 'https://www.youtube.com/watch?v=a_b-c123456'}]}
            raise RuntimeError('This channel does not have a shorts tab' if 'shorts' in url else 'No public videos were found on this YouTube page')
        with patch.object(pd, 'list_collection', side_effect=listing):
            self.assertEqual(len(creators.new_posts(creator['id'], set())), 1)
        with patch.object(pd, 'list_collection', side_effect=RuntimeError('HTTP Error 429')), self.assertRaises(RuntimeError):
            creators.new_posts(creator['id'], set())


class RouteTests(CreatorTestCase):
    def setUp(self):
        super().setUp()
        self.client = app_local.app.test_client()
        with self.client.session_transaction() as session:
            session['authorized'], session['api_token'] = True, 'token'
        self.headers = {'X-Media-Token': 'token'}
        for name, value in (('DEFAULT_SAVE_DIR', str(self.tmp)), ('HISTORY_FILE', str(self.tmp / 'history.json'))):
            patcher = patch.object(app_local, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def post(self, path, **body):
        return self.client.post(path, json=body, headers=self.headers)

    def test_save_note_check_and_remove(self):
        self.assertEqual(self.post('/api/creators', url='https://example.com/anna').status_code, 400)
        creator = self.post('/api/creators', url='https://www.tiktok.com/@anna', name='anna').json
        address = f'/api/creators/{creator["id"]}'
        note = self.client.patch(address, json={'note': '  good   transitions '}, headers=self.headers).json['note']
        self.assertEqual(note, 'good transitions')
        with patch.object(pd, 'list_collection', return_value={'items': [tiktok(7300000000000000001)]}):
            self.assertEqual(len(self.post(address + '/check').json['urls']), 1)
        with patch.object(pd, 'list_collection', side_effect=ds.LoginRequiredError('TikTok')):
            answer = self.post(address + '/check')
        self.assertEqual((answer.status_code, answer.json['login_required']), (401, True))
        self.assertEqual(self.client.get(address + '/picture').status_code, 404)
        self.assertEqual(self.client.delete(address, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get('/api/creators').json, [])
        self.assertEqual(self.post(address + '/check').status_code, 400)

    def test_try_again_fetches_only_missing_posts(self):
        done, missing = tiktok(7300000000000000001)['url'], tiktok(7300000000000000002)['url']
        creators.remember_download(done, 'x.mp4')
        fetched = []

        class FakeYDL:
            def __init__(self, options): pass
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def extract_info(self, url, download=False):
                fetched.append(url)
                raise RuntimeError('blocked')
        with patch.object(app_local.yt_dlp, 'YoutubeDL', FakeYDL):
            self.post('/api/download', url=f'{done}\n{missing}', skip_downloaded=True).get_data()
            self.assertEqual(fetched, [missing])
            answer = self.post('/api/download', url=done, skip_downloaded=True).get_data(as_text=True)
        self.assertIn('1 already in your library', json.loads(answer.strip().splitlines()[-1][6:])['status'])


if __name__ == '__main__':
    unittest.main()
