"""Minimal Win32 bindings (ctypes) for window lookup and mouse input.

Only runs on Windows. Screen capture lives in capture.py (mss).
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

if sys.platform != "win32":
    raise ImportError("yas_genshin only supports Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)

SW_RESTORE = 9
VK_RBUTTON = 0x02
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.mouse_event.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_int32,
    ctypes.c_void_p,
]


def set_dpi_awareness() -> None:
    """Make coordinates physical pixels, matching the Rust implementation."""
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except (OSError, AttributeError):
        user32.SetProcessDPIAware()


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def is_rmb_down() -> bool:
    return bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x0001)


def iter_window_handles() -> list[int]:
    handles: list[int] = []

    def _callback(hwnd, _lparam):
        handles.append(hwnd)
        return True

    cb = WNDENUMPROC(_callback)
    user32.EnumWindows(cb, 0)
    return handles


def get_window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


def show_window_and_set_foreground(hwnd: int) -> None:
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)


def get_client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """Return (left, top, width, height) of the window client area in screen coords."""
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    point = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(point))
    return (point.x, point.y, rect.right, rect.bottom)


def mouse_move_to(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))


def mouse_click() -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, None)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, None)


def mouse_scroll(amount: int) -> None:
    """Scroll the wheel. Positive scrolls down (enigo convention used by the Rust code)."""
    # Windows WHEEL delta is positive for scrolling up, so negate.
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, -int(amount) * WHEEL_DELTA, None)
