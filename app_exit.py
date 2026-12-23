"""When the app window closes: ask, keep running by the clock, or end everything.

``WindowTracker`` knows which app pages are open, ``ExitControl`` decides what to do when the last one
closes, and the Windows parts live in ``win_desktop.py``.
"""
import os
import threading
import time
from pathlib import Path

from download_support import read_json_with_recovery, write_json_with_backup

CHOICES = ('ask', 'keep', 'exit')
CLOSE_GRACE = 2       # seconds in which a reload or the other screen registers again
LOAD_GRACE = 10       # a page was requested, so give it time to load
STALE_AFTER = 6       # a page this silent went down together with its window
CLEANUP_SECONDS = 5   # for jobs to stop and remove their unfinished files
HARD_LIMIT = 20       # exit even if a cleanup step hangs
HELPERS = ('ffmpeg', 'ffprobe', 'yt-dlp', 'gallery-dl', 'node', 'deno', 'python')


class WindowTracker:
    """Open app pages. Hidden pages may be silent for a minute, so silence alone never counts as closed."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._pages = {}   # page id -> {'seen', 'waiting'}
        self._left = {}    # page id -> number of its goodbye; an older heartbeat may arrive later
        self._empty_since = None
        self._loading_until = 0
        self._window_seen = False
        self._window_gone = None
        self.last_beat = 0
        self.waiting = 0   # links that were still waiting in the list of the page that closed last

    def beat(self, page_id, number=0, waiting=0):
        with self._lock:
            if number <= self._left.get(page_id, -1):
                return
            self._pages[page_id] = {'seen': self._clock(), 'waiting': waiting}
            self._empty_since, self._loading_until = None, 0
            self.last_beat = self._clock()

    def leave(self, page_id, number=0, waiting=0):
        with self._lock:
            self._left[page_id] = max(number, self._left.get(page_id, -1))
            while len(self._left) > 200:
                self._left.pop(next(iter(self._left)))
            if self._pages.pop(page_id, None) is not None:
                self._emptied(waiting)

    def _emptied(self, waiting):
        if not self._pages:
            self._empty_since, self.waiting = self._clock(), waiting

    def loading(self):
        """An app page was requested; it registers itself once it has loaded."""
        with self._lock:
            self._loading_until = self._clock() + LOAD_GRACE

    def is_open(self):
        with self._lock:
            return bool(self._pages)

    def closed(self, window_there=None):
        """True once, when the last page is gone. ``window_there``: an app window exists (None: unknown)."""
        with self._lock:
            now = self._clock()
            if window_there:
                self._window_seen, self._window_gone = True, None
                return False
            if self._window_seen:
                # Chrome may end without a goodbye from the page, for example when it crashes.
                self._window_gone = self._window_gone or now
                if now - self._window_gone >= CLOSE_GRACE:
                    silent = [key for key, page in self._pages.items() if now - page['seen'] > STALE_AFTER]
                    waiting = sum(self._pages.pop(key)['waiting'] for key in silent)
                    if silent:
                        self._emptied(waiting)
            if self._empty_since is None or now - self._empty_since < CLOSE_GRACE or now < self._loading_until:
                return False
            self._empty_since, self._window_seen, self._window_gone = None, False, None
            return True


def load_choice(path):
    data = read_json_with_recovery(path, dict, lambda value: isinstance(value, dict)) if os.path.exists(path) else {}
    return data.get('on_close') if data.get('on_close') in CHOICES else 'ask'


def save_choice(path, choice):
    if choice not in CHOICES:
        raise ValueError('Choose ask, keep or exit.')
    data = read_json_with_recovery(path, dict, lambda value: isinstance(value, dict)) if os.path.exists(path) else {}
    write_json_with_backup(path, {**data, 'on_close': choice}, lambda value: isinstance(value, dict))


def question_text(work, waiting=0):
    lines = []
    if work:
        lines.append(f'Still running: {", ".join(work)}. Exiting stops {"it" if len(work) == 1 else "them"}.')
    if waiting:
        lines.append(f'{waiting} link{"" if waiting == 1 else "s"} still waiting in the list will not start.')
    lines.append('If you keep it running, it waits next to the clock, under the ^\u00a0arrow.')
    return '\n\n'.join(lines)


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


class ExitControl:
    """Connects the app's jobs with its windows, the exit question and the icon by the clock.

    ``work()`` lists what is running in words, ``cancel()`` stops it, ``release()`` frees AI models.
    ``windows`` is the ``win_desktop`` module, or None where there is no icon by the clock.
    """

    def __init__(self, settings_path, work, cancel, release, title='Media Grabber', page_titles=(), open_window=None):
        self.settings_path = Path(settings_path)
        self.work, self.cancel, self.release = work, cancel, release
        self.title, self.page_titles, self.open_window = title, tuple(page_titles) or (title,), open_window
        self.pages = WindowTracker()
        self.windows = self.tray = self.question = None
        self.ending = False
        self._exit_lock = threading.Lock()
        self._question_lock = threading.Lock()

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

    def _watch(self, tip):
        while True:
            time.sleep(0.5)
            try:
                self.tray.set_tip(tip())
                closed = self.pages.closed(bool(self.windows.app_windows(self.page_titles)))
                if self.pages.is_open():
                    self.question.dismiss()
                if closed and not self.ending:
                    threading.Thread(target=self.window_closed, daemon=True).start()
            except Exception as exc:
                print(f'[exit] {exc}', flush=True)

    def show_window(self, title=None):
        """Bring the open app window forward (the one called ``title`` if given), or open one."""
        found = self.windows.app_windows((title,) if title else self.page_titles) if self.windows else []
        if found:
            self.windows.bring_forward(found[0])
        else:
            self.open_window()

    def notify(self, title, text):
        if self.tray and not self.ending:
            self.tray.notify(title, text)

    # --- Questions ---

    def _ask(self, checkbox=None, waiting=0):
        """(exit?, remember?), or None when the question is already on screen."""
        if not self._question_lock.acquire(blocking=False):
            return None
        try:
            return self.question.ask('Exit Media Grabber?', question_text(self.work(), waiting), checkbox)
        finally:
            self._question_lock.release()

    def window_closed(self):
        choice = load_choice(self.settings_path)
        if choice == 'keep':
            return
        if choice == 'exit' and not self.work():
            self.exit()
            return
        answer = self._ask('Remember my choice' if choice == 'ask' else None, self.pages.waiting)
        if answer is None:
            return
        leave, remember = answer
        if remember:
            save_choice(self.settings_path, 'exit' if leave else 'keep')
        if leave:
            self.exit()

    def exit_from_tray(self):
        if self.work():
            answer = self._ask()
            if answer is None or not answer[0]:
                return
        self.exit()

    # --- The end ---

    def close_app_windows(self):
        """Close the app windows. False when someone chose to stay on a page with unsaved changes."""
        if not self.windows:
            return True
        asked = time.monotonic()
        self.windows.close_windows(self.windows.app_windows(self.page_titles))
        while self.windows.app_windows(self.page_titles):
            time.sleep(0.2)
            # The browser's "Leave app?" question stops the page, so hearing from it again means "Cancel".
            # After "Leave" the page can also send one last heartbeat while its window closes.
            if self.pages.last_beat > asked + 3 or time.monotonic() - asked > 600:
                time.sleep(1.5)
                return not self.windows.app_windows(self.page_titles)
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
        if self.windows:
            self._attempt(lambda: self.windows.close_windows(self.windows.app_windows(self.page_titles)))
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
