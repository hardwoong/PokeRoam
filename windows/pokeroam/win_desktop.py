"""Win32 desktop-layer z-order, dynamic click-through, and global Boss Key hotkey."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Callable, Optional, Sequence

IS_WINDOWS = sys.platform == "win32"

# Win32 constants
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_NOREDIRECTIONBITMAP = 0x00200000
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

HWND_BOTTOM = 1
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

WM_WINDOWPOSCHANGING = 0x0046
WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_P = 0x50
BOSS_HOTKEY_ID = 0x5052  # 'PR'


class WINDOWPOS(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("hwndInsertAfter", wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", ctypes.c_uint),
    ]


def configure_overlay_window(hwnd: int, always_on_top: bool, click_through: bool) -> None:
    """Applies Win32 extended styles and z-order (desktop bottom vs topmost)."""
    if not IS_WINDOWS or not hwnd:
        return
    user32 = ctypes.windll.user32
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    if click_through:
        ex |= WS_EX_TRANSPARENT
    else:
        ex &= ~WS_EX_TRANSPARENT
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)

    insert_after = HWND_TOPMOST if always_on_top else HWND_BOTTOM
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED
    user32.SetWindowPos(hwnd, insert_after, 0, 0, 0, 0, flags)


def set_click_through(hwnd: int, click_through: bool) -> None:
    """Fast toggle of WS_EX_TRANSPARENT for hover/drag hit-testing."""
    if not IS_WINDOWS or not hwnd:
        return
    user32 = ctypes.windll.user32
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if click_through:
        new_ex = ex | WS_EX_TRANSPARENT
    else:
        new_ex = ex & ~WS_EX_TRANSPARENT
    if new_ex != ex:
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)


def pin_to_bottom_if_needed(hwnd: int, always_on_top: bool) -> None:
    if not IS_WINDOWS or not hwnd or always_on_top:
        return
    user32 = ctypes.windll.user32
    user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def windows_in_front(hwnds: Sequence[int]) -> dict:
    """For each of these windows its own frame and the frames of the opaque windows in front of it, all as
    (x, y, width, height) in real pixels. A window that is not in the result counts as visible."""
    if not IS_WINDOWS:
        return {}
    user, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    frames: list = []
    found: dict = {}

    def visit(hwnd, _lparam) -> bool:
        own = hwnd in hwnds
        handle, rect = wintypes.HWND(hwnd), wintypes.RECT()
        if own:
            if user.GetWindowRect(handle, ctypes.byref(rect)):
                found[hwnd] = ((rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top), list(frames))
            return len(found) < len(hwnds)
        if not user.IsWindowVisible(handle) or user.IsIconic(handle):
            return True
        # These can let the desktop show through
        see_through = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOREDIRECTIONBITMAP
        if user.GetWindowLongW(handle, GWL_EXSTYLE) & see_through:
            return True
        name = ctypes.create_unicode_buffer(64)
        user.GetClassNameW(handle, name, 64)
        if name.value in ("WorkerW", "Progman"):
            return True
        # Closed store apps and windows on another virtual desktop count as visible but are cloaked
        cloaked = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(handle, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if not cloaked.value and dwm.DwmGetWindowAttribute(
                handle, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
            frames.append((rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top))
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit)
    user.EnumWindows(callback, 0)  # From the front to the back
    return found


def force_bottom_in_wm_windowposchanging(lparam: int) -> None:
    """Forces HWND_BOTTOM inside WM_WINDOWPOSCHANGING so normal app windows always stack above."""
    if not IS_WINDOWS or not lparam:
        return
    wp = ctypes.cast(lparam, ctypes.POINTER(WINDOWPOS)).contents
    wp.hwndInsertAfter = HWND_BOTTOM


def register_boss_hotkey() -> bool:
    if not IS_WINDOWS:
        return False
    user32 = ctypes.windll.user32
    mods = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT
    return bool(user32.RegisterHotKey(None, BOSS_HOTKEY_ID, mods, VK_P))


def unregister_boss_hotkey() -> None:
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.user32.UnregisterHotKey(None, BOSS_HOTKEY_ID)
    except Exception:
        pass


def create_boss_hotkey_filter(on_trigger: Callable[[], None]):
    """Returns a QAbstractNativeEventFilter listening for Win32 WM_HOTKEY."""
    from PySide6.QtCore import QAbstractNativeEventFilter

    class _BossKeyFilter(QAbstractNativeEventFilter):
        def nativeEventFilter(self, event_type, message):
            if IS_WINDOWS and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_HOTKEY and msg.wParam == BOSS_HOTKEY_ID:
                    on_trigger()
                    return True, 0
            return False, 0

    return _BossKeyFilter()


def desktop_available(x: int, y: int, topmost: bool) -> bool:
    """Check native screen pixels only when an event is due. Never read window titles."""
    if not IS_WINDOWS:
        return True
    user = ctypes.windll.user32

    class LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]

    info = LastInput(ctypes.sizeof(LastInput), 0)
    if user.GetLastInputInfo(ctypes.byref(info)):
        if (ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xffffffff > 120000:
            return False
    user.GetForegroundWindow.restype = wintypes.HWND
    front = user.GetForegroundWindow()
    if not front:
        return False

    def desktop(hwnd):
        name = ctypes.create_unicode_buffer(64)
        user.GetClassNameW(wintypes.HWND(hwnd), name, 64)
        return name.value in ("WorkerW", "Progman")

    if not desktop(front):
        class Monitor(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("rect", wintypes.RECT),
                        ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

        mon = Monitor(ctypes.sizeof(Monitor))
        user.MonitorFromPoint.restype = wintypes.HANDLE
        handle = user.MonitorFromPoint(wintypes.POINT(x, y), 2)
        rect = wintypes.RECT()
        if user.GetMonitorInfoW(wintypes.HANDLE(handle), ctypes.byref(mon)) and user.GetWindowRect(
                wintypes.HWND(front), ctypes.byref(rect)):
            if (rect.left <= mon.rect.left and rect.top <= mon.rect.top and
                    rect.right >= mon.rect.right and rect.bottom >= mon.rect.bottom):
                return False
    if topmost:
        return True
    user.WindowFromPoint.restype = wintypes.HWND
    user.GetAncestor.restype = wintypes.HWND
    hit = user.WindowFromPoint(wintypes.POINT(x, y))
    return bool(hit and desktop(user.GetAncestor(wintypes.HWND(hit), 2)))


def previous_work_window():
    """Remember a normal foreground app before the tray dashboard opens."""
    if not IS_WINDOWS:
        return None
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None
    name = ctypes.create_unicode_buffer(64)
    user.GetClassNameW(wintypes.HWND(hwnd), name, 64)
    if name.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"):
        return None
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if not pid.value or pid.value == ctypes.windll.kernel32.GetCurrentProcessId():
        return None
    return hwnd, pid.value


def restore_work_window(previous, race_hwnd):
    """Respect an Alt-Tab during the race and a closed or replaced work window."""
    if not IS_WINDOWS or not previous:
        return
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    if user.GetForegroundWindow() != race_hwnd:
        return
    hwnd, pid = previous
    target = wintypes.HWND(hwnd)
    owner = wintypes.DWORD()
    user.GetWindowThreadProcessId(target, ctypes.byref(owner))
    if owner.value == pid and user.IsWindowVisible(target) and not user.IsIconic(target):
        user.SetForegroundWindow(target)
