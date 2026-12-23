"""When the app window closes: ask, keep running by the clock, or end everything.

``WindowTracker`` knows which app pages are open, ``ExitControl`` decides what to do when the last one
closes, and the Windows parts live in ``win_desktop.py``.
"""
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from download_support import read_json_with_recovery, write_json_with_backup

CHOICES = ('ask', 'keep', 'exit')
LOOK_EVERY = 0.1      # seconds between looks at the app windows; the question follows the X at this pace
CLOSE_GRACE = 2       # browser tabs only: a reload or the other screen registers again within this time
LOAD_GRACE = 10       # browser tabs only: a page was requested, so give it time to load
START_LIMIT = 10      # a window that was opened should be there by now; until then no second one is opened
CLEANUP_SECONDS = 5   # for jobs to stop and remove their unfinished files
HARD_LIMIT = 20       # exit even if a cleanup step hangs
HELPERS = ('ffmpeg', 'ffprobe', 'yt-dlp', 'gallery-dl', 'node', 'deno', 'python')


def safe_place(place):
    """A screen of this app that a window can be opened on, or '/'."""
    return place if isinstance(place, str) and re.fullmatch(r'/(#[\w-]{1,40})?|/captions(\?project=[\w-]{1,64})?', place) else '/'


class WindowTracker:
    """Which app pages are open, and in what.

    An app window that is gone means closed at once: reloading and changing screens keep the same window.
    Pages in a normal browser tab have no window of their own, so only their goodbye counts, after a short wait.
    Hidden pages may be silent for a minute, so silence never counts as closed.
    """

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._pages = {}   # page id -> {'waiting', 'tab'}
        self._left = {}    # page id -> number of its goodbye; an older heartbeat may arrive later
        self._empty_since = None
        self._loading_until = 0
        self._window_seen = False
        self.last_beat = 0
        self.waiting = 0   # links that were still waiting in the list of the page that closed last
        self.place = '/'   # the screen that was open last

    def beat(self, page_id, number=0, waiting=0, tab=False, place='/'):
        with self._lock:
            if number <= self._left.get(page_id, -1):
                return
            self._pages[page_id] = {'waiting': waiting, 'tab': tab}
            self._empty_since, self._loading_until = None, 0
            self.last_beat, self.place = self._clock(), safe_place(place)

    def leave(self, page_id, number=0, waiting=0, tab=False, place='/'):
        with self._lock:
            known = page_id in self._pages or page_id in self._left
            self._forget(page_id, max(number, self._left.get(page_id, -1)))
            if known:
                self.place = safe_place(place)
            if self._pages.pop(page_id, None) is not None and not self._pages:
                self._empty_since, self.waiting = self._clock(), waiting

    def _forget(self, page_id, number):
        self._left[page_id] = number
        while len(self._left) > 200:
            self._left.pop(next(iter(self._left)))

    def loading(self):
        """An app page was requested; it registers itself once it has loaded."""
        with self._lock:
            self._loading_until = self._clock() + LOAD_GRACE

    def is_open(self):
        with self._lock:
            return bool(self._pages)

    def closed(self, window_there=False):
        """True once, when the last window or tab is gone."""
        with self._lock:
            if window_there:
                self._window_seen = True
                return False
            if self._window_seen:
                self._window_seen = False
                gone = [key for key, page in self._pages.items() if not page['tab']]
                if gone:
                    self.waiting = sum(self._pages.pop(key)['waiting'] for key in gone)
                for key in gone:
                    self._forget(key, float('inf'))  # its last heartbeat may still be on the way
                if self._pages:
                    return False
                self._empty_since = None
                return True
            now = self._clock()
            if self._empty_since is None or now - self._empty_since < CLOSE_GRACE or now < self._loading_until:
                return False
            self._empty_since = None
            return True


_settings_lock = threading.Lock()


def load_settings(path):
    return read_json_with_recovery(path, dict, lambda value: isinstance(value, dict)) if os.path.exists(path) else {}


def save_setting(path, name, value):
    with _settings_lock:
        settings = load_settings(path)
        if settings.get(name) != value:
            write_json_with_backup(path, {**settings, name: value}, lambda data: isinstance(data, dict))


def load_choice(path):
    choice = load_settings(path).get('on_close')
    return choice if choice in CHOICES else 'ask'


def save_choice(path, choice):
    if choice not in CHOICES:
        raise ValueError('Choose ask, keep or exit.')
    save_setting(path, 'on_close', choice)


# Choices the pages keep in the browser. "setting_browser" is only which login to use, never the login itself.
PREFERENCE = re.compile(r'setting_(browser|conv[A-Za-z]{1,30}|burnSubtitles|exportSubtitlesDownloader|injectExif|forceH264'
                        r'|extractFrame|aiBypass|identifySong)|preferred_(video_quality|force_h264)|captionStyle'
                        r'|agy\.pipelineDefaults\.v1|mg\.notice\.[a-z_]{1,40}')


def save_preferences(path, values):
    """Keep a copy of the pages' choices in the app's folder, so another window can take them over."""
    if not isinstance(values, dict):
        raise ValueError('Expected the choices by name.')
    kept = {key: value for key, value in values.items()
            if PREFERENCE.fullmatch(key) and isinstance(value, str) and len(value) <= 20000}
    if kept:
        write_json_with_backup(path, kept, lambda value: isinstance(value, dict))
    return kept


def question_lines(work, waiting=0, unsaved=False):
    lines = []
    if work:
        lines.append(f'Still running: {", ".join(work)}. Exiting stops {"it" if len(work) == 1 else "them"}.')
    if waiting:
        lines.append(f'{waiting} link{"" if waiting == 1 else "s"} still waiting in the list will not start.')
    if unsaved:
        lines.append('Captions Studio has changes that are not saved. Exiting loses them.')
    lines.append('If you keep it running, it waits next to the clock, under the ^\u00a0arrow.')
    return lines


def question_text(*details):
    return '\n\n'.join(question_lines(*details))


def helpers_to_stop(processes, root, really_child=lambda pid, parent: True):
    """Helper programs started by ``root`` or by its helpers.

    Browsers, Explorer and media players opened from the app are left alone, with everything below them.
    """
    children = {}
    for pid, parent, name in processes:
        children.setdefault(parent, []).append((pid, name))
    found, look_at = [], [root]
    while look_at:
        parent = look_at.pop()
        for pid, name in children.get(parent, []):
            if pid != root and pid not in found and name.startswith(HELPERS) and really_child(pid, parent):
                found.append(pid)
                look_at.append(pid)
    return found


PAGE_STATE = '[window.waitingDownloads ? window.waitingDownloads() : 0, Boolean(window.hasUnsavedChanges && window.hasUnsavedChanges())]'


class ExitControl:
    """Connects the app's jobs with its windows, the exit question and the icon by the clock.

    ``work()`` lists what is running in words, ``cancel()`` stops it, ``release()`` frees AI models.
    ``windows`` is the ``win_desktop`` module, or None where there is no icon by the clock.
    """

    def __init__(self, settings_path, work, cancel, release, title='Media Grabber', page_titles=(), open_window=None):
        # open_window(place) starts the browser; everything that opens the app goes through show_window()
        self.settings_path = Path(settings_path)
        self.work, self.cancel, self.release = work, cancel, release
        self.title, self.page_titles, self.open_window = title, tuple(page_titles) or (title,), open_window
        self.pages = WindowTracker()
        self.windows = self.tray = self.question = None
        self.own = None            # the app's own window (own_window.OwnWindow), or None: a browser shows the app
        self.ending = False
        self._own_windows = {}      # window -> its process; a title can change while a page loads
        self._open_lock = threading.Lock()
        self._starting_until = 0
        self._before_start = set()
        self._exit_lock = threading.Lock()
        self._question_lock = threading.Lock()
        self._in_page = None       # the question that the page is showing now: {'id', 'done', 'answer'}

    # --- Icon and windows ---

    def start(self, icon_path, menu, tip):
        """Show the icon and watch the windows. ``menu`` is without Exit, ``tip()`` says what is running."""
        if os.name != 'nt':
            return
        import win_desktop
        self.windows = win_desktop
        self.question = win_desktop.Question(self.title, icon_path)
        self.tray = win_desktop.Tray(self.title, icon_path, [*menu, ('Exit', self.exit_from_tray)], self.show_window,
                                     self.end_now)
        self.tray.start()
        threading.Thread(target=self._watch, args=(tip,), name='app-windows', daemon=True).start()

    def use_browser(self):
        """The own window cannot be shown on this PC."""
        self.own = None
        self.show_window()

    def app_windows(self):
        if self.own:
            return [self.own.hwnd] if self.own.visible() else []
        if not self.windows:
            return []
        for hwnd in self.windows.app_windows(self.page_titles):
            self._own_windows.setdefault(hwnd, self.windows.window_process(hwnd))
        for hwnd, process in list(self._own_windows.items()):
            if not process or self.windows.window_process(hwnd) != process:
                self._own_windows.pop(hwnd, None)
        return list(self._own_windows)

    def _watch(self, tip):
        rounds = 0
        while True:
            time.sleep(LOOK_EVERY)
            try:
                self._look()
                rounds += 1
                if rounds % 5 == 0:
                    self.tray.set_tip(tip())
            except Exception as exc:
                print(f'[exit] {exc}', flush=True)

    def _look(self):
        if self.own:
            return  # it tells the app itself when X is clicked
        with self._open_lock:
            windows = self.app_windows()
            started = [hwnd for hwnd in windows if hwnd not in self._before_start]
            if started and self._starting_until:
                self._starting_until = 0
                self.windows.bring_forward(started[-1])
        closed = self.pages.closed(bool(windows))
        if windows or self.pages.is_open():
            self.question.dismiss()
        if closed and not self.ending:
            threading.Thread(target=self.window_closed, daemon=True).start()

    def show_window(self, place='/', title=None):
        """The one way to open the app: bring its window forward, wait for one that is starting, or start one.

        With ``title``, only a window that shows that screen will do.
        """
        with self._open_lock:
            if self.ending:
                return
            if self.own:
                # The pages stay loaded while the window is hidden, so only a wanted screen changes anything.
                self.own.show('/' if title else safe_place(place) if place != '/' else None)
                return
            found = self.app_windows()
            if title and found:
                found = self.windows.app_windows((title,))
            if found:
                self.windows.bring_forward(found[0])
            elif time.monotonic() >= self._starting_until:
                self._before_start = set(self._own_windows)
                self._starting_until = time.monotonic() + START_LIMIT
                self.open_window(safe_place(place))

    def notify(self, title, text):
        if self.tray and not self.ending:
            self.tray.notify(title, text)

    # --- Questions ---

    def _ask(self, checkbox=None, waiting=0, cancel=False, unsaved=False):
        """('exit' | 'keep' | 'cancel' | 'dismissed', remember?), or None when the question is already on screen."""
        if not self._question_lock.acquire(blocking=False):
            return None
        try:
            return self.question.ask('Exit Media Grabber?', question_text(self.work(), waiting, unsaved), checkbox, cancel,
                                     self.own.hwnd if self.own and self.own.visible() else None)
        finally:
            self._question_lock.release()

    def window_closed(self):
        choice = load_choice(self.settings_path)
        if choice == 'keep':
            return
        if choice == 'exit' and not self.work():
            self.exit()
            return
        answer = self._ask('Remember my choice' if choice == 'ask' else None, self.pages.waiting, cancel=True)
        if answer is None:
            return
        picked, remember = answer
        if picked == 'cancel':
            self.show_window(self.pages.place)
            return
        if remember and picked in ('exit', 'keep'):
            save_choice(self.settings_path, picked)
        if picked == 'exit':
            self.exit()

    def page_state(self):
        """(links waiting in the list, unsaved captions?) of the app's own window."""
        state = self.own.run_script(PAGE_STATE) if self.own else None
        return (int(state[0]), bool(state[1])) if isinstance(state, list) and len(state) == 2 else (0, False)

    def close_clicked(self):
        """X on the app's own window. It stays open behind the question."""
        if self.ending or self._page_is_asking():
            return
        choice = load_choice(self.settings_path)
        if choice == 'keep':
            self.own.hide()
            return
        waiting, unsaved = self.page_state()
        if choice == 'exit' and not (self.work() or waiting or unsaved):
            self.exit()
            return
        can_remember = choice == 'ask'
        answer = self._ask_in_page(can_remember, waiting, unsaved) or self._ask(
            'Remember my choice' if can_remember else None, waiting, cancel=True, unsaved=unsaved)
        if answer is None:
            return
        picked, remember = answer
        if remember and picked in ('exit', 'keep'):
            save_choice(self.settings_path, picked)
        if picked == 'keep':
            self.own.hide()
        elif picked == 'exit':
            self.exit()

    def _ask_in_page(self, can_remember, waiting, unsaved):
        """Ask in the app's own style. None when the page does not show it, for example because it is frozen."""
        question = {'id': uuid.uuid4().hex, 'done': threading.Event(), 'answer': ('dismissed', False)}
        details = json.dumps({'id': question['id'], 'lines': question_lines(self.work(), waiting, unsaved), 'remember': can_remember})
        self._in_page = question
        try:
            if self.own.run_script(f'Boolean(window.showExitQuestion && window.showExitQuestion({details}))') is not True:
                return None
            question['done'].wait()
            return question['answer']
        finally:
            if self._in_page is question:
                self._in_page = None

    def answered(self, question_id, choice, remember=False):
        question = self._in_page
        if not question or question['id'] != question_id or choice not in ('exit', 'keep', 'cancel'):
            return False
        question['answer'] = (choice, remember and choice != 'cancel')
        question['done'].set()
        return True

    def _page_is_asking(self):
        """False also ends a question that got lost, for example because the page was loaded again or froze."""
        question = self._in_page
        if not question:
            return False
        if self.own.run_script('Boolean(window.exitQuestionOpen && window.exitQuestionOpen())') is True:
            return True
        question['done'].set()
        return False

    def end_asked(self):
        """Another program asks the app to end. Only ask back when something would be lost."""
        if self.work() or any(self.page_state()):
            self.close_clicked()
        else:
            self.end_now()

    def exit_from_tray(self):
        waiting, unsaved = self.page_state()
        if self.work() or waiting or unsaved:
            answer = self._ask(waiting=waiting, unsaved=unsaved)
            if answer is None or answer[0] != 'exit':
                return
        self.exit()

    # --- The end ---

    def close_app_windows(self):
        """Close the app windows. False when someone chose to stay on a page with unsaved changes."""
        if self.own:
            self.own.hide()  # unsaved changes were part of the question; the page itself does not ask again
            return True
        if not self.windows:
            return True
        asked = time.monotonic()
        self.windows.close_windows(self.app_windows())
        while self.app_windows():
            time.sleep(0.2)
            # The browser's "Leave app?" question stops the page, so hearing from it again means "Cancel".
            # After "Leave" the page can also send one last heartbeat while its window closes.
            if self.pages.last_beat > asked + 3 or time.monotonic() - asked > 600:
                time.sleep(1.5)
                return not self.app_windows()
        return True

    def exit(self):
        """End windows, jobs, helpers, icon and server. Returns only if someone chose to stay."""
        if not self._exit_lock.acquire(blocking=False):
            return False
        limit = threading.Timer(HARD_LIMIT, self._stop_process)
        limit.daemon = True
        try:
            self.ending = True
            if self.question:
                self.question.dismiss()
            if not self.close_app_windows():
                self.ending = False
                return False
            limit.start()
            self._attempt(self.cancel)
            deadline = time.monotonic() + CLEANUP_SECONDS
            while self.work() and time.monotonic() < deadline:
                time.sleep(0.1)
            self._attempt(self.release)
            self.end_now()
        finally:
            limit.cancel()
            self._exit_lock.release()

    def end_now(self):
        """Without questions or waiting: Windows, the installer or the launcher is closing the app."""
        self.ending = True
        self._attempt(self.cancel)
        if self.own:
            self._attempt(self.own.close)
        elif self.windows:
            self._attempt(lambda: self.windows.close_windows(self.app_windows()))
        self._attempt(self.stop_helpers)
        self._stop_process()

    def stop_helpers(self):
        if self.windows:
            for pid in helpers_to_stop(self.windows.processes(), os.getpid(), self.windows.really_child):
                self.windows.stop_process(pid)

    def remove_icon(self):
        if self.tray:
            self.tray.remove()

    def _stop_process(self):
        self._attempt(self.remove_icon)
        print('Media Grabber has closed.', flush=True)
        os._exit(0)

    @staticmethod
    def _attempt(step):
        try:
            step()
        except Exception as exc:
            print(f'[exit] {exc}', flush=True)
