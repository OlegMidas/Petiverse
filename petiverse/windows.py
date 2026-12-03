import os
import subprocess
import sys
from functools import cache
from pathlib import Path

WINDOWS = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled: bool):
    if not WINDOWS:
        return
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            executable = Path(sys.executable)
            command = [str(executable)]
            if not getattr(sys, "frozen", False):
                pythonw = executable.with_name("pythonw.exe")
                command = [
                    str(pythonw if pythonw.exists() else executable),
                    "-m",
                    "petiverse.app",
                ]
            command.append("--background")
            winreg.SetValueEx(
                key, "Petiverse", 0, winreg.REG_SZ, subprocess.list2cmdline(command)
            )
        else:
            try:
                winreg.DeleteValue(key, "Petiverse")
            except FileNotFoundError:
                pass


@cache
def fullscreen_api():
    import ctypes
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetShellWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    )
    user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
    user.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user.MonitorFromWindow.restype = wintypes.HMONITOR
    user.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MonitorInfo))
    return user, MonitorInfo


def fullscreen_active() -> bool:
    if not WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes

    user, MonitorInfo = fullscreen_api()
    hwnd = user.GetForegroundWindow()
    if not hwnd or hwnd == user.GetShellWindow():
        return False
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return False
    client = wintypes.RECT()
    origin = wintypes.POINT()
    info = MonitorInfo(ctypes.sizeof(MonitorInfo))
    monitor = user.MonitorFromWindow(hwnd, 2)
    if not (
        user.GetClientRect(hwnd, ctypes.byref(client))
        and user.ClientToScreen(hwnd, ctypes.byref(origin))
        and user.GetMonitorInfoW(monitor, ctypes.byref(info))
    ):
        return False
    rect = info.rcMonitor
    return (
        origin.x <= rect.left
        and origin.y <= rect.top
        and origin.x + client.right >= rect.right
        and origin.y + client.bottom >= rect.bottom
    )
