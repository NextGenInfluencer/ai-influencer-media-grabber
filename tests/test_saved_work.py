"""Where the app saves things, and how the Library finds them again."""
import tests._isolation  # Must precede application imports.
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image

import saved_work


class NamingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=tests._isolation.DATA_ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def finished(self, content=b'video'):
        path = self.root / 'finished.tmp'
        path.write_bytes(content)
        return path

    def test_readable_stem(self):
        for name, expected in (('My clip.mp4', 'My clip'), ('Vol. 2', 'Vol. 2'), ('a/b: c?', 'a-b c'), ('  ', 'Untitled'),
                               ('CON', 'media'), ('Σ’ αγαπώ.mov', 'Σ’ αγαπώ'), ('...', 'Untitled')):
            with self.subTest(name=name):
                self.assertEqual(saved_work.readable_stem(name), expected)
        self.assertLessEqual(len(saved_work.readable_stem('x' * 500)), 100)

    def test_existing_files_are_never_replaced(self):
        folder = self.root / 'out'
        first = saved_work.move_into(self.finished(b'one'), str(folder), 'clip', '.mp4')
        second = saved_work.move_into(self.finished(b'two'), str(folder), 'clip', '.mp4')
        third = saved_work.place_copy(self.finished(b'three'), str(folder), 'clip', '.mp4')
        self.assertEqual([Path(p).name for p in (first, second, third)], ['clip.mp4', 'clip (2).mp4', 'clip (3).mp4'])
        self.assertEqual([Path(p).read_bytes() for p in (first, second, third)], [b'one', b'two', b'three'])

    def test_copy_works_where_links_do_not_and_failure_leaves_nothing(self):
        source = self.finished()
        with patch.object(saved_work.os, 'link', side_effect=OSError):
            saved = saved_work.place_copy(source, str(self.root / 'out'), 'clip', '.mp4')
        self.assertEqual(Path(saved).read_bytes(), b'video')
        with patch.object(saved_work.os, 'link', side_effect=OSError), \
                patch.object(saved_work.shutil, 'copy2', side_effect=OSError('disk full')), self.assertRaises(OSError):
            saved_work.place_copy(source, str(self.root / 'full'), 'clip', '.mp4')
        self.assertEqual(list((self.root / 'full').iterdir()), [])

    def test_separate_copy_is_independent_of_the_source(self):
        source = self.finished(b'original')
        saved = saved_work.place_copy(source, str(self.root / 'out'), 'clip', '.mp4', link=False)
        source.write_bytes(b'changed!')
        self.assertEqual(Path(saved).read_bytes(), b'original')

    def test_post_type(self):
        for path, expected in (('creator/Reels/a.mp4', ('reel', None)), ('creator/Photos/a.jpg', ('photo', None)),
                               ('creator/Carousels/2026-12-01 ABC/01.jpg', ('carousel', 'creator/Carousels/2026-12-01 ABC')),
                               ('creator/a.jpg', (None, None)), ('Reels/a.jpg', (None, None))):
            with self.subTest(path=path):
                self.assertEqual(saved_work.post_type(path), expected)

    def test_classify(self):
        for folder, path, expected in (
                ('Instagram', 'creator/a.mp4', ('download', 'Instagram')),
                ('Instagram', 'creator/Details/a_first_frame.png', ('frame', 'Instagram')),
                ('Exports', 'Media Tools/a.mp4', ('export', 'Media Tools')),
                ('Conversions', 'a.mp4', ('export', 'Media Tools')),
                ('References', 'a.png', ('export', 'Frames')),
                ('AI Cleaned', 'Uploaded_1/Batch_2/a.jpg', ('export', 'Cleaned files')),
                ('AI Cleaned', 'Uploaded_1/a.jpg', ('export', saved_work.ORIGINALS)),
                ('AI Cleaned', 'Original Backups/1/a.jpg', ('export', saved_work.ORIGINALS)),
                ('Caption Projects', 'abc/captioned_1.mp4', ('export', 'Captions Studio')),
                ('Caption Projects', 'abc/original.mp4', None),
                ('Motion Outputs', 'a.mp4', ('export', 'Motion Outputs')),
                ('Stock Media', 'a.mp4', ('stock', 'Stock Media'))):
            with self.subTest(path=path):
                self.assertEqual(saved_work.classify(folder, path), expected)


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = importlib.import_module('app_local')
        cls.root = Path(cls.module.DEFAULT_SAVE_DIR)
        tests._isolation.assert_isolated(cls.root)
        cls.client = cls.module.app.test_client()
        cls.client.get('/')
        with cls.client.session_transaction() as session:
            cls.headers = {'X-Media-Token': session['api_token']}

    def setUp(self):
        self.module.save_history([])
        self.module.invalidate_gallery_cache()

    def video(self, path, seconds=1):
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.module.imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-f', 'lavfi', '-i', 'color=red:size=64x64:rate=10',
                        '-t', str(seconds), str(path)], check=True, capture_output=True)
        return path

    def gallery(self):
        self.module.invalidate_gallery_cache()
        return {item['full_path']: item for item in self.client.get('/api/gallery').json}

    def history(self):
        return self.client.get('/api/history').json

    def test_library_hides_app_files_and_names_creators(self):
        clip = self.video(self.root / 'TikTok' / 'creator one' / 'clip.mp4')
        inner = self.video(self.root / 'Caption Projects' / ('a' * 32) / 'original.mp4')
        old_export = self.video(inner.parent / 'captioned_1.mp4')
        (inner.parent / 'project.json').write_text(json.dumps({'id': 'a' * 32, 'name': 'Summer song.mp4'}), encoding='utf-8')
        self.addCleanup(lambda: (inner.parent / 'project.json').unlink())
        model = self.root / 'models' / 'preview.png'
        model.parent.mkdir(exist_ok=True)
        Image.new('RGB', (8, 8)).save(model)
        profile_picture = self.root / 'creators' / ('b' * 32 + '.jpg')
        profile_picture.parent.mkdir(exist_ok=True)
        Image.new('RGB', (8, 8)).save(profile_picture)
        self.module.save_url_shortcut(str(clip), 'https://www.tiktok.com/@dancer/video/1')
        items = self.gallery()
        self.assertNotIn(str(inner), items)
        self.assertNotIn(str(model), items)
        self.assertNotIn(str(profile_picture), items)
        self.assertEqual((items[str(old_export)]['category'], items[str(old_export)]['title']), ('export', 'Summer song'))
        item = items[str(clip)]
        self.assertEqual((item['category'], item['uploader'], item['source_url']),
                         ('download', 'creator one', 'https://www.tiktok.com/@dancer/video/1'))
        self.assertEqual([p.name for p in clip.parent.iterdir() if p.is_file()], ['clip.mp4'])

    def test_links_saved_by_earlier_versions_still_work(self):
        clip = self.video(self.root / 'TikTok' / 'old' / 'clip.mp4')
        clip.with_suffix('.url').write_text('[InternetShortcut]\nURL=https://example.com/old\n', encoding='utf-8')
        self.assertEqual(self.module.resolve_source_url(str(clip))[0], 'https://example.com/old')

    def test_grabbed_frame_is_named_after_its_video_and_listed(self):
        clip = self.video(self.root / 'TikTok' / 'dancer' / 'Beach day.mp4')
        saved = self.client.post('/api/grab_frame', headers=self.headers, json={'path': str(clip), 'timestamp': 0.2}).json['path']
        self.assertEqual(Path(saved), self.root / 'Exports' / 'Frames' / 'Beach day.png')
        self.assertEqual(self.gallery()[saved]['place'], 'Frames')
        entry = self.history()[0]
        self.assertEqual((entry['kind'], entry['platform'], entry['exists']), ('export', 'Frames', True))
        os.remove(saved)
        self.assertFalse(self.history()[0]['exists'])

    def test_exports_do_not_hide_a_download_link(self):
        rows = [{'file_path': '/x/clip.png', 'url': '', 'uploader': ''},
                {'file_path': '/x/clip.mp4', 'url': 'https://example.com/1', 'uploader': 'dancer'}]
        index = self.module.build_history_index(rows)
        self.assertEqual(self.module.resolve_source_url('/y/clip.mp4', index), ('https://example.com/1', 'dancer'))

    def clean(self, *names):
        photos = []
        for name in names:
            data = io.BytesIO()
            # Every picture must differ: the cleaner skips one it has already processed.
            Image.new('RGB', (64, 64), tuple(os.urandom(3))).save(data, 'PNG')
            photos.append((io.BytesIO(data.getvalue()), name))
        response = self.client.post('/api/batch_clean_upload', headers=self.headers, data={'files': photos}, buffered=True)
        response.close()
        return json.loads(response.text.strip().splitlines()[-1][6:])

    def test_cleaned_files_keep_their_names(self):
        folder = self.root / 'Exports' / 'Cleaned files'
        one = self.clean('portrait.png')
        self.assertEqual(Path(one['output_path']), folder / 'portrait.png')
        many = Path(self.clean('a.png', 'b.png')['output_path'])
        self.assertEqual(many.parent, folder)
        self.assertEqual(sorted(p.name for p in many.iterdir()), ['a.png', 'b.png'])
        self.assertEqual([p for p in self.root.iterdir() if p.name.startswith('.uploads-')], [])
        self.assertEqual([p for p in folder.iterdir() if p.is_dir() and p.name.startswith('.')], [])
        self.assertEqual({row['platform'] for row in self.history()}, {'Cleaned files'})

    def test_captions_export_lands_in_exports(self):
        clip = self.video(self.root / 'TikTok' / 'dancer' / 'Song video.mp4', 2)
        project = self.client.post('/api/captions', headers=self.headers, data={'path': str(clip)}).json
        project = self.wait(project['id'])
        project['cues'] = [dict(start=0.1, end=1.0, text='Hello', words=[])]
        self.assertEqual(self.client.put('/api/captions/' + project['id'], headers=self.headers, json=project).status_code, 200)
        for preview in (True, False):
            self.client.post(f"/api/captions/{project['id']}/render", headers=self.headers, json={'preview': preview, 'force_cpu': True})
            project = self.wait(project['id'])
            self.assertEqual('last_export_path' in project, not preview)
        saved = project['last_export_path']
        self.assertEqual(Path(saved), self.root / 'Exports' / 'Captions Studio' / 'Song video.mp4')
        self.assertIn('Exports > Captions Studio', project['status'])
        self.assertEqual(self.gallery()[saved]['place'], 'Captions Studio')
        listed = next(p for p in self.client.get('/api/captions').json if p['id'] == project['id'])
        self.assertEqual((listed['last_export_path'], listed['lines'], listed['state']), (saved, 1, 'ready'))
        os.remove(saved)  # The project's own copy survives.
        self.assertTrue((self.root / 'Caption Projects' / project['id'] / project['last_render']).is_file())
        listed = next(p for p in self.client.get('/api/captions').json if p['id'] == project['id'])
        self.assertEqual(listed['last_export_path'], '')

    def wait(self, pid):
        deadline = time.time() + 60
        while time.time() < deadline:
            data = self.client.get('/api/captions/' + pid).json
            if data['state'] != 'busy':
                self.assertEqual(data['state'], 'ready', data['status'])
                return data
            time.sleep(.05)
        self.fail('Timed out')


if __name__ == '__main__':
    unittest.main()
