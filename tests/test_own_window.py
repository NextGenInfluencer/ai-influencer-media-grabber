"""The app's own window: which links it shows, where it opens, and what X and Exit do with it."""
import ctypes
import json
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

ROOT = Path(__file__).resolve().parents[1]


class CloseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Path(folder.name) / 'app_settings.json'
        self.work = []
        self.control = app_exit.ExitControl(self.settings, lambda: list(self.work), MagicMock(side_effect=self.work.clear),
                                            MagicMock(), open_window=MagicMock())
        self.control.question, self.control.tray, self.control.windows = MagicMock(), MagicMock(), MagicMock()
        self.control.windows.processes.return_value = []
        self.own = self.control.own = MagicMock()
        self.page(0, False)
        ended = patch.object(app_exit.os, '_exit')
        self.ended = ended.start()
        self.addCleanup(ended.stop)

    def page(self, waiting, unsaved):
        # This page does not draw the question itself, so the Windows dialog asks.
        self.own.run_script.side_effect = lambda script: [waiting, unsaved] if script == app_exit.PAGE_STATE else False

    def click_x(self, answer, remember=False):
        self.control.question.ask.return_value = (answer, remember)
        self.control.close_clicked()

    def test_cancel_changes_nothing(self):
        self.click_x('cancel', True)
        self.own.hide.assert_not_called()
        self.own.show.assert_not_called()
        self.ended.assert_not_called()
        self.assertFalse(self.settings.exists())
        self.assertEqual(self.control.question.ask.call_args.args[4], self.own.hwnd)

    def test_keep_running_hides_the_window(self):
        self.click_x('keep', True)
        self.own.hide.assert_called_once()
        self.control.close_clicked()
        self.control.question.ask.assert_called_once()  # remembered
        self.assertEqual(self.own.hide.call_count, 2)
        self.ended.assert_not_called()

    def test_exit_writes_the_page_choices_and_ends(self):
        self.click_x('exit')
        self.own.close.assert_called()
        self.ended.assert_called_with(0)

    def test_remembered_exit_still_asks_when_something_would_be_lost(self):
        app_exit.save_choice(self.settings, 'exit')
        for waiting, unsaved, words in ((2, False, '2 links still waiting'), (0, True, 'changes that are not saved')):
            self.page(waiting, unsaved)
            self.click_x('cancel')
            self.assertIn(words, self.control.question.ask.call_args.args[1])
        self.ended.assert_not_called()
        self.page(0, False)
        self.control.question.ask.reset_mock()
        self.control.close_clicked()
        self.control.question.ask.assert_not_called()
        self.ended.assert_called_with(0)

    def test_exit_from_the_icon_asks_about_unsaved_captions(self):
        self.page(0, True)
        self.control.question.ask.return_value = ('keep', False)
        self.control.exit_from_tray()
        self.ended.assert_not_called()

    def test_page_that_does_not_answer_does_not_block_x(self):
        self.own.run_script.side_effect = lambda script: None
        self.assertEqual(self.control.page_state(), (0, False))

    def test_page_asks_in_the_apps_own_style(self):
        shown = {}

        def page(script):
            if script == app_exit.PAGE_STATE:
                return [0, True]
            if 'showExitQuestion' in script:
                shown.update(json.loads(re.search(r'showExitQuestion\((\{.*\})\)', script)[1]))
                threading.Timer(0.1, self.control.answered, [shown['id'], 'keep', True]).start()
                return True

        self.own.run_script.side_effect = page
        self.control.close_clicked()
        self.control.question.ask.assert_not_called()
        self.own.hide.assert_called_once()
        self.assertTrue(shown['remember'])
        self.assertIn('not saved', shown['lines'][0])
        self.assertEqual(app_exit.load_choice(self.settings), 'keep')
        self.assertFalse(self.control.answered(shown['id'], 'exit'))  # an old question cannot end the app

    def test_lost_question_is_asked_again(self):
        open_now = [True]
        self.own.run_script.side_effect = lambda script: [0, False] if script == app_exit.PAGE_STATE else open_now[0]
        first = threading.Thread(target=self.control.close_clicked)
        first.start()
        while not self.control._in_page:
            time.sleep(0.01)
        self.control.close_clicked()  # the question is on screen: nothing more happens
        self.control.question.ask.assert_not_called()
        open_now[0] = None  # frozen
        self.control.question.ask.return_value = ('cancel', False)
        self.control.close_clicked()
        first.join(5)
        self.assertFalse(first.is_alive())
        self.control.question.ask.assert_called_once()

    def test_other_programs_can_end_an_idle_app(self):
        self.page(0, True)
        self.control.question.ask.return_value = ('cancel', False)
        self.control.end_asked()
        self.control.question.ask.assert_called_once()
        self.ended.assert_not_called()
        self.page(0, False)
        self.control.end_asked()
        self.ended.assert_called_with(0)

    def test_x_is_ignored_while_the_app_ends(self):
        self.control.ending = True
        self.click_x('cancel')
        self.control.question.ask.assert_not_called()

    def test_opening_keeps_the_page_unless_a_screen_is_wanted(self):
        self.control.show_window()
        self.control.show_window('/captions?project=abc')
        self.control.show_window(title='Media Grabber')
        self.assertEqual([call.args[0] for call in self.own.show.call_args_list], [None, '/captions?project=abc', '/'])
        self.control.open_window.assert_not_called()

    def test_browser_takes_over_when_the_window_fails(self):
        self.control.windows.app_windows.return_value = []
        self.control.use_browser()
        self.assertIsNone(self.control.own)
        self.control.open_window.assert_called_once_with('/')

    def test_window_place_and_answer_share_one_file(self):
        app_exit.save_choice(self.settings, 'keep')
        app_exit.save_setting(self.settings, 'window', {'rect': [1, 2, 3, 4], 'maximized': False})
        self.assertEqual(app_exit.load_choice(self.settings), 'keep')
        self.assertEqual(app_exit.load_settings(self.settings)['window']['rect'], [1, 2, 3, 4])


class PageTests(unittest.TestCase):
    def test_choices_are_handed_to_both_pages(self):
        with patch.object(app_local, 'load_settings', return_value={'preferred_video_quality': '</script>720'}):
            client = app_local.app.test_client()
            for address in ('/', '/captions'):
                page = client.get(address).get_data(as_text=True)
                self.assertIn('mg.choicesTakenOver', page)
                self.assertIn(r'"preferred_video_quality": "\u003c/script\u003e720"', page)

    def test_loader_is_shipped_with_its_license(self):
        from safe_update import release_files
        shipped = release_files(ROOT)
        for name in ('own_window.py', 'one_copy.py', 'assets/webview2/WebView2Loader.dll', 'assets/webview2/LICENSE.txt'):
            self.assertIn(name, shipped)


@unittest.skipUnless(os.name == 'nt', 'Windows only')
class WindowTests(unittest.TestCase):
    HOME = 'http://127.0.0.1:5000'

    def test_only_own_pages_stay_in_the_window(self):
        from own_window import link_kind
        for link in ('/', '/captions', '/api/x?download=1'):
            self.assertEqual(link_kind(self.HOME + link, self.HOME), 'app')
        for link in ('https://github.com/a', 'http://127.0.0.1:5001/', 'http://127.0.0.1:5000.example.com/', 'http://127.0.0.1:5000@example.com/'):
            self.assertEqual(link_kind(link, self.HOME), 'web')
        for link in ('file:///C:/a.exe', 'javascript:alert(1)', 'ms-settings:', 'C:\\a.exe', '', 'http://[bad'):
            self.assertEqual(link_kind(link, self.HOME), '')

    def test_outside_pages_never_load(self):
        import own_window as own
        window = own.OwnWindow('t', self.HOME, '', '', '', None, None, None)
        window._environment = 'environment'
        for link, inside in ((self.HOME + '/captions', True), ('https://example.com/', False), ('http://127.0.0.1:1/', False)):
            with patch.object(own, 'get_text', return_value=link), patch.object(own, 'get'), patch.object(own, 'put') as put, \
                    patch.object(own, 'call') as call, patch.object(own.os, 'startfile') as outside:
                window._navigation(None, 'details')
                self.assertEqual(put.called, not inside)      # cancelled
                self.assertEqual(outside.called, not inside)  # opened in the normal browser
                put.reset_mock()
                window._outside_page(None, 'details')
                self.assertEqual(put.called, not inside)      # and answered with "no content"
                self.assertEqual(call.called, not inside)
                outside.reset_mock()
                window._new_window(None, 'details')
                self.assertTrue(put.called)                   # never a second window
                self.assertEqual(outside.called, not inside)

    def test_damaged_places_are_ignored(self):
        from own_window import usable_placement
        self.assertEqual(usable_placement({'rect': [1, 2, 900, 700], 'maximized': True}), ([1, 2, 900, 700], True))
        for saved in (None, {}, {'rect': 'abcd'}, {'rect': [1, 2, 3]}, {'rect': [5, 5, 6, 6]}, {'rect': [0, 0, 10**9, 900]}, [1]):
            self.assertIsNone(usable_placement(saved))

    def test_com_object_answers_only_for_what_it_is(self):
        import own_window as own
        seen = []
        handler = own.Handler(own.NEW_WINDOW, lambda sender, details: seen.append((sender, details)))
        self.assertEqual(own.query(handler.pointer, own.NEW_WINDOW), handler.pointer)
        with self.assertRaises(OSError):
            own.query(handler.pointer, own.PROCESS_FAILED)
        own.call(handler.pointer, 3, 11, 22, types=(ctypes.c_void_p, ctypes.c_void_p))
        self.assertEqual(seen, [(11, 22)])
        broken = own.Handler(own.NEW_WINDOW, lambda *_: 1 / 0)
        own.call(broken.pointer, 3, 1, 2, types=(ctypes.c_void_p, ctypes.c_void_p))  # an error never reaches WebView2

    def test_window_opens_hidden_and_x_only_asks(self):
        import own_window as own
        import win_desktop
        asked, ended = threading.Event(), threading.Event()
        with tempfile.TemporaryDirectory() as folder:
            window = own.OwnWindow('Media Grabber unit test', self.HOME, folder, folder, str(ROOT / 'assets/app_icon.ico'),
                                   asked.set, ended.set, lambda: None)
            self.assertTrue(window.start())
            self.assertFalse(window.visible())
            win_desktop.PostMessage(window.hwnd, own.WM_SYSCOMMAND, own.SC_CLOSE, 0)
            self.assertTrue(asked.wait(5))
            self.assertFalse(ended.is_set())
            win_desktop.PostMessage(window.hwnd, win_desktop.WM_CLOSE, 0, 0)
            self.assertTrue(ended.wait(5))
            self.assertIsNone(window.run_script('1'))
            window.close()
        self.assertEqual(own.webview_version(folder), '')  # no loader there


if __name__ == '__main__':
    unittest.main()
