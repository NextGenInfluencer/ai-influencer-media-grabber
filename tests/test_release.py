"""The version has one home, and the installer only ever deletes program files it once shipped."""
import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import tests._isolation
import app_local
import build_staging
from safe_update import _is_protected, release_files

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_version_and_name_come_from_one_place(self):
        script = (ROOT / 'installer.iss').read_text(encoding='utf-8-sig')
        self.assertEqual(build_staging.APP_VERSION, app_local.APP_VERSION)
        self.assertIn('OutputBaseFilename=Media-Grabber-v{#MyAppVersion}-Setup', script)
        self.assertEqual(build_staging.INSTALLER_NAME, f'Media-Grabber-v{app_local.APP_VERSION}-Setup')
        self.assertNotIn('#define MyAppVersion', script)
        self.assertIn(f'[v{app_local.APP_VERSION}]', (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'))

    def test_installer_deletes_only_retired_program_files(self):
        section = (ROOT / 'installer.iss').read_text(encoding='utf-8-sig').split('[InstallDelete]')[1].split('[Files]')[0]
        shipped = {name.lower() for name in release_files(ROOT)}
        retired = re.findall(r'Type: files; Name: "\{app\}\\([^"]+)"', section)
        self.assertTrue(retired)
        for name in retired:
            path = name.replace('\\', '/')
            self.assertNotIn('*', path)
            self.assertNotIn(path.lower(), shipped)
            self.assertFalse(_is_protected(path), path)
        for name in re.findall(r'Type: filesandordirs; Name: "\{app\}\\([^"]+)"', section):
            self.assertRegex(name, r'^python_runtime\\Lib\\site-packages\\(yt_dlp|yt_dlp_ejs|gallery_dl)(-\*\.dist-info)?$')

    def test_updates_keep_working_after_the_repository_is_renamed(self):
        for repo, accepted in (('NextGenInfluencer/ai-influencer-media-grabber', True),
                               ('NextGenInfluencer/media-grabber', True), ('someone/media-grabber', False)):
            release = {'has_update': True, 'latest_version': 'v99.0.0', 'error': None,
                       'zipball_url': f'https://api.github.com/repos/{repo}/zipball/v99.0.0'}
            response = MagicMock()
            response.__enter__.return_value = response
            response.iter_content.return_value = [b'zip-bytes']
            with self.subTest(repo=repo), patch.dict(app_local.app_updater_state), \
                    patch.object(app_local, 'fetch_latest_release', return_value=release), \
                    patch('requests.get', return_value=response) as get, patch('safe_update.stage_archive') as stage:
                app_local.run_ota_update_worker()
                self.assertEqual(get.called, accepted)
                self.assertEqual(stage.called, accepted)


if __name__ == '__main__':
    unittest.main()
