"""Closing the window, the exit question, the icon by the clock and "Download copied link"."""
import os
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import tests._isolation
import app_exit
import app_local
import quick_download
from ai_core import engines

ROOT = Path(__file__).resolve().parents[1]
AT_WORK = 'a download'


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


class WindowTrackerTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pages = app_exit.WindowTracker(self.clock)

    def after(self, seconds, window=False):
        self.clock.now += seconds
        return self.pages.closed(window)

    def test_closed_window_is_reported_at_once_and_only_once(self):
        self.assertFalse(self.after(60))  # nothing was ever open
        self.pages.beat('a', 1, waiting=3, place='/#settings')
        self.assertFalse(self.after(1, window=True))
        self.assertTrue(self.after(0.1))
        self.assertEqual((self.pages.waiting, self.pages.place), (3, '/#settings'))
        self.pages.leave('a', 5, place='/#gallery')  # the goodbye can arrive after the window is gone
        self.assertEqual(self.pages.place, '/#gallery')
        self.pages.beat('a', 4)
        self.assertFalse(self.pages.is_open())
        self.assertFalse(self.after(60))

    def test_goodbye_before_the_window_is_gone(self):
        self.pages.beat('a', 1)
        self.assertFalse(self.after(1, window=True))
        self.pages.leave('a', 2, waiting=2)
        self.assertFalse(self.after(30, window=True))  # reload or another screen: same window
        self.assertTrue(self.after(0.1))
        self.assertEqual(self.pages.waiting, 2)

    def test_browser_tab_keeps_the_app_open(self):
        self.pages.beat('window', 1)
        self.pages.beat('tab', 1, tab=True)
        self.assertFalse(self.after(1, window=True))
        self.assertFalse(self.after(30))
        self.pages.leave('tab', 2)
        self.assertFalse(self.after(1))
        self.assertTrue(self.after(1.5))

    def test_reloading_a_browser_tab(self):
        self.pages.beat('a', 1, tab=True)
        self.pages.leave('a', 2)
        self.pages.loading()
        self.assertFalse(self.after(5))  # slow to load
        self.pages.beat('b', 1, tab=True)
        self.assertFalse(self.after(3600))  # silence is not a close
        self.pages.leave('b', 2)
        self.pages.loading()
        self.assertTrue(self.after(11))  # it never came back

    def test_late_heartbeat_does_not_reopen_a_closed_page(self):
        self.pages.beat('a', 1)
        self.pages.leave('a', 3)
        self.pages.beat('a', 2)
        self.assertFalse(self.pages.is_open())
        self.pages.beat('a', 4)  # came back with the browser's Back button
        self.assertTrue(self.pages.is_open())

    def test_only_own_screens_are_opened_again(self):
        for place in ('/', '/#settings', '/captions', '/captions?project=ab12-c'):
            self.assertEqual(app_exit.safe_place(place), place)
        for place in (None, 5, 'https://example.com', '//example.com', '/captions?import=C:/a.mp4', '/api/shutdown', '/#a b', '/ --flag'):
            self.assertEqual(app_exit.safe_place(place), '/')


class ExitControlTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Path(folder.name) / 'app_settings.json'
        self.work = []
        self.control = app_exit.ExitControl(self.settings, lambda: list(self.work), MagicMock(side_effect=self.work.clear),
                                            MagicMock(), open_window=MagicMock())
        self.control.question = MagicMock()
        self.control.tray = MagicMock()
        self.control.windows = MagicMock()
        self.control.windows.app_windows.return_value = []
        self.control.windows.window_process.side_effect = \
            lambda hwnd: 9 if hwnd in self.control.windows.app_windows.return_value else 0
        self.control.windows.processes.return_value = []
        ended = patch.object(app_exit.os, '_exit')
        self.ended = ended.start()
        self.addCleanup(ended.stop)

    def answer(self, leave, remember=False):
        self.control.question.ask.return_value = (leave if isinstance(leave, str) else 'exit' if leave else 'keep', remember)

    def test_keep_running_and_remember(self):
        self.answer(False, True)
        self.control.window_closed()
        self.ended.assert_not_called()
        self.assertEqual(app_exit.load_choice(self.settings), 'keep')
        self.control.window_closed()
        self.control.question.ask.assert_called_once()

    def test_exit_and_remember(self):
        self.answer(True, True)
        self.control.window_closed()
        self.ended.assert_called_with(0)
        self.control.tray.remove.assert_called()
        self.assertEqual(app_exit.load_choice(self.settings), 'exit')

    def test_answer_is_not_saved_unless_asked(self):
        self.answer(False)
        self.control.window_closed()
        self.assertFalse(self.settings.exists())

    def test_remembered_exit_still_warns_about_running_work(self):
        app_exit.save_choice(self.settings, 'exit')
        self.work.append(AT_WORK)
        self.answer(False)
        self.control.window_closed()
        self.ended.assert_not_called()
        _, text, checkbox, cancel, _ = self.control.question.ask.call_args.args
        self.assertIn('Still running: a download. Exiting stops it.', text)
        self.assertIsNone(checkbox)
        self.assertTrue(cancel)
        self.answer(True)
        self.control.window_closed()
        self.control.cancel.assert_called()
        self.ended.assert_called_with(0)

    def test_tray_exit_asks_only_when_busy(self):
        self.control.exit_from_tray()
        self.control.question.ask.assert_not_called()
        self.ended.assert_called_with(0)

    def test_tray_exit_when_busy(self):
        self.work.append(AT_WORK)
        self.answer(False)
        self.control.exit_from_tray()
        self.ended.assert_not_called()

    def test_staying_on_unsaved_changes_stops_the_exit(self):
        self.control.windows.app_windows.return_value = [1]
        self.control.pages.last_beat = time.monotonic() + 60
        self.assertFalse(self.control.exit())
        self.control.cancel.assert_not_called()
        self.ended.assert_not_called()
        self.assertFalse(self.control.ending)

    def test_last_heartbeat_of_a_closing_page_does_not_stop_the_exit(self):
        self.control.windows.app_windows.return_value = [1]
        with patch.object(app_exit.time, 'sleep', side_effect=lambda seconds: seconds > 1 and self.windows()):
            self.control.pages.last_beat = time.monotonic() + 60
            self.control.exit()
        self.ended.assert_called_with(0)

    def windows(self, *found):
        self.control.windows.app_windows.return_value = list(found)

    def test_cancel_opens_the_same_screen_and_saves_nothing(self):
        self.control.pages.beat('a', 1, place='/captions?project=abc')
        self.answer('cancel', True)
        self.control.window_closed()
        self.control.open_window.assert_called_once_with('/captions?project=abc')
        self.assertFalse(self.settings.exists())
        self.ended.assert_not_called()

    def test_question_that_goes_away_by_itself_changes_nothing(self):
        self.answer('dismissed')
        self.control.window_closed()
        self.control.open_window.assert_not_called()
        self.ended.assert_not_called()

    def test_many_clicks_open_one_window(self):
        threads = [threading.Thread(target=self.control.show_window) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.control.open_window.assert_called_once()
        self.windows(4)
        self.control._look()
        self.control.windows.bring_forward.assert_called_once_with(4)
        self.control.show_window()
        self.control.open_window.assert_called_once()

    def test_window_that_never_came_can_be_opened_again(self):
        self.control.show_window()
        with patch.object(app_exit.time, 'monotonic', return_value=time.monotonic() + app_exit.START_LIMIT + 1):
            self.control.show_window()
        self.assertEqual(self.control.open_window.call_count, 2)

    def test_window_stays_known_while_its_title_changes(self):
        self.windows(4)
        self.assertEqual(self.control.app_windows(), [4])
        self.control.windows.app_windows.return_value = []
        self.control.windows.window_process.side_effect = lambda hwnd: 9
        self.assertEqual(self.control.app_windows(), [4])
        self.control.windows.window_process.side_effect = lambda hwnd: 8  # the number now belongs to another program
        self.assertEqual(self.control.app_windows(), [])

    def test_link_needs_the_download_screen(self):
        self.windows(4)
        self.control.windows.app_windows.side_effect = lambda titles: [4] if len(titles) == 2 else []
        self.control.page_titles = ('Media Grabber', 'Captions')
        self.control.show_window(title='Media Grabber')
        self.control.show_window(title='Media Grabber')
        self.control._look()
        self.control.show_window(title='Media Grabber')
        self.control.open_window.assert_called_once_with('/')

    def test_exit_goes_on_when_a_step_fails(self):
        self.control.cancel.side_effect = OSError('no')
        self.control.release.side_effect = OSError('no')
        self.control.exit()
        self.ended.assert_called_with(0)

    def test_time_limit_ends_with_the_exit(self):
        with patch.object(app_exit, 'HARD_LIMIT', 0.2):
            self.control.exit()
            self.ended.reset_mock()
            time.sleep(0.5)
        self.ended.assert_not_called()

    def test_open_brings_the_window_forward_or_opens_one(self):
        self.control.show_window()
        self.control.open_window.assert_called_once()
        self.control.windows.app_windows.return_value = [7]
        self.control.show_window()
        self.control.windows.bring_forward.assert_called_once_with(7)

    def test_unknown_or_broken_choice_means_ask(self):
        self.assertEqual(app_exit.load_choice(self.settings), 'ask')
        self.settings.write_text('{"on_close": "explode"}', encoding='utf-8')
        self.assertEqual(app_exit.load_choice(self.settings), 'ask')
        with self.assertRaises(ValueError):
            app_exit.save_choice(self.settings, 'explode')

    def test_question_mentions_links_that_wait(self):
        self.assertIn('1 link still waiting', app_exit.question_text([], 1))
        self.assertIn('Exiting stops them', app_exit.question_text(['a', 'b']))


class HelperTests(unittest.TestCase):
    TREE = [(10, 1, 'python.exe'), (11, 10, 'ffmpeg-win-x86_64-v7.1.exe'), (12, 10, 'python.exe'), (13, 12, 'node.exe'),
            (20, 10, 'chrome.exe'), (21, 20, 'python.exe'), (22, 10, 'explorer.exe'), (23, 10, 'vlc.exe'),
            (24, 10, 'ollama.exe'), (30, 1, 'ffmpeg.exe')]

    def test_only_own_helpers_are_stopped(self):
        self.assertEqual(sorted(app_exit.helpers_to_stop(self.TREE, 10)), [11, 12, 13])

    def test_reused_process_numbers_are_not_children(self):
        self.assertEqual(app_exit.helpers_to_stop(self.TREE, 10, lambda pid, parent: pid != 12), [11])

    @unittest.skipUnless(os.name == 'nt', 'Windows only')
    def test_real_child_process(self):
        import subprocess
        import sys
        import win_desktop
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        found = app_exit.helpers_to_stop(win_desktop.processes(), os.getpid(), win_desktop.really_child)
        self.assertIn(child.pid, found)
        win_desktop.stop_process(child.pid)
        self.assertEqual(child.wait(10), 1)


class OllamaTests(unittest.TestCase):
    def test_only_models_this_app_used_are_unloaded(self):
        engine = engines.OllamaEngine()
        with patch.object(engine, 'loaded_models', return_value=['gemma:4b', 'other:latest', 'mine:latest']) as loaded, \
                patch.object(engine, 'unload') as unload:
            engine.unload_used()
            loaded.assert_not_called()
            engine.used.update({'mine', 'gone:1b'})
            engine.unload_used()
        self.assertEqual([call.args[0] for call in unload.call_args_list], ['mine:latest'])


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_local.app.test_client()
        page = self.client.get('/').get_data(as_text=True)
        self.headers = {'X-Media-Token': re.search(r'name="media-token" content="([^"]+)"', page)[1]}
        pages = patch.object(app_local.exit_control, 'pages', app_exit.WindowTracker())
        pages.start()
        self.addCleanup(pages.stop)

    def post(self, path, **data):
        return self.client.post(path, json=data, headers=self.headers)

    def test_heartbeat_registers_and_leaves(self):
        self.post('/api/heartbeat', id='p', n=1, page='home')
        self.assertTrue(app_local.exit_control.pages.is_open())
        self.post('/api/heartbeat', id='p', n=2, page='home', leaving=True)
        self.assertFalse(app_local.exit_control.pages.is_open())
        self.assertEqual(self.client.post('/api/heartbeat', headers=self.headers).status_code, 200)

    def test_link_goes_to_the_download_screen_once(self):
        with patch.object(app_local.exit_control, 'show_window') as show:
            app_local.fill_in_link('https://www.tiktok.com/@someone')
        show.assert_called_once_with(title=app_local.APP_TITLE)
        self.assertNotIn('link', self.post('/api/heartbeat', id='c', n=1, page='other').get_json())
        self.assertEqual(self.post('/api/heartbeat', id='p', n=1, page='home').get_json()['link'], 'https://www.tiktok.com/@someone')
        self.assertIsNone(self.post('/api/heartbeat', id='p', n=2, page='home').get_json()['link'])

    def test_shortcut_can_open_the_window_without_a_session(self):
        stranger = app_local.app.test_client()
        with patch.object(app_local.exit_control, 'show_window') as show:
            self.assertEqual(stranger.post('/api/open_window').status_code, 200)
            show.assert_called_once_with()
            self.assertEqual(stranger.get('/api/open_window').status_code, 405)
            for headers in ({'Origin': 'https://example.com'}, {'Origin': 'null'}, {'Host': 'example.com'}):
                self.assertEqual(stranger.post('/api/open_window', headers=headers).status_code, 403)
            show.assert_called_once()

    def test_shortcut_sees_that_the_app_is_closing(self):
        with patch.object(app_local.exit_control, 'ending', True):
            self.assertEqual(self.client.get('/api/health_check').status_code, 503)

    def test_captions_open_again_without_a_session(self):
        page = app_local.app.test_client().get('/captions')
        self.assertEqual(page.status_code, 200)
        self.assertRegex(page.get_data(as_text=True), r'media-token" content="[0-9a-f]{32}"')

    def test_only_known_preferences_are_copied(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app_local, 'PREFERENCES_FILE', os.path.join(folder, 'p.json')):
            sent = {'setting_browser': 'firefox', 'captionStyle': '{}', 'mg.notice.download_copyright': '1', 'token': 'x',
                    'setting_password': 'x', 'preferred_video_quality': 5}
            self.assertEqual(self.post('/api/preferences', **sent).get_json()['saved'], 3)
            saved = app_exit.read_json_with_recovery(app_local.PREFERENCES_FILE, dict)
            self.assertEqual(sorted(saved), ['captionStyle', 'mg.notice.download_copyright', 'setting_browser'])
            self.post('/api/preferences')
            self.assertEqual(app_exit.read_json_with_recovery(app_local.PREFERENCES_FILE, dict), saved)
            self.assertEqual(self.client.post('/api/preferences', json=[1], headers=self.headers).status_code, 400)

    def test_close_choice(self):
        self.assertEqual(self.post('/api/close_choice', choice='keep').get_json()['choice'], 'keep')
        self.assertEqual(self.client.get('/api/close_choice').get_json()['choice'], 'keep')
        self.assertEqual(self.post('/api/close_choice', choice='no').status_code, 400)
        self.post('/api/close_choice', choice='ask')

    def test_shutdown_needs_a_yes_to_stop_work(self):
        done = threading.Event()
        with patch.object(app_local, 'running_work', return_value=[AT_WORK]), \
                patch.object(app_local.exit_control, 'exit', side_effect=done.set):
            refused = self.post('/api/shutdown')
            self.assertEqual((refused.status_code, refused.get_json()['work']), (409, [AT_WORK]))
            self.assertEqual(self.post('/api/shutdown', stop_work=True).status_code, 200)
            self.assertTrue(done.wait(5))

    def test_running_work_sees_model_downloads_and_tool_updates(self):
        self.assertEqual(app_local.running_work(), [])
        self.assertEqual(app_local.tray_tip(), app_local.APP_TITLE)
        with patch('ai_core.models._downloads_running', return_value=True):
            self.assertEqual(app_local.running_work(), ['an AI model download'])
            self.assertEqual(app_local.tray_tip(), 'Media Grabber: downloading')
        with app_local._maintenance_lock:
            self.assertEqual(app_local.running_work(), ['an update of the download tools'])
            self.assertEqual(app_local.tray_tip(), 'Media Grabber: working')

    def test_download_goes_on_when_the_window_closes(self):
        running, finish = threading.Event(), threading.Event()

        def slow(*args, **kwargs):
            running.set()
            finish.wait(5)
            raise RuntimeError('end of test')

        with patch.object(app_local.yt_dlp, 'YoutubeDL', side_effect=slow):
            stream = self.post('/api/download', url='https://example.com/v', task_id='goes-on').response
            next(iter(stream))
            next(iter(stream))
            self.assertTrue(running.wait(5))
            stream.close()
            self.assertEqual(app_local.running_work(), [AT_WORK])
            self.assertFalse(app_local.cancel_flags['goes-on'])
            app_local.stop_all_work()
            self.assertTrue(app_local.cancel_flags['goes-on'])
            finish.set()
            deadline = time.monotonic() + 10
            while app_local.running_work() and time.monotonic() < deadline:
                time.sleep(0.05)
        self.assertEqual(app_local.running_work(), [])

    def test_cleaning_goes_on_when_the_window_closes(self):
        finished, go_on = threading.Event(), threading.Event()

        def work():
            yield 'one'
            go_on.wait(5)
            yield 'two'

        stream = app_local.keep_going(work(), finished.set)
        self.assertEqual(next(stream), 'one')
        del stream
        go_on.set()
        self.assertTrue(finished.wait(5))


@unittest.skipUnless(os.name == 'nt', 'Windows only')
class OneCopyTests(unittest.TestCase):
    def test_second_copy_gives_up_until_the_first_has_ended(self):
        import subprocess
        import sys
        code = 'import one_copy; print(one_copy.claim(0.2), flush=True); import sys; sys.stdin.read()'
        environment = {**os.environ, 'MEDIA_GRABBER_PORT': '5971'}

        def start():
            process = subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, env=environment, text=True,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            self.addCleanup(process.communicate)
            return process, process.stdout.readline().strip()

        first, answer = start()
        self.assertEqual(answer, 'True')
        self.assertEqual(start()[1], 'False')
        first.communicate('\n')
        self.assertEqual(start()[1], 'True')


class CopiedLinkTests(unittest.TestCase):
    def test_sorting(self):
        for link in ('https://www.instagram.com/reel/ABC/', 'https://www.instagram.com/p/ABC/?img_index=2',
                     'https://www.tiktok.com/@a/video/123', 'https://vm.tiktok.com/ZM123/', 'https://youtu.be/abc',
                     'https://www.youtube.com/shorts/abc', 'https://www.youtube.com/watch?v=abc&list=PL1',
                     ' https://x.com/a/status/1\r\n'):
            self.assertEqual(quick_download.sort_link(link), ('single', link.strip()))
        for link in ('https://www.instagram.com/someone/', 'https://www.tiktok.com/@someone',
                     'https://www.youtube.com/@someone', 'https://www.youtube.com/playlist?list=PL1'):
            self.assertEqual(quick_download.sort_link(link)[0], 'collection')
        for text in ('', None, 'hello', 'www.example.com', 'ftp://example.com/a', 'https://a.com https://b.com',
                     'https://a.com\nhttps://b.com', 'file:///C:/a', 'http://localhost/a', 'http://127.0.0.1:5000/',
                     'https://me:secret@example.com/', 'https://[bad', 'https://example.com/' + 'a' * 3000):
            self.assertEqual(quick_download.sort_link(text), (None, ''))

    def test_hidden_collections(self):
        self.assertTrue(quick_download.is_one_post('https://www.tiktok.com/@a/video/123'))
        self.assertFalse(quick_download.is_one_post('https://vm.tiktok.com/ZM123/'))
        self.assertTrue(quick_download.has_many({'entries': iter(range(50))}))
        self.assertFalse(quick_download.has_many({'entries': [1, 2, 3]}))
        self.assertFalse(quick_download.has_many({'id': 'one'}))

    def test_messages(self):
        message = quick_download.result_message
        self.assertEqual(message({'done': True, 'saved_count': 1}), ('Download finished', 'Saved 1 file.'))
        self.assertEqual(message({'done': True, 'saved_count': 4}), ('Download finished', 'Saved 4 files.'))
        self.assertEqual(message({'done': True, 'saved_count': 0, 'already_saved': 1})[0], 'Already downloaded')
        self.assertEqual(message({'error': 'Finished with 1 failed item(s): ERROR: [TikTok] 123: Video not available'}),
                         ('Download failed', '123: Video not available'))
        self.assertEqual(message({'error': 'Cancelled by user'})[0], 'Download stopped')
        self.assertLessEqual(len(message({'error': 'x' * 900})[1]), 200)

    def run_link(self, text, answer=None, many=False):
        with patch.object(app_local.exit_control, 'notify') as notify, patch.object(app_local, 'fill_in_link') as fill, \
                patch.object(app_local, 'leads_to_many', return_value=many), \
                patch.object(app_local, 'start_download', return_value=answer) as start:
            app_local.download_copied_link(text)
        return [call.args for call in notify.call_args_list], fill, start

    def test_single_post_downloads_and_reports(self):
        stream = MagicMock(response=['data: {"status": "x"}\n\n', ': working\n\n', 'data: {"done": true, "saved_count": 2}\n\n'])
        messages, fill, start = self.run_link('https://youtu.be/abc', stream)
        self.assertEqual(messages, [('Download started', 'youtu.be'), ('Download finished', 'Saved 2 files.')])
        self.assertEqual(start.call_args.args[0]['processing_options'], quick_download.DEFAULT_OPTIONS)
        fill.assert_not_called()

    def test_collections_open_the_app_instead(self):
        for text, many in (('https://www.tiktok.com/@someone', False), ('https://soundcloud.com/a/sets/b', True)):
            _, fill, start = self.run_link(text, many=many)
            fill.assert_called_once_with(text)
            start.assert_not_called()

    def test_no_link_and_repeated_click(self):
        messages, _, start = self.run_link('my private note')
        self.assertEqual(messages[0][0], 'No link copied')
        self.assertNotIn('private', str(messages))
        with patch.dict(app_local.running_links, {'t': ['https://youtu.be/abc']}):
            messages, _, start = self.run_link('https://youtu.be/abc')
        self.assertEqual(messages, [])
        start.assert_not_called()

    def test_defaults_match_the_download_screen(self):
        page = (ROOT / 'templates' / 'index.html').read_text(encoding='utf-8')
        fields = {'forceH264': 'forceH264', 'extractFrame': 'extractFrame', 'aiBypass': 'aiBypass', 'identifySong': 'identifySong',
                  'transcribeAudio': 'transcribeAudio', 'burn_subtitles': 'burnSubtitles', 'export_subtitles': 'exportSubtitlesDownloader'}
        for option, field in fields.items():
            tag = re.search(rf'<input type="checkbox" id="{field}"[^>]*>', page)[0]
            self.assertEqual(' checked' in tag, quick_download.DEFAULT_OPTIONS[option], field)
        self.assertIn('<option value="max" selected>', page)


if __name__ == '__main__':
    unittest.main()
