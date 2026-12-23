"""Playlists as folders of songs (no network)."""
import tests._isolation
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from mutagen.id3 import ID3
from PIL import Image

import download_support as ds
import playlist_music as pm
import profile_download as pd

LIST = 'https://www.youtube.com/playlist?list=PLsongs'


def song(video_id, title, **more):
    return {'id': video_id, 'url': f'https://www.youtube.com/watch?v={video_id}', 'title': title, 'thumbnail': '', 'type': 'video', **more}


SONGS = [song('aaaaaaaaaaa', 'One'), song('bbbbbbbbbbb', 'Two'), song('ccccccccccc', 'Three')]


class PlaylistTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=tests._isolation.DATA_ROOT)
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        patcher = patch.object(ds, 'data_dir', return_value=self.tmp / 'data')
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.tmp / 'data').mkdir()

    def add_song(self, folder, video_id, name='01 - Song'):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'{name}.mp3'
        path.write_bytes(b'')
        pm.tag_song(path, {'id': video_id, 'title': name})
        return path


class NameTests(PlaylistTestCase):
    def test_folder_names_windows_accepts(self):
        for typed, expected in (('AC/DC: best?', 'AC-DC best'), ('  gym   mix. ', 'gym mix'), ('CON', 'Playlist'), ('..', 'Playlist'),
                                ('', 'Playlist'), ('내 노래', '내 노래'), ('../../Windows', '-..-Windows'), ('x' * 300, 'x' * 100)):
            self.assertEqual(pm.folder_name(typed), expected, typed)
            self.assertEqual(Path(pm.folder_name(typed)).name, pm.folder_name(typed))

    def test_link_to_one_video_offers_its_playlist(self):
        self.assertEqual(pm.whole_playlist_url('https://www.youtube.com/watch?v=abc&list=PLsongs&index=2'), LIST)
        self.assertEqual(pm.whole_playlist_url('https://youtu.be/abc?list=PLsongs'), LIST)
        for url in (LIST, 'https://www.youtube.com/watch?v=abc', 'https://www.youtube.com/watch?v=abc&list=RDabc',
                    'https://www.youtube.com/watch?v=abc&list=WL', 'https://example.com/watch?v=abc&list=PLsongs'):
            self.assertIsNone(pm.whole_playlist_url(url), url)

    def test_song_details(self):
        for info, expected in (
                ({'track': 'Song', 'artists': ['A', 'B'], 'title': 'x'}, ('Song', 'A, B')),
                ({'title': 'IU - Celebrity (Official Music Video)', 'channel': '1theK'}, ('Celebrity', 'IU')),
                ({'title': 'Kevin MacLeod: Arcadia', 'channel': 'Kevin Archive'}, ('Kevin MacLeod: Arcadia', 'Kevin Archive')),
                ({'title': 'Song [Official Audio]', 'uploader': 'Band - Topic'}, ('Song', 'Band')),
                ({'title': 'Live (2019 Remaster)', 'channel': 'Band'}, ('Live (2019 Remaster)', 'Band')),
                ({'title': '(Official Video)', 'channel': 'Band'}, ('(Official Video)', 'Band'))):
            self.assertEqual(pm.song_details(info), expected)


class TagTests(PlaylistTestCase):
    def test_tags_and_square_cover(self):
        picture = io.BytesIO()
        Image.new('RGB', (1280, 720), 'red').save(picture, 'WEBP')
        response = MagicMock()
        response.raw.read.return_value = picture.getvalue()
        path = self.tmp / 'song.mp3'
        path.write_bytes(b'')
        info = {'id': 'aaaaaaaaaaa', 'title': 'IU - Celebrity', 'thumbnail': 'https://i.ytimg.com/x.webp', 'webpage_url': 'https://youtu.be/aaaaaaaaaaa'}
        with patch.object(pm.requests, 'get', return_value=response):
            pm.tag_song(path, info, album='Gym', track=3, total=12)
        tags = ID3(path)
        self.assertEqual([str(tags[key]) for key in ('TIT2', 'TPE1', 'TALB', 'TRCK')], ['Celebrity', 'IU', 'Gym', '3/12'])
        with Image.open(io.BytesIO(tags.getall('APIC')[0].data)) as cover:
            self.assertEqual((cover.format, cover.size), ('JPEG', (720, 720)))
        self.assertEqual(pm.saved_song_ids([self.tmp]), {'aaaaaaaaaaa'})

    def test_missing_cover_does_not_lose_the_details(self):
        path = self.tmp / 'song.mp3'
        path.write_bytes(b'')
        with patch.object(pm.requests, 'get', side_effect=pm.requests.ConnectionError):
            pm.tag_song(path, {'id': 'aaaaaaaaaaa', 'title': 'Song', 'thumbnail': 'https://i.ytimg.com/x.jpg'})
        self.assertEqual(str(ID3(path)['TIT2']), 'Song')


class PlaylistFolderTests(PlaylistTestCase):
    def expand(self, folder=None, songs=SONGS, audio_only=True, place='Music', **options):
        listing = {'platform': 'youtube', 'username': 'Songs', 'title': 'YouTube Playlist: Songs', 'folder': 'Songs',
                   'total': len(songs), 'unavailable': 0, 'items': songs}
        with patch.object(pd, 'list_collection', return_value=listing):
            jobs, saved = pd.expand_collection(LIST, self.tmp / 'lib' / place, None, lambda message: None,
                                               audio_only=audio_only, playlist_folder=folder, **options)
        return [(job['index'], job['url'][-11:], job['folder']) for job in jobs], saved

    def test_songs_keep_their_place_in_the_playlist(self):
        self.assertEqual(self.expand(), ([(1, 'a' * 11, 'Songs'), (2, 'b' * 11, 'Songs'), (3, 'c' * 11, 'Songs')], 0))
        self.assertEqual(self.expand('Gym', selected_urls=[SONGS[2]['url']], mode='selected'), ([(3, 'c' * 11, 'Gym')], 0))

    def test_saved_songs_are_skipped_after_a_rename(self):
        music = self.tmp / 'lib' / 'Music'
        self.add_song(music / 'Gym', 'aaaaaaaaaaa')
        self.assertEqual(self.expand('Gym')[1], 1)
        self.assertEqual(self.expand('Running')[1], 0)  # another playlist's folder does not count
        pm.remember_folder(LIST, music / 'Gym')
        self.assertEqual(self.expand('Running')[1], 1)
        self.assertEqual(pm.suggested_name(LIST, 'Songs'), 'Gym')
        pm.remember_folder(LIST, music / 'Running')
        self.assertEqual([Path(path).name for path in pm.used_folders(LIST)], ['Running', 'Gym'])

    def test_songs_saved_by_older_versions_are_skipped(self):
        old = self.tmp / 'lib' / 'YouTube' / 'Songs'
        old.mkdir(parents=True)
        (old / '2 - Two_bbbbbbbbbbb.mp3').write_bytes(b'x')
        self.assertEqual(self.expand()[1], 1)

    def test_video_playlists_stay_with_youtube(self):
        folder = self.tmp / 'lib' / 'YouTube' / 'Songs'
        folder.mkdir(parents=True)
        (folder / '1 - One_aaaaaaaaaaa.mp4').write_bytes(b'x')
        jobs, saved = self.expand(audio_only=False, place='YouTube')
        self.assertEqual((len(jobs), saved), (2, 1))

    def test_private_and_deleted_videos_are_left_out(self):
        class FakeYDL:
            def __init__(self, params):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                return {'title': 'Songs', 'playlist_count': 3, 'entries': [
                    {'id': 'a' * 11, 'title': 'One'}, {'id': 'x' * 11, 'title': '[Private video]'}, {'id': 'y' * 11, 'title': '[Deleted video]'}]}

        messages = []
        with patch.object(pd.yt_dlp, 'YoutubeDL', FakeYDL):
            preview = pd.preview_collection(LIST)
            jobs, _ = pd.expand_collection(LIST, self.tmp / 'Music', None, messages.append, audio_only=True)
        self.assertEqual((len(jobs), preview['is_playlist'], preview['folder_name'], preview['total']), (1, True, 'Songs', 3))
        self.assertEqual(messages, [{'status': '2 private or deleted video(s) left out'}])


class RouteTests(PlaylistTestCase):
    @classmethod
    def setUpClass(cls):
        import app_local
        cls.app = app_local
        cls.client = app_local.app.test_client()
        cls.client.get('/')
        with cls.client.session_transaction() as session:
            cls.headers = {'X-Media-Token': session['api_token']}

    def download(self, refusals=0, **payload):
        options, attempts = [], []

        class FakeYDL:
            def __init__(self, params):
                self.params = params
                options.append(params)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                attempts.append(url)
                if len(attempts) <= refusals:
                    raise RuntimeError('unable to download video data: HTTP Error 403: Forbidden')
                return {'_type': 'video', 'id': url[-11:], 'title': 'Song ' + url[-1]}
            def prepare_filename(self, info):
                return self.params['outtmpl'].replace('%(title).150B', info['title']).replace('%(ext)s', 'webm')
            def process_ie_result(self, info, download=True):
                path = Path(self.prepare_filename(info)).with_suffix('.mp3')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'')
                return {**info, 'filepath': str(path)}

        listing = {'platform': 'youtube', 'username': 'Songs', 'title': '', 'folder': 'Songs', 'total': 3, 'unavailable': 0, 'items': SONGS}
        with patch.object(self.app.yt_dlp, 'YoutubeDL', FakeYDL), patch.object(pd, 'list_collection', return_value=listing), \
                patch.object(self.app, 'add_history_entry'), patch.object(self.app.time, 'sleep'):
            response = self.client.post('/api/download', headers=self.headers, buffered=True, json={
                'url': LIST, 'path': str(self.tmp / 'lib'), 'processing_options': {'quality': 'audio_only', 'identifySong': False}, **payload})
        events = [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith('data: ')]
        return events, attempts

    def names(self, folder):
        return sorted(path.name for path in (self.tmp / 'lib' / 'Music' / folder).glob('*.mp3'))

    def test_playlist_as_mp3(self):
        events, _ = self.download(playlist_folder='Gym: 2026')
        self.assertNotIn('error', events[-1], events)
        self.assertEqual(self.names('Gym 2026'), ['01 - Song a.mp3', '02 - Song b.mp3', '03 - Song c.mp3'])
        self.assertEqual(str(ID3(self.tmp / 'lib/Music/Gym 2026/02 - Song b.mp3')['TRCK']), '2/3')
        events, attempts = self.download(playlist_folder='Renamed')
        self.assertEqual(attempts, [])
        self.assertIn('3 already in your library', events[-1]['status'])
        shutil.rmtree(self.tmp / 'lib' / 'Music' / 'Gym 2026')
        self.assertEqual(len(self.download()[1]), 3)

    def test_refused_song_is_asked_for_again(self):
        events, attempts = self.download(refusals=2)
        self.assertNotIn('error', events[-1], events)
        self.assertEqual(len(attempts), 5)
        self.assertEqual(len(self.names('Songs')), 3)

    def test_preview_offers_the_playlist_of_a_video(self):
        ydl = MagicMock()
        ydl.return_value.__enter__.return_value.extract_info.return_value = {'title': 'One'}
        with patch.object(self.app.yt_dlp, 'YoutubeDL', ydl):
            data = self.client.post('/api/preview', headers=self.headers, json={'url': 'https://www.youtube.com/watch?v=a&list=PLsongs', 'browser': 'none'}).json
        self.assertEqual(data['playlist_url'], LIST)


class YouTubeHelperTests(PlaylistTestCase):
    def test_updating_yt_dlp_updates_its_helper(self):
        import subprocess
        state, installs = {'yt-dlp': '1', 'gallery-dl': '1', 'have': '0.8.0', 'need': '0.8.0'}, []

        def runner(cmd, **kwargs):
            if 'pip' in cmd:
                installs.append(cmd[-1])
                if '--upgrade' in cmd:
                    state.update({'yt-dlp': '2', 'need': '0.9.0'})
                else:
                    state['have'] = cmd[-1].split('==')[1]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(state), '')

        with patch.object(ds, 'get_installed_engine_versions', side_effect=lambda **kwargs: {key: state[key] for key in ('yt-dlp', 'gallery-dl')}):
            state['need'] = '0.9.0'
            self.assertTrue(ds.download_engines_status(runner=runner)['has_update'])  # left behind by an earlier update
            state['need'] = '0.8.0'
            self.assertFalse(ds.download_engines_status(runner=runner)['has_update'])
            self.assertTrue(ds.update_download_engines(runner=runner)['ok'])
        self.assertEqual(installs, ['gallery-dl', 'yt-dlp-ejs==0.9.0'])


if __name__ == '__main__':
    unittest.main()
