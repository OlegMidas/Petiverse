"""Opt-in native checks against a fresh Edge window and an Explorer folder."""

import os
import subprocess
from ctypes import create_unicode_buffer
from ctypes import wintypes as w
from pathlib import Path

import pytest
from pytestqt.exceptions import TimeoutError

from petiverse.movement import MovementEngine
from petiverse.overlay import available_screens
from petiverse.windows_geometry import native_geometry, read_windows


@pytest.mark.parametrize("kind", ["edge", "explorer"])
def test_live_application_window(kind, qapp, qtbot, tmp_path):
    if (
        qapp.platformName() != "windows"
        or os.environ.get("PETIVERSE_TEST_WINDOWS_APPS") != "1"
    ):
        pytest.skip("opt-in check opens an external application on a Windows desktop")

    geometry = native_geometry()
    user = geometry.user
    user.SetWindowPos.argtypes = (w.HWND, w.HWND, w.INT, w.INT, w.INT, w.INT, w.UINT)
    user.ShowWindow.argtypes = (w.HWND, w.INT)
    user.PostMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    existing = {window.identity for window in geometry.windows()}
    if kind == "edge":
        edge = (
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "Microsoft/Edge/Application/msedge.exe"
        )
        if not edge.is_file():
            pytest.skip("Edge is unavailable")
        command = [
            str(edge),
            f"--user-data-dir={tmp_path / 'edge-profile'}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--new-window",
            "about:blank",
        ]
        target_class = "Chrome_WidgetWin_1"
    else:
        command = [str(Path(os.environ["WINDIR"]) / "explorer.exe"), str(tmp_path)]
        target_class = "CabinetWClass"

    found = []

    def find_window():
        name = create_unicode_buffer(256)
        for window in geometry.windows():
            if window.identity in existing:
                continue
            hwnd = window.identity[0]
            if (
                user.GetClassNameW(hwnd, name, len(name))
                and name.value == target_class
                and (kind != "edge" or window.identity[1] == process.pid)
            ):
                found.append(hwnd)
                return True
        return False

    process = subprocess.Popen(command)
    try:
        try:
            qtbot.waitUntil(find_window, timeout=15000)
        except TimeoutError:
            pytest.skip(f"{kind} did not create a visible window on this desktop")
        hwnd = found[0]

        def surfaces():
            return tuple(edge for edge in read_windows() if edge.identity[0] == hwnd)

        user.ShowWindow(hwnd, 9)  # SW_RESTORE
        # Keep the test window in front of the Windows runner's topmost console.
        assert user.SetWindowPos(hwnd, -1, 70, 230, 760, 420, 0x0040)
        try:
            qtbot.waitUntil(lambda: bool(surfaces()), timeout=4000)
        except TimeoutError:
            windows = []
            for window in geometry.windows():
                name = create_unicode_buffer(256)
                user.GetClassNameW(window.identity[0], name, len(name))
                windows.append((window.identity, name.value, window.bounds))
            pytest.fail(
                f"No visible top edge for {kind} HWND {hwnd}: {windows!r}, {geometry.monitors()!r}"
            )
        edge = max(surfaces(), key=lambda top: top.right - top.left)
        screens = available_screens()
        pet = MovementEngine((edge.left + edge.right) / 2 - 32, edge.y - 68, 64)
        pet.release(screens, surfaces=surfaces())
        assert pet.sitting is not None and pet.sitting.hwnd == hwnd
        seated_x = pet.x

        assert user.SetWindowPos(hwnd, 0, 160, 305, 620, 360, 0x0004)
        qtbot.waitUntil(
            lambda: any(top.y != edge.y for top in surfaces()), timeout=4000
        )
        pet.advance(0.05, 0, screens, surfaces(), roam_windows=False)
        assert pet.sitting is not None and pet.sitting.hwnd == hwnd
        assert pet.y + pet.size == pytest.approx(pet.sitting.surface.y)
        assert pet.y + pet.size != edge.y and pet.x > seated_x
        seated_y = pet.y

        user.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        qtbot.waitUntil(lambda: not surfaces(), timeout=4000)
        pet.advance(0.14, 0, screens, surfaces())
        assert pet.sitting is None and pet.falling and pet.y > seated_y
    finally:
        if found:
            user.PostMessageW(found[0], 0x0010, 0, 0)  # WM_CLOSE
        if kind == "edge":
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=5)
