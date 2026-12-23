"""Only one running app per port, also when the shortcut is double-clicked."""
import os

_handle = None  # Windows frees the claim when this process ends


def port():
    return int(os.environ.get('MEDIA_GRABBER_PORT') or 5000)


def claim(wait_seconds=8):
    """False when another copy keeps running. The wait covers a copy that is closing or restarting."""
    global _handle
    if os.name != 'nt':
        return True
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _handle = kernel32.CreateMutexW(None, False, f'Local\\MediaGrabber-{port()}')
    if not _handle:
        return True  # never keep the app from starting because of this check
    return kernel32.WaitForSingleObject(_handle, int(wait_seconds * 1000)) != 0x102  # WAIT_TIMEOUT
