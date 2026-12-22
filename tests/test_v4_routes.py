"""Gallery, frame grab and Instagram profile routes, plus the routes removed with the AI creation tools."""
import tests._isolation  # Must precede application imports
from pathlib import Path
import subprocess
import tempfile
import unittest

import imageio_ffmpeg
from PIL import Image

import app_local


class TestV4Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (Path(__file__).resolve().parents[1] / 'audit_artifacts').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=tests._isolation.DATA_ROOT)
        cls.root = Path(cls.temp.name)
        cls.client = app_local.app.test_client()

        # Prime session and token
        cls.client.get('/')
        with cls.client.session_transaction() as session:
            cls.token = session['api_token']
            cls.headers = {'X-Media-Token': cls.token}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_gallery_lists_downloads_without_studio_fields(self):
        target = Path(app_local.DEFAULT_SAVE_DIR) / 'Instagram' / 'download_test999.mp4'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'fake-video-content')
        app_local.invalidate_gallery_cache()
        try:
            items = self.client.get('/api/gallery', headers=self.headers).json
            item = next(i for i in items if i['name'] == 'download_test999.mp4')
            self.assertNotIn('studio_type', item)
        finally:
            target.unlink(missing_ok=True)
            app_local.invalidate_gallery_cache()

    def test_grab_frame_saves_a_png_from_the_requested_time(self):
        source = Path(app_local.DEFAULT_SAVE_DIR) / 'grab source.mp4'
        source.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-v', 'error',
                        '-f', 'lavfi', '-i', 'color=red:s=64x48:d=1:r=10', '-f', 'lavfi', '-i', 'color=blue:s=64x48:d=1:r=10',
                        '-filter_complex', '[0][1]concat=n=2:v=1', str(source)], check=True)
        self.addCleanup(source.unlink, missing_ok=True)
        response = self.client.post('/api/grab_frame', json={'path': str(source), 'timestamp': '1.5'}, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.json)
        saved = Path(response.json['path'])
        self.addCleanup(saved.unlink, missing_ok=True)
        with Image.open(saved) as image:
            self.assertEqual(image.size, (64, 48))
            red, _, blue = image.convert('RGB').getpixel((30, 20))
        self.assertGreater(blue, red)

    def test_grab_frame_rejects_files_outside_the_library(self):
        response = self.client.post('/api/grab_frame', json={'path': '/etc/hostname', 'timestamp': 0}, headers=self.headers)
        self.assertGreaterEqual(response.status_code, 400)

    def test_removed_pages_and_routes_are_gone(self):
        rules = {rule.rule for rule in app_local.app.url_map.iter_rules()}
        for prefix in ('/studio', '/api/studio', '/api/copilot', '/api/characters', '/api/reference', '/api/lineage',
                       '/api/extract_prompt', '/api/helper_generate', '/api/ai/cloud', '/api/ai/gpu', '/api/pipeline'):
            with self.subTest(prefix=prefix):
                self.assertEqual([rule for rule in rules if rule.startswith(prefix)], [])

    def test_instagram_profile_detection_and_extraction(self):
        """Verify Instagram profile URL recognition and metadata extraction."""
        from download_support import is_instagram_profile_url, extract_instagram_username, extract_instagram_profile
        from unittest.mock import patch

        self.assertTrue(is_instagram_profile_url('https://www.instagram.com/j1aa11/'))
        self.assertTrue(is_instagram_profile_url('https://www.instagram.com/j1aa11/?hl=en'))
        self.assertTrue(is_instagram_profile_url('@_j1aa11'))
        self.assertTrue(is_instagram_profile_url('https://www.instagram.com/j1aa11/reels/'))
        self.assertFalse(is_instagram_profile_url('https://www.instagram.com/p/De6ogMclFBy/'))
        self.assertFalse(is_instagram_profile_url('https://www.instagram.com/reel/De6ogMclFBy/'))
        self.assertFalse(is_instagram_profile_url('https://www.youtube.com/watch?v=123'))

        self.assertFalse(is_instagram_profile_url('https://www.instagram.com/j1aa11/p/De6ogMclFBy/'))
        self.assertFalse(is_instagram_profile_url('https://www.instagram.com/j1aa11/reel/De6ogMclFBy/'))

        self.assertEqual(extract_instagram_username('https://www.instagram.com/j1aa11/'), 'j1aa11')
        self.assertEqual(extract_instagram_username('@_j1aa11'), '_j1aa11')
        self.assertEqual(extract_instagram_username('https://www.instagram.com/j1aa11/reels/'), 'j1aa11')

        # Listing goes through gallery-dl (mocked: no network) and returns a valid profile structure
        from types import SimpleNamespace
        completed = SimpleNamespace(returncode=0, stdout='[]', stderr='')
        with patch('download_support.subprocess.run', return_value=completed) as run:
            prof = extract_instagram_profile('https://www.instagram.com/j1aa11/', browser='firefox')
            self.assertTrue(prof.get('is_profile'))
            self.assertEqual(prof.get('username'), 'j1aa11')
            self.assertEqual(prof.get('platform'), 'instagram')
            self.assertIn('posts', prof)
            self.assertIn('--dump-json', run.call_args.args[0])


if __name__ == '__main__':
    unittest.main()
