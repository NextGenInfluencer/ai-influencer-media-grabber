"""The app's own window: the app's pages in Microsoft Edge WebView2, without a browser around them.

ctypes only, so an in-app update never needs new packages. ``assets/webview2/WebView2Loader.dll`` is
Microsoft's small loader; WebView2 itself is part of Windows 11 and of Edge. Method numbers come from
WebView2.h of the SDK version in THIRD_PARTY_NOTICES.md and never change for a published interface.

Pages get no access to Python: messages from the page and host objects are switched off. The app only runs
fixed scripts in the page. Import this on Windows only.
"""
import ctypes
import json
import os
import threading
import urllib.parse
import uuid
from ctypes import wintypes

import win_desktop as win

user32, H, B, U, D = win.user32, wintypes.HWND, wintypes.BOOL, wintypes.UINT, wintypes.DWORD
WM_MOVE, WM_SIZE, WM_ACTIVATE, WM_SETFOCUS, WM_ERASEBKGND, WM_GETMINMAXINFO = 0x3, 0x5, 0x6, 0x7, 0x14, 0x24
WM_SYSCOMMAND, SC_CLOSE = 0x112, 0xF060
WM_EXITSIZEMOVE, WM_DPICHANGED, WM_CALL = 0x232, 0x2E0, 0x8002
WS_OVERLAPPEDWINDOW, WS_CLIPCHILDREN, WS_POPUP = 0xCF0000, 0x2000000, 0x80000000
GWL_STYLE = -16
DEFAULT_SIZE, SMALLEST = (1380, 880), (500, 400)
PAGE_COLOR = (255, 24, 25, 28)
CLIPBOARD_READ, MANY_DOWNLOADS = 6, 7
APP_ID = 'NextGenInfluencer.MediaGrabber'


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [('length', U), ('flags', U), ('showCmd', U), ('ptMinPosition', wintypes.POINT),
                ('ptMaxPosition', wintypes.POINT), ('rcNormalPosition', wintypes.RECT)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', D), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT), ('dwFlags', D)]


class COLOR(ctypes.Structure):
    _fields_ = [('A', ctypes.c_ubyte), ('R', ctypes.c_ubyte), ('G', ctypes.c_ubyte), ('B', ctypes.c_ubyte)]


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [('fmtid', ctypes.c_byte * 16), ('pid', D)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [('vt', ctypes.c_ushort), ('reserved', ctypes.c_ushort * 3), ('text', ctypes.c_wchar_p), ('more', ctypes.c_void_p)]


MoveWindow = win._declare(user32, 'MoveWindow', B, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, B)
GetClientRect = win._declare(user32, 'GetClientRect', B, H, ctypes.POINTER(wintypes.RECT))
GetPlacement = win._declare(user32, 'GetWindowPlacement', B, H, ctypes.POINTER(WINDOWPLACEMENT))
SetPlacement = win._declare(user32, 'SetWindowPlacement', B, H, ctypes.POINTER(WINDOWPLACEMENT))
MonitorFromRect = win._declare(user32, 'MonitorFromRect', wintypes.HANDLE, ctypes.POINTER(wintypes.RECT), D)
MonitorFromWindow = win._declare(user32, 'MonitorFromWindow', wintypes.HANDLE, H, D)
GetMonitorInfo = win._declare(user32, 'GetMonitorInfoW', B, wintypes.HANDLE, ctypes.POINTER(MONITORINFO))
GetDpiForWindow = win._declare(user32, 'GetDpiForWindow', U, H)
GetStyle = win._declare(user32, 'GetWindowLongPtrW', ctypes.c_ssize_t, H, ctypes.c_int)
SetStyle = win._declare(user32, 'SetWindowLongPtrW', ctypes.c_ssize_t, H, ctypes.c_int, ctypes.c_ssize_t)
SendMessage = win._declare(user32, 'SendMessageW', win.LRESULT, H, U, wintypes.WPARAM, wintypes.LPARAM)
DestroyWindow = win._declare(user32, 'DestroyWindow', B, H)
TranslateMessage = win._declare(user32, 'TranslateMessage', B, ctypes.POINTER(wintypes.MSG))
CreateBrush = win._declare(ctypes.WinDLL('gdi32'), 'CreateSolidBrush', wintypes.HBRUSH, D)
ole32 = ctypes.WinDLL('ole32')
FreeMemory = win._declare(ole32, 'CoTaskMemFree', None, ctypes.c_void_p)
PropertyStore = win._declare(win.shell32, 'SHGetPropertyStoreForWindow', ctypes.c_long, H, ctypes.c_void_p,
                             ctypes.POINTER(ctypes.c_void_p))
SetWindowAttribute = win._declare(ctypes.WinDLL('dwmapi'), 'DwmSetWindowAttribute', ctypes.c_long, H, D, ctypes.c_void_p, D)


# --- COM --------------------------------------------------------------------------------------

def guid(text):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


IUNKNOWN = guid('00000000-0000-0000-c000-000000000046')
CONTROLLER2 = 'c979903e-d4ca-4228-92eb-47ee3fa96eab'
PROPERTY_STORE = '886d8eeb-8cf2-4446-8d02-cdba1dbdcf99'
ENVIRONMENT_READY = '4e8a3389-c9d8-4bd2-b6b5-124fee6cc14d'
CONTROLLER_READY = '6c4819f3-c9b7-4260-8127-c9f5bde7f68c'
NAVIGATION_STARTING = '9adbe429-f36d-432b-9ddc-f8881fbd76e3'
PERMISSION_REQUESTED = '15e1c6a3-c72a-4df3-91d7-d097fbec6bfd'
PROCESS_FAILED = '79e0aea4-990b-42d9-aa1d-0fcc2e5bc7f1'
SCRIPT_DONE = '49511172-cc67-4bca-9923-137112f4c4cc'
NEW_WINDOW = 'd4c185fe-c81c-4989-97af-2d3fa7ab5651'
FULLSCREEN_CHANGED = 'e45d98b1-afef-45be-8baf-6c7728867f73'
RESOURCE_REQUESTED = 'ab00b74c-15f1-4646-80e8-e76341d25d71'
KEY_PRESSED = 'b29c7e28-fa79-41a8-8e44-65811c76dcb2'


def call(this, number, *arguments, types=()):
    """Call method ``number`` of a COM object; a failure raises OSError."""
    table = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[number])
    result = method(this, *arguments)
    if result < 0:
        raise OSError(f'WebView2 call {number} failed ({result & 0xffffffff:#x})')
    return result


def get(this, number, kind=ctypes.c_void_p):
    value = kind()
    call(this, number, ctypes.byref(value), types=(ctypes.c_void_p,))
    return value.value


def get_text(this, number):
    pointer = get(this, number)
    try:
        return ctypes.wstring_at(pointer) if pointer else ''
    finally:
        FreeMemory(pointer)


def put(this, number, value, kind=B):
    call(this, number, value, types=(kind,))


def query(this, interface):
    found = ctypes.c_void_p()
    call(this, 0, guid(interface), ctypes.byref(found), types=(ctypes.c_void_p, ctypes.c_void_p))
    return found.value


class Handler:
    """COM object with one method, for the answers and events of WebView2. Python keeps it alive."""

    _query = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    _count = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)

    def __init__(self, interface, action, answer=False):
        """``action(sender, details)`` for events, ``action(error code, result)`` for answers."""
        known = (bytes(IUNKNOWN), bytes(guid(interface)))
        first = ctypes.c_long if answer else ctypes.c_void_p

        def query_interface(this, wanted, found):
            matches = ctypes.string_at(wanted, 16) in known
            found[0] = this if matches else None
            return 0 if matches else -2147467262  # E_NOINTERFACE

        def invoke(_, one, two):
            try:
                action(one, two)
            except Exception as exc:
                print(f'[window] {exc}', flush=True)
            return 0

        self._methods = (self._query(query_interface), self._count(lambda _: 2), self._count(lambda _: 1),
                         ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, first, ctypes.c_void_p)(invoke))
        self._table = (ctypes.c_void_p * 4)(*(ctypes.cast(method, ctypes.c_void_p).value for method in self._methods))
        self._object = ctypes.c_void_p(ctypes.addressof(self._table))
        self.pointer = ctypes.addressof(self._object)


# --- WebView2 on this PC ----------------------------------------------------------------------

def load_loader(folder):
    return ctypes.WinDLL(os.path.join(folder, 'WebView2Loader.dll'))


def webview_version(folder):
    """Version of WebView2 on this PC, or '' when there is none (or the loader cannot run here)."""
    try:
        version = ctypes.c_void_p()
        find = win._declare(load_loader(folder), 'GetAvailableCoreWebView2BrowserVersionString', ctypes.c_long,
                            ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p))
        if find(None, ctypes.byref(version)) < 0 or not version.value:
            return ''
        text = ctypes.wstring_at(version.value)
        FreeMemory(version)
        return text
    except (OSError, AttributeError):
        return ''


def link_kind(link, home):
    """'app' for the app's own pages, 'web' for links that belong in the normal browser, else ''."""
    try:
        parts = urllib.parse.urlsplit(link)
    except ValueError:
        return ''
    if f'{parts.scheme}://{parts.netloc}' == home:
        return 'app'
    return 'web' if parts.scheme in ('http', 'https') and parts.netloc else ''


def usable_placement(saved):
    """(rectangle, maximised?) from the settings file, or None when it is missing or damaged."""
    try:
        rect = [int(value) for value in saved['rect']]
        if len(rect) == 4 and rect[2] - rect[0] >= 200 and rect[3] - rect[1] >= 200 and max(map(abs, rect)) < 100000:
            return rect, saved.get('maximized') is True
    except (TypeError, KeyError, ValueError):
        pass
    return None


class OwnWindow:
    """One window, on its own thread. It is hidden rather than closed, so pages and their lists stay alive."""

    def __init__(self, title, home, data_folder, loader_folder, icon_path, on_close, on_end, on_failure, placement=None,
                 on_placement=lambda placement: None, relaunch=''):
        self.title, self.home, self.data_folder = title, home, data_folder
        self.loader_folder, self.icon_path, self.relaunch = loader_folder, icon_path, relaunch
        # on_close: X was clicked. on_end: another program, such as the installer, asks the app to end.
        self.on_close, self.on_end, self.on_failure, self.on_placement = on_close, on_end, on_failure, on_placement
        self.hwnd = None
        self._placement = usable_placement(placement)
        self._maximized = False
        self._place = '/'
        self._view = self._controller = self._environment = None
        self._keep = []         # COM objects that WebView2 may still call
        self._tasks = []
        self._tasks_lock = threading.Lock()
        self._before_fullscreen = None
        self._ready = threading.Event()

    # --- From any thread ---

    def start(self):
        threading.Thread(target=self._run, name='window', daemon=True).start()
        self._ready.wait(5)
        return bool(self.hwnd)

    def _later(self, task):
        with self._tasks_lock:
            self._tasks.append(task)
        win.PostMessage(self.hwnd, WM_CALL, 0, 0)

    def visible(self):
        return bool(self.hwnd and win.IsWindowVisible(self.hwnd))

    def show(self, place=None):
        """Bring the window forward; with ``place`` also go to that screen."""
        self._later(lambda: self._show(place))

    def hide(self):
        self._later(self._hide)

    def run_script(self, script, timeout=1):
        """Result of ``script`` in the page, or None when there is no answer in time."""
        answer, done = [], threading.Event()

        def finished(code, result):
            if code >= 0 and result:
                answer.append(json.loads(ctypes.wstring_at(result)))
            done.set()

        def run():
            if not self._view:
                done.set()
                return
            handler = Handler(SCRIPT_DONE, finished, answer=True)
            self._keep.append(handler)
            call(self._view, 29, script, handler.pointer, types=(ctypes.c_wchar_p, ctypes.c_void_p))

        self._later(run)
        done.wait(timeout)
        return answer[0] if answer else None

    def close(self):
        """End WebView2, so the choices kept in the pages are written to disk."""
        done = threading.Event()

        def end():
            try:
                self._remember_placement()
                win.ShowWindow(self.hwnd, win.SW_HIDE)
                if self._controller:
                    call(self._controller, 24)
                self._view = self._controller = None
            finally:
                done.set()

        if self.hwnd:
            self._later(end)
            done.wait(3)

    # --- On the window's thread ---

    def _run(self):
        try:
            ole32.CoInitializeEx(None, 2)
            win._sharp_on_scaled_screens()
            self._create_window()
        except Exception as exc:
            print(f'[window] {exc}', flush=True)
        self._ready.set()
        if not self.hwnd:
            return
        message = wintypes.MSG()
        while win.GetMessage(ctypes.byref(message), None, 0, 0) > 0:
            TranslateMessage(ctypes.byref(message))
            win.DispatchMessage(ctypes.byref(message))

    def _create_window(self):
        self._procedure = win.WNDPROC(self._message)
        instance = win.GetModuleHandle(None)
        _, red, green, blue = PAGE_COLOR
        window_class = win.WNDCLASS(lpfnWndProc=self._procedure, hInstance=instance, lpszClassName='MediaGrabberWindow',
                                    hbrBackground=CreateBrush(red | green << 8 | blue << 16),
                                    hCursor=win.LoadImage(None, ctypes.cast(32512, ctypes.c_wchar_p), 2, 0, 0, 0x8000))
        win.RegisterClass(ctypes.byref(window_class))
        self.hwnd = win.CreateWindowEx(0, 'MediaGrabberWindow', self.title, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN,
                                       0, 0, 800, 600, None, None, instance, None)
        if not self.hwnd:
            raise OSError(f'No window: error {ctypes.get_last_error()}')
        dark = ctypes.c_int(1)
        SetWindowAttribute(self.hwnd, 20, ctypes.byref(dark), 4)
        for kind, metric in ((0, 49), (1, 11)):  # small and large icon
            size = win.GetSystemMetrics(metric)
            icon = win.LoadImage(None, self.icon_path, 1, size, size, 0x10)
            SendMessage(self.hwnd, 0x80, kind, icon or 0)
        try:
            self._name_for_taskbar()
        except OSError as exc:
            print(f'[window] {exc}', flush=True)
        self._place_window()

    def _name_for_taskbar(self):
        """Without this the taskbar would call the app Python, also when it is pinned."""
        store = ctypes.c_void_p()
        PropertyStore(self.hwnd, guid(PROPERTY_STORE), ctypes.byref(store))
        if not store.value:
            return
        family = guid('9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3')
        # The id goes last: the relaunch values count only for the id that is set after them.
        values = [(2, self.relaunch), (4, self.title), (3, f'{self.icon_path},0')] if self.relaunch else []
        for number, text in [*values, (5, APP_ID if self.relaunch else f'{APP_ID}.{self.home[-4:]}')]:
            value = PROPVARIANT(vt=31, text=text)
            call(store.value, 6, ctypes.byref(PROPERTYKEY(family, number)), ctypes.byref(value),
                 types=(ctypes.c_void_p, ctypes.c_void_p))
        call(store.value, 7)
        call(store.value, 2)

    def _place_window(self):
        scale = GetDpiForWindow(self.hwnd) / 96
        if self._placement:
            rect, self._maximized = self._placement
            area = wintypes.RECT(*rect)
            if MonitorFromRect(ctypes.byref(area), 0):  # still on a screen
                SetPlacement(self.hwnd, ctypes.byref(WINDOWPLACEMENT(ctypes.sizeof(WINDOWPLACEMENT), 0, win.SW_HIDE,
                                                                     rcNormalPosition=area)))
                return
        work = self._monitor().rcWork
        width = min(int(DEFAULT_SIZE[0] * scale), work.right - work.left)
        height = min(int(DEFAULT_SIZE[1] * scale), work.bottom - work.top)
        MoveWindow(self.hwnd, work.left + (work.right - work.left - width) // 2,
                   work.top + (work.bottom - work.top - height) // 2, width, height, False)

    def _monitor(self):
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        GetMonitorInfo(MonitorFromWindow(self.hwnd, 2), ctypes.byref(info))
        return info

    def _remember_placement(self):
        if self._before_fullscreen or not self.visible():
            return
        now = WINDOWPLACEMENT(length=ctypes.sizeof(WINDOWPLACEMENT))
        GetPlacement(self.hwnd, ctypes.byref(now))
        self._maximized = now.showCmd == 3 or (now.showCmd == 2 and bool(now.flags & 2))
        rect = now.rcNormalPosition
        self.on_placement({'rect': [rect.left, rect.top, rect.right, rect.bottom], 'maximized': self._maximized})

    def _show(self, place):
        if not self.visible():
            win.ShowWindow(self.hwnd, 3 if self._maximized else win.SW_SHOWNORMAL)
        if self._controller:
            put(self._controller, 4, True)
            if place and self._place_now() != place:
                call(self._view, 5, self.home + place, types=(ctypes.c_wchar_p,))
        else:
            self._place = place or self._place
            if not self._environment:
                self._start_webview()
        win.bring_forward(self.hwnd)

    def _place_now(self):
        address = get_text(self._view, 4)
        return address[len(self.home):] if address.startswith(self.home) else ''

    def _hide(self):
        self._remember_placement()
        self._leave_fullscreen()
        win.ShowWindow(self.hwnd, win.SW_HIDE)
        if self._view:
            # A hidden window must not keep playing sound.
            call(self._view, 29, "document.querySelectorAll('video,audio').forEach(media => media.pause())", None,
                 types=(ctypes.c_wchar_p, ctypes.c_void_p))
            put(self._controller, 4, False)

    # --- WebView2 ---

    def _start_webview(self):
        self._environment = True
        create = win._declare(load_loader(self.loader_folder), 'CreateCoreWebView2EnvironmentWithOptions', ctypes.c_long,
                              ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p)
        os.makedirs(self.data_folder, exist_ok=True)
        ready = self._handler(ENVIRONMENT_READY, self._environment_ready, answer=True)
        result = create(None, self.data_folder, None, ready)
        if result < 0:
            self._failed(result)

    def _failed(self, code):
        """Nothing can be shown here: hide the empty window and let the app use the browser instead."""
        print(f'[window] WebView2 did not start ({code & 0xffffffff:#x})', flush=True)
        win.ShowWindow(self.hwnd, win.SW_HIDE)
        threading.Thread(target=self.on_failure, daemon=True).start()

    def _handler(self, interface, action, answer=False):
        handler = Handler(interface, action, answer)
        self._keep.append(handler)
        return handler.pointer

    def _environment_ready(self, code, environment):
        if code < 0 or not environment:
            self._failed(code)
            return
        self._environment = environment
        call(environment, 1)  # AddRef
        call(environment, 3, self.hwnd, self._handler(CONTROLLER_READY, self._controller_ready, answer=True),
             types=(H, ctypes.c_void_p))

    def _controller_ready(self, code, controller):
        if code < 0 or not controller:
            self._failed(code)
            return
        call(controller, 1)
        self._controller = controller
        self._view = get(controller, 25)
        try:
            put(query(controller, CONTROLLER2), 27, COLOR(*PAGE_COLOR), COLOR)
        except OSError:
            pass  # older WebView2: a white flash while loading
        settings = get(self._view, 3)
        put(settings, 6, False)   # no messages from the page
        put(settings, 16, False)  # no host objects
        self._listen(self._view, 7, NAVIGATION_STARTING, self._navigation)
        self._listen(self._view, 55, RESOURCE_REQUESTED, self._outside_page)
        for address in ('http://*', 'https://*'):
            call(self._view, 57, address, 1, types=(ctypes.c_wchar_p, ctypes.c_int))  # documents only
        self._listen(self._view, 23, PERMISSION_REQUESTED, self._permission)
        self._listen(self._view, 25, PROCESS_FAILED, self._process_failed)
        self._listen(self._view, 44, NEW_WINDOW, self._new_window)
        self._listen(self._view, 52, FULLSCREEN_CHANGED, self._fullscreen_changed)
        self._listen(controller, 19, KEY_PRESSED, self._key)
        self._fit()
        call(self._view, 5, self.home + self._place, types=(ctypes.c_wchar_p,))
        call(controller, 12, 0, types=(ctypes.c_int,))

    def _listen(self, source, number, interface, action):
        token = ctypes.c_longlong()
        call(source, number, self._handler(interface, action), ctypes.byref(token), types=(ctypes.c_void_p, ctypes.c_void_p))

    def _navigation(self, _, details):
        """Only the app's own pages are ever shown here. A file dropped beside a drop area is ignored."""
        link = get_text(details, 3)
        kind = link_kind(link, self.home)
        if kind != 'app' and link != 'about:blank':
            put(details, 8, True)
            if kind == 'web':
                os.startfile(link)

    def _outside_page(self, _, details):
        """Second lock: Edge can load a page although its navigation was cancelled. "No content" keeps ours."""
        if link_kind(get_text(get(details, 3), 3), self.home) == 'app':
            return
        response = ctypes.c_void_p()
        call(self._environment, 4, None, 204, 'No Content', '', ctypes.byref(response),
             types=(ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p))
        put(details, 5, response, ctypes.c_void_p)

    def _new_window(self, _, details):
        put(details, 6, True)
        link = get_text(details, 3)
        if link_kind(link, self.home) == 'web' and get(details, 8, B):
            os.startfile(link)

    def _permission(self, _, details):
        if link_kind(get_text(details, 3), self.home) == 'app' and get(details, 4, ctypes.c_int) in (CLIPBOARD_READ, MANY_DOWNLOADS):
            put(details, 7, 1, ctypes.c_int)

    def _process_failed(self, _, details):
        kind = get(details, 3, ctypes.c_int)
        print(f'[window] A WebView2 process ended ({kind})', flush=True)
        if kind == 0:  # all of it: start again with the next showing
            self._view = self._controller = self._environment = None
            if self.visible():
                self._show(None)
        elif kind == 1:  # the page
            call(self._view, 31)

    def _fullscreen_changed(self, *_):
        if get(self._view, 54, B):
            self._enter_fullscreen()
        else:
            self._leave_fullscreen()

    def _key(self, _, details):
        if get(details, 4, U) == 0x7A and get(details, 3, ctypes.c_int) == 0:  # F11, as in a browser
            put(details, 8, True)
            self._later(self._leave_fullscreen if self._before_fullscreen else self._enter_fullscreen)

    def _enter_fullscreen(self):
        if self._before_fullscreen:
            return
        self._remember_placement()
        now = WINDOWPLACEMENT(length=ctypes.sizeof(WINDOWPLACEMENT))
        GetPlacement(self.hwnd, ctypes.byref(now))
        self._before_fullscreen = now, GetStyle(self.hwnd, GWL_STYLE)
        SetStyle(self.hwnd, GWL_STYLE, self._before_fullscreen[1] & ~WS_OVERLAPPEDWINDOW)
        area = self._monitor().rcMonitor
        win.SetWindowPos(self.hwnd, None, area.left, area.top, area.right - area.left, area.bottom - area.top, 0x24)

    def _leave_fullscreen(self):
        if self._before_fullscreen:
            placement, style = self._before_fullscreen
            self._before_fullscreen = None
            SetStyle(self.hwnd, GWL_STYLE, style)
            SetPlacement(self.hwnd, ctypes.byref(placement))
            win.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x27)

    def _fit(self):
        if self._controller:
            area = wintypes.RECT()
            GetClientRect(self.hwnd, ctypes.byref(area))
            put(self._controller, 6, area, wintypes.RECT)

    def _message(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_CALL:
                with self._tasks_lock:
                    tasks, self._tasks = self._tasks, []
                for task in tasks:
                    try:
                        task()
                    except Exception as exc:
                        print(f'[window] {exc}', flush=True)
                return 0
            if message == win.WM_CLOSE or (message == WM_SYSCOMMAND and wparam & 0xFFF0 == SC_CLOSE):
                # X, Alt+F4 and the taskbar send the command; other programs send only WM_CLOSE.
                threading.Thread(target=self.on_end if message == win.WM_CLOSE else self.on_close, daemon=True).start()
                return 0
            if message == WM_SIZE:
                if wparam != 1:  # not when minimised
                    self._fit()
            elif message == WM_MOVE and self._controller:
                call(self._controller, 23)
            elif message == WM_EXITSIZEMOVE:
                self._remember_placement()
            elif message == WM_SETFOCUS and self._controller:
                call(self._controller, 12, 0, types=(ctypes.c_int,))
            elif message == WM_DPICHANGED:
                area = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT))[0]
                MoveWindow(hwnd, area.left, area.top, area.right - area.left, area.bottom - area.top, True)
                return 0
            elif message == WM_GETMINMAXINFO:
                scale = (GetDpiForWindow(hwnd) or 96) / 96
                smallest = ctypes.cast(lparam, ctypes.POINTER(wintypes.POINT))[3]
                smallest.x, smallest.y = int(SMALLEST[0] * scale), int(SMALLEST[1] * scale)
                return 0
        except Exception as exc:
            print(f'[window] {exc}', flush=True)
        return win.DefWindowProc(hwnd, message, wparam, lparam)
