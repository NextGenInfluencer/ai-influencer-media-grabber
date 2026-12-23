"""Windows pieces of the app: the icon by the clock, the exit question, app windows and helper processes.

Uses ctypes only, so an in-app update never needs new packages. Nothing here decides what should happen;
``app_exit.py`` does. Import it on Windows only.
"""
import ctypes
import os
import threading
from ctypes import wintypes

user32 = ctypes.WinDLL('user32', use_last_error=True)
shell32 = ctypes.WinDLL('shell32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

WM_DESTROY, WM_CLOSE, WM_ENDSESSION, WM_CONTEXTMENU = 0x0002, 0x0010, 0x0016, 0x007B
WM_USER = 0x0400
WM_TRAY = 0x8001
NIN_SELECT, NIN_KEYSELECT = WM_USER, WM_USER + 1
SW_HIDE, SW_SHOWNORMAL, SW_RESTORE = 0, 1, 9


def _declare(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


class WNDCLASS(ctypes.Structure):
    _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', WNDPROC), ('cbClsExtra', ctypes.c_int),
                ('cbWndExtra', ctypes.c_int), ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HICON),
                ('hCursor', wintypes.HANDLE), ('hbrBackground', wintypes.HBRUSH), ('lpszMenuName', wintypes.LPCWSTR),
                ('lpszClassName', wintypes.LPCWSTR)]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('hWnd', wintypes.HWND), ('uID', wintypes.UINT), ('uFlags', wintypes.UINT),
                ('uCallbackMessage', wintypes.UINT), ('hIcon', wintypes.HICON), ('szTip', wintypes.WCHAR * 128),
                ('dwState', wintypes.DWORD), ('dwStateMask', wintypes.DWORD), ('szInfo', wintypes.WCHAR * 256),
                ('uVersion', wintypes.UINT), ('szInfoTitle', wintypes.WCHAR * 64), ('dwInfoFlags', wintypes.DWORD),
                ('guidItem', ctypes.c_byte * 16), ('hBalloonIcon', wintypes.HICON)]


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD),
                ('cntThreads', wintypes.DWORD), ('th32ParentProcessID', wintypes.DWORD),
                ('pcPriClassBase', wintypes.LONG), ('dwFlags', wintypes.DWORD), ('szExeFile', wintypes.WCHAR * 260)]


_TaskDialogCallback = ctypes.WINFUNCTYPE(ctypes.c_long, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                         wintypes.LPARAM, ctypes.c_ssize_t)


class TASKDIALOG_BUTTON(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('nButtonID', ctypes.c_int), ('pszButtonText', wintypes.LPCWSTR)]


class TASKDIALOGCONFIG(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('cbSize', wintypes.UINT), ('hwndParent', wintypes.HWND), ('hInstance', wintypes.HINSTANCE),
                ('dwFlags', wintypes.DWORD), ('dwCommonButtons', wintypes.DWORD), ('pszWindowTitle', wintypes.LPCWSTR),
                ('hMainIcon', wintypes.HICON), ('pszMainInstruction', wintypes.LPCWSTR),
                ('pszContent', wintypes.LPCWSTR), ('cButtons', wintypes.UINT),
                ('pButtons', ctypes.POINTER(TASKDIALOG_BUTTON)), ('nDefaultButton', ctypes.c_int),
                ('cRadioButtons', wintypes.UINT), ('pRadioButtons', ctypes.c_void_p),
                ('nDefaultRadioButton', ctypes.c_int), ('pszVerificationText', wintypes.LPCWSTR),
                ('pszExpandedInformation', wintypes.LPCWSTR), ('pszExpandedControlText', wintypes.LPCWSTR),
                ('pszCollapsedControlText', wintypes.LPCWSTR), ('hFooterIcon', wintypes.HICON),
                ('pszFooter', wintypes.LPCWSTR), ('pfCallback', _TaskDialogCallback),
                ('lpCallbackData', ctypes.c_ssize_t), ('cxWidth', wintypes.UINT)]


_H, _B, _U, _D = wintypes.HWND, wintypes.BOOL, wintypes.UINT, wintypes.DWORD
DefWindowProc = _declare(user32, 'DefWindowProcW', LRESULT, _H, _U, wintypes.WPARAM, wintypes.LPARAM)
RegisterClass = _declare(user32, 'RegisterClassW', wintypes.ATOM, ctypes.POINTER(WNDCLASS))
RegisterWindowMessage = _declare(user32, 'RegisterWindowMessageW', _U, wintypes.LPCWSTR)
CreateWindowEx = _declare(user32, 'CreateWindowExW', _H, _D, wintypes.LPCWSTR, wintypes.LPCWSTR, _D, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, ctypes.c_int, _H, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p)
ShowWindow = _declare(user32, 'ShowWindow', _B, _H, ctypes.c_int)
SetForegroundWindow = _declare(user32, 'SetForegroundWindow', _B, _H)
GetForegroundWindow = _declare(user32, 'GetForegroundWindow', _H)
KeyboardEvent = _declare(user32, 'keybd_event', None, wintypes.BYTE, wintypes.BYTE, _D, ctypes.c_size_t)
SetWindowPos = _declare(user32, 'SetWindowPos', _B, _H, _H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, _U)
PostMessage = _declare(user32, 'PostMessageW', _B, _H, _U, wintypes.WPARAM, wintypes.LPARAM)
PostQuitMessage = _declare(user32, 'PostQuitMessage', None, ctypes.c_int)
GetMessage = _declare(user32, 'GetMessageW', ctypes.c_int, ctypes.POINTER(wintypes.MSG), _H, _U, _U)
DispatchMessage = _declare(user32, 'DispatchMessageW', LRESULT, ctypes.POINTER(wintypes.MSG))
EnumWindows = _declare(user32, 'EnumWindows', _B, ENUMPROC, wintypes.LPARAM)
IsWindowVisible = _declare(user32, 'IsWindowVisible', _B, _H)
IsIconic = _declare(user32, 'IsIconic', _B, _H)
GetClassName = _declare(user32, 'GetClassNameW', ctypes.c_int, _H, wintypes.LPWSTR, ctypes.c_int)
GetWindowText = _declare(user32, 'GetWindowTextW', ctypes.c_int, _H, wintypes.LPWSTR, ctypes.c_int)
GetWindowThreadProcessId = _declare(user32, 'GetWindowThreadProcessId', _D, _H, ctypes.POINTER(_D))
LoadImage = _declare(user32, 'LoadImageW', wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, _U, ctypes.c_int,
                     ctypes.c_int, _U)
GetSystemMetrics = _declare(user32, 'GetSystemMetrics', ctypes.c_int, ctypes.c_int)
CreatePopupMenu = _declare(user32, 'CreatePopupMenu', wintypes.HMENU)
AppendMenu = _declare(user32, 'AppendMenuW', _B, wintypes.HMENU, _U, ctypes.c_size_t, wintypes.LPCWSTR)
SetMenuDefaultItem = _declare(user32, 'SetMenuDefaultItem', _B, wintypes.HMENU, _U, _U)
TrackPopupMenu = _declare(user32, 'TrackPopupMenu', _B, wintypes.HMENU, _U, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                          _H, ctypes.c_void_p)
DestroyMenu = _declare(user32, 'DestroyMenu', _B, wintypes.HMENU)
MessageBox = _declare(user32, 'MessageBoxW', ctypes.c_int, _H, wintypes.LPCWSTR, wintypes.LPCWSTR, _U)
OpenClipboard = _declare(user32, 'OpenClipboard', _B, _H)
CloseClipboard = _declare(user32, 'CloseClipboard', _B)
GetClipboardData = _declare(user32, 'GetClipboardData', wintypes.HANDLE, _U)
NotifyIcon = _declare(shell32, 'Shell_NotifyIconW', _B, _D, ctypes.POINTER(NOTIFYICONDATA))
GetModuleHandle = _declare(kernel32, 'GetModuleHandleW', wintypes.HMODULE, wintypes.LPCWSTR)
GlobalLock = _declare(kernel32, 'GlobalLock', ctypes.c_void_p, wintypes.HANDLE)
GlobalUnlock = _declare(kernel32, 'GlobalUnlock', _B, wintypes.HANDLE)
GlobalSize = _declare(kernel32, 'GlobalSize', ctypes.c_size_t, wintypes.HANDLE)
Snapshot = _declare(kernel32, 'CreateToolhelp32Snapshot', wintypes.HANDLE, _D, _D)
Process32First = _declare(kernel32, 'Process32FirstW', _B, wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32))
Process32Next = _declare(kernel32, 'Process32NextW', _B, wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32))
OpenProcess = _declare(kernel32, 'OpenProcess', wintypes.HANDLE, _D, _B, _D)
CloseHandle = _declare(kernel32, 'CloseHandle', _B, wintypes.HANDLE)
TerminateProcess = _declare(kernel32, 'TerminateProcess', _B, wintypes.HANDLE, _U)
GetProcessTimes = _declare(kernel32, 'GetProcessTimes', _B, wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4)
QueryImageName = _declare(kernel32, 'QueryFullProcessImageNameW', _B, wintypes.HANDLE, _D, wintypes.LPWSTR,
                          ctypes.POINTER(_D))


def _sharp_on_scaled_screens():
    """Python itself is not DPI aware, which would make the question look blurred."""
    try:
        _declare(user32, 'SetThreadDpiAwarenessContext', ctypes.c_void_p, ctypes.c_void_p)(-4)
    except (AttributeError, OSError):
        pass


# --- App windows ------------------------------------------------------------------------------

def _window_program(hwnd):
    pid = wintypes.DWORD()
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return ''
    try:
        size = wintypes.DWORD(1024)
        path = ctypes.create_unicode_buffer(size.value)
        return os.path.basename(path.value).lower() if QueryImageName(process, 0, path, ctypes.byref(size)) else ''
    finally:
        CloseHandle(process)


def app_windows(titles):
    """Chrome or Edge app windows with exactly one of ``titles``.

    A normal browser window ends in " - Google Chrome", so it can never match and is never closed.
    """
    found = []

    def check(hwnd, _):
        if IsWindowVisible(hwnd):
            text = ctypes.create_unicode_buffer(256)
            GetClassName(hwnd, text, 256)
            if text.value == 'Chrome_WidgetWin_1':
                GetWindowText(hwnd, text, 256)
                if text.value in titles and _window_program(hwnd) in ('chrome.exe', 'msedge.exe'):
                    found.append(hwnd)
        return True

    EnumWindows(ENUMPROC(check), 0)
    return found


def window_process(hwnd):
    """Process number of a window that is on screen or minimised, 0 when it is gone."""
    pid = wintypes.DWORD()
    if not IsWindowVisible(hwnd):
        return 0
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def close_windows(windows):
    for hwnd in windows:
        PostMessage(hwnd, WM_CLOSE, 0, 0)


def to_front(hwnd):
    """Windows only lets the program that got the last input do this, so an empty key press comes first."""
    if SetForegroundWindow(hwnd) and GetForegroundWindow() == hwnd:
        return
    KeyboardEvent(0, 0, 0, 0)
    SetForegroundWindow(hwnd)


def bring_forward(hwnd):
    if IsIconic(hwnd):
        ShowWindow(hwnd, SW_RESTORE)
    to_front(hwnd)


# --- Processes --------------------------------------------------------------------------------

def _started(pid):
    process = OpenProcess(0x1000, False, pid)
    if not process:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not GetProcessTimes(process, *(ctypes.byref(item) for item in times)):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        CloseHandle(process)


def processes():
    """Every process as ``(pid, parent pid, lower-case name)``."""
    snapshot = Snapshot(2, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return []
    found, entry = [], PROCESSENTRY32()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        more = Process32First(snapshot, ctypes.byref(entry))
        while more:
            found.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile.lower()))
            more = Process32Next(snapshot, ctypes.byref(entry))
    finally:
        CloseHandle(snapshot)
    return found


def really_child(pid, parent):
    """Windows reuses process numbers; a real child started after its parent."""
    child_time, parent_time = _started(pid), _started(parent)
    return child_time is not None and parent_time is not None and child_time >= parent_time


def stop_process(pid):
    process = OpenProcess(1, False, pid)  # PROCESS_TERMINATE
    if process:
        TerminateProcess(process, 1)
        CloseHandle(process)


# --- Clipboard --------------------------------------------------------------------------------

def clipboard_text(hwnd=None, limit=4096):
    """Text on the clipboard right now, or ''. Longer text than ``limit`` is not a link, so it is not read."""
    if not OpenClipboard(hwnd):
        return ''
    try:
        handle = GetClipboardData(13)  # CF_UNICODETEXT
        if not handle or GlobalSize(handle) > limit * 2:
            return ''
        pointer = GlobalLock(handle)
        if not pointer:
            return ''
        try:
            return ctypes.wstring_at(pointer)
        finally:
            GlobalUnlock(handle)
    finally:
        CloseClipboard()


# --- The question -----------------------------------------------------------------------------

EXIT_BUTTON, KEEP_BUTTON, CANCEL_BUTTON = 100, 101, 2  # 2 is also what Esc and the X of the dialog give


class Question:
    """"Exit or keep running?" in a normal Windows dialog. ``ask`` waits for the answer."""

    def __init__(self, title, icon_path):
        self.title, self.icon_path = title, icon_path
        self._hwnd = None
        self._dismissed = False

    def ask(self, heading, text, checkbox=None, cancel=False, owner=None):
        """Return ``('exit' | 'keep' | 'cancel' | 'dismissed', remember?)``.

        ``cancel`` adds that button. Without it, closing the dialog keeps the app running.
        ``owner``: the window to ask in front of; it does not react until the question is answered.
        """
        self._dismissed = False
        picked, remember = self._show(heading, text, checkbox, cancel, owner)
        if self._dismissed:
            return 'dismissed', False
        if picked == 'cancel':
            return ('cancel' if cancel else 'keep'), False
        return picked, remember

    def _show(self, heading, text, checkbox, cancel, owner):
        _sharp_on_scaled_screens()
        try:
            return self._task_dialog(heading, text, checkbox, cancel, owner)
        except (AttributeError, OSError) as exc:
            print(f'[exit] Using a simple question: {exc}', flush=True)
            hint = 'Yes exits. No keeps it running.' + (' Cancel goes back to the app.' if cancel else '')
            answer = MessageBox(owner, f'{heading}\n\n{text}\n\n{hint}', self.title,
                                (0x3 if cancel else 0x4) | 0x20 | 0x100 | 0x10000 | 0x40000)  # default no, in front
            return {6: 'exit', 7: 'keep'}.get(answer, 'cancel'), False

    def _task_dialog(self, heading, text, checkbox, cancel, owner):
        show = ctypes.WinDLL('comctl32').TaskDialogIndirect
        show.restype = ctypes.c_long
        show.argtypes = [ctypes.POINTER(TASKDIALOGCONFIG), ctypes.POINTER(ctypes.c_int), ctypes.c_void_p,
                         ctypes.POINTER(wintypes.BOOL)]

        def created(hwnd, message, *_):
            if message == 0:  # TDN_CREATED
                self._hwnd = hwnd
                if not owner:
                    SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x43)  # topmost, same place and size, shown
                to_front(hwnd)
                if self._dismissed:
                    PostMessage(hwnd, WM_CLOSE, 0, 0)
            elif message == 5:  # TDN_DESTROYED
                self._hwnd = None
            return 0

        callback = _TaskDialogCallback(created)
        choices = [(EXIT_BUTTON, 'Exit'), (KEEP_BUTTON, 'Keep running')] + ([(CANCEL_BUTTON, 'Cancel')] if cancel else [])
        buttons = (TASKDIALOG_BUTTON * len(choices))(*choices)
        icon = LoadImage(None, self.icon_path, 1, GetSystemMetrics(11), GetSystemMetrics(12), 0x10)
        config = TASKDIALOGCONFIG(
            cbSize=ctypes.sizeof(TASKDIALOGCONFIG), hwndParent=owner,
            dwFlags=0x8 | (0x2 if icon else 0) | (0x1000 if owner else 0), pszWindowTitle=self.title,
            hMainIcon=icon, pszMainInstruction=heading, pszContent=text, cButtons=len(choices), pButtons=buttons,
            nDefaultButton=KEEP_BUTTON, pszVerificationText=checkbox, pfCallback=callback)
        pressed, ticked = ctypes.c_int(), wintypes.BOOL()
        result = show(ctypes.byref(config), ctypes.byref(pressed), None, ctypes.byref(ticked))
        if result < 0:
            raise OSError(f'TaskDialogIndirect failed ({result & 0xffffffff:#x})')
        return {EXIT_BUTTON: 'exit', KEEP_BUTTON: 'keep'}.get(pressed.value, 'cancel'), bool(ticked.value)

    def dismiss(self):
        self._dismissed = True
        if self._hwnd:
            PostMessage(self._hwnd, WM_CLOSE, 0, 0)


# --- The icon by the clock --------------------------------------------------------------------

class Tray:
    """Icon by the clock. ``menu`` is ``[(text, action)]``; actions run on their own thread."""

    def __init__(self, name, icon_path, menu, on_open, on_end):
        self.name, self.icon_path, self.menu = name, icon_path, menu
        self.on_open, self.on_end = on_open, on_end
        self.hwnd = None
        self._tip = name
        self._icon = None
        self._removed = False
        self._lock = threading.RLock()
        self._ready = threading.Event()

    def start(self):
        threading.Thread(target=self._run, name='tray', daemon=True).start()
        self._ready.wait(5)

    def _run(self):
        _sharp_on_scaled_screens()
        self._procedure = WNDPROC(self._message)  # kept: Windows calls it for as long as the window lives
        instance = GetModuleHandle(None)
        self._taskbar_created = RegisterWindowMessage('TaskbarCreated')
        window_class = WNDCLASS(lpfnWndProc=self._procedure, hInstance=instance, lpszClassName='MediaGrabberTray')
        RegisterClass(ctypes.byref(window_class))
        # A real (never visible) window: message-only windows do not hear that the taskbar restarted.
        self.hwnd = CreateWindowEx(0x80, 'MediaGrabberTray', self.name, 0x80000000, 0, 0, 0, 0, None, None, instance, None)
        if not self.hwnd:
            print(f'[tray] No icon by the clock: error {ctypes.get_last_error()}', flush=True)
            self._ready.set()
            return
        # The app starts hidden, and Windows applies that to the first window shown. Use it up here.
        ShowWindow(self.hwnd, SW_SHOWNORMAL)
        ShowWindow(self.hwnd, SW_HIDE)
        self._icon = LoadImage(None, self.icon_path, 1, GetSystemMetrics(49), GetSystemMetrics(50), 0x10)
        self._add()
        self._ready.set()
        message = wintypes.MSG()
        while GetMessage(ctypes.byref(message), None, 0, 0) > 0:
            DispatchMessage(ctypes.byref(message))

    def _data(self, flags=0, **values):
        return NOTIFYICONDATA(cbSize=ctypes.sizeof(NOTIFYICONDATA), hWnd=self.hwnd, uID=1, uFlags=flags, **values)

    def _add(self):
        with self._lock:
            if self._removed:
                return
            # message, icon, tip, show tip
            data = self._data(0x1 | 0x2 | 0x4 | 0x80, uCallbackMessage=WM_TRAY, hIcon=self._icon, szTip=self._tip)
            NotifyIcon(0, ctypes.byref(data))
            data.uVersion = 4
            NotifyIcon(4, ctypes.byref(data))

    def set_tip(self, text):
        with self._lock:
            if text == self._tip or self._removed or not self.hwnd:
                return
            self._tip = text[:127]
            NotifyIcon(1, ctypes.byref(self._data(0x4 | 0x80, szTip=self._tip)))

    def notify(self, title, text):
        with self._lock:
            if not self._removed and self.hwnd:
                NotifyIcon(1, ctypes.byref(self._data(0x10, szInfoTitle=title[:63], szInfo=(text or ' ')[:255])))

    def remove(self):
        with self._lock:
            if not self._removed and self.hwnd:
                NotifyIcon(2, ctypes.byref(self._data()))
            self._removed = True

    def _message(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_TRAY:
                event = lparam & 0xffff
                if event in (NIN_SELECT, NIN_KEYSELECT):
                    self._start(self.on_open)
                elif event == WM_CONTEXTMENU:
                    self._show_menu(ctypes.c_short(wparam & 0xffff).value, ctypes.c_short(wparam >> 16 & 0xffff).value)
                return 0
            if message == self._taskbar_created:
                self._add()
                return 0
            if message == WM_CLOSE or (message == WM_ENDSESSION and wparam):
                # The launcher, the installer or Windows itself is ending the app.
                self.on_end()
                return 0
            if message == WM_DESTROY:
                PostQuitMessage(0)
                return 0
        except Exception as exc:
            print(f'[tray] {exc}', flush=True)
        return DefWindowProc(hwnd, message, wparam, lparam)

    def _show_menu(self, x, y):
        menu = CreatePopupMenu()
        for number, (text, _) in enumerate(self.menu, 1):
            AppendMenu(menu, 0, number, text)
        SetMenuDefaultItem(menu, 1, 0)
        SetForegroundWindow(self.hwnd)  # otherwise the menu stays open after a click elsewhere
        picked = TrackPopupMenu(menu, 0x100 | 0x2 | 0x20, x, y, 0, self.hwnd, None)  # return the choice, right button, above
        PostMessage(self.hwnd, 0, 0, 0)
        DestroyMenu(menu)
        if picked:
            self._start(self.menu[picked - 1][1])

    @staticmethod
    def _start(action):
        threading.Thread(target=action, daemon=True).start()
