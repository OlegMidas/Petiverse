"""Read visible top-level Win32 rectangles in desktop z-order."""

import ctypes as c
import os
from ctypes import wintypes as w
from functools import cache

from PySide6.QtGui import QGuiApplication

from .window_manager import MonitorMap, WindowBounds, WindowSurface, visible_surfaces

SHELL_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "#32768",
}
IGNORED_EX_STYLES = 0x00000080 | 0x08000000 | 0x00000020
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14


class MonitorInfo(c.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("monitor", w.RECT),
        ("work", w.RECT),
        ("flags", w.DWORD),
        ("device", w.WCHAR * 32),
    ]


def rect_values(rect: w.RECT) -> tuple[int, int, int, int]:
    return rect.left, rect.top, rect.right, rect.bottom


class NativeGeometry:
    def __init__(self):
        self.user = c.WinDLL("user32", use_last_error=True)
        self.dwm = c.WinDLL("dwmapi")
        self.last_windows: list[WindowBounds] = []
        self.last_monitors: list[MonitorMap] = []
        self.last_surfaces: tuple[WindowSurface, ...] = ()
        self.window_callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.monitor_callback = c.WINFUNCTYPE(
            w.BOOL, w.HMONITOR, w.HDC, c.POINTER(w.RECT), w.LPARAM
        )
        user = self.user
        user.EnumWindows.argtypes = (self.window_callback, w.LPARAM)
        user.EnumDisplayMonitors.argtypes = (
            w.HDC,
            c.POINTER(w.RECT),
            self.monitor_callback,
            w.LPARAM,
        )
        user.GetMonitorInfoW.argtypes = (w.HMONITOR, c.POINTER(MonitorInfo))
        user.IsWindowVisible.argtypes = (w.HWND,)
        user.IsIconic.argtypes = (w.HWND,)
        user.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
        user.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, c.c_int)
        user.GetWindowLongW.argtypes = (w.HWND, c.c_int)
        user.GetWindowRect.argtypes = (w.HWND, c.POINTER(w.RECT))
        self.dwm.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, c.c_void_p, w.DWORD)

    def windows(self) -> list[WindowBounds]:
        result: list[WindowBounds] = []
        user = self.user
        pid = w.DWORD()
        title_class = c.create_unicode_buffer(256)
        rect = w.RECT()
        cloaked = w.DWORD()
        own_process = os.getpid()

        def visit(hwnd, _):
            if not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
                return True
            if (
                not user.GetWindowThreadProcessId(hwnd, c.byref(pid))
                or pid.value == own_process
            ):
                return True
            if user.GetWindowLongW(hwnd, -20) & IGNORED_EX_STYLES:
                return True
            if (
                user.GetClassNameW(hwnd, title_class, len(title_class))
                and title_class.value in SHELL_CLASSES
            ):
                return True
            if (
                self.dwm.DwmGetWindowAttribute(
                    hwnd, DWMWA_CLOAKED, c.byref(cloaked), c.sizeof(cloaked)
                )
                == 0
                and cloaked.value
            ):
                return True
            if (
                self.dwm.DwmGetWindowAttribute(
                    hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, c.byref(rect), c.sizeof(rect)
                )
                != 0
            ):
                if not user.GetWindowRect(hwnd, c.byref(rect)):
                    return True
            if rect.right - rect.left >= 32 and rect.bottom - rect.top >= 24:
                result.append(WindowBounds((int(hwnd), pid.value), rect_values(rect)))
            return True

        user.EnumWindows(self.window_callback(visit), 0)
        return result

    def monitors(self) -> list[MonitorMap]:
        native: list[MonitorInfo] = []
        screens = QGuiApplication.screens()
        by_name = {screen.name().casefold(): screen for screen in screens}

        def visit(handle, *_):
            info = MonitorInfo()
            info.cbSize = c.sizeof(info)
            if self.user.GetMonitorInfoW(handle, c.byref(info)):
                native.append(info)
            return True

        self.user.EnumDisplayMonitors(None, None, self.monitor_callback(visit), 0)
        result = []
        for info in native:
            screen = by_name.get(info.device.casefold())
            if screen is None:
                # Qt on Windows preserves the physical origins of the virtual desktop.
                # Device names can differ on remote or virtual display adapters.
                matching = [
                    item
                    for item in screens
                    if item.geometry().x() == info.monitor.left
                    and item.geometry().y() == info.monitor.top
                ]
                if len(matching) == 1:
                    screen = matching[0]
            if screen is None and len(screens) == len(native) == 1:
                screen = screens[0]
            if screen is None:
                continue
            geometry = screen.geometry()
            if geometry.width() <= 0 or geometry.height() <= 0:
                continue
            result.append(
                MonitorMap(
                    rect_values(info.monitor),
                    rect_values(info.work),
                    geometry.x(),
                    geometry.y(),
                    (info.monitor.right - info.monitor.left) / geometry.width(),
                    (info.monitor.bottom - info.monitor.top) / geometry.height(),
                )
            )
        return result

    def surfaces(self) -> tuple[WindowSurface, ...]:
        windows, monitors = self.windows(), self.monitors()
        if windows != self.last_windows or monitors != self.last_monitors:
            self.last_surfaces = visible_surfaces(windows, monitors)
            self.last_windows, self.last_monitors = windows, monitors
        return self.last_surfaces


@cache
def native_geometry() -> NativeGeometry:
    return NativeGeometry()


def read_windows() -> tuple[WindowSurface, ...]:
    if QGuiApplication.platformName() != "windows":
        return ()
    try:
        return native_geometry().surfaces()
    except OSError:
        return ()
