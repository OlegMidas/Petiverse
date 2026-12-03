import sys

import pytest
from PySide6.QtCore import QProcess

from petiverse.movement import MovementEngine
from petiverse.overlay import available_screens
from petiverse.windows_geometry import read_windows

FOREIGN_WINDOW = """
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
control = Path(sys.argv[1])
window = QWidget()
cover = QWidget()
cover.setGeometry(235, 220, 180, 260)
window.setGeometry(90, 270, 520, 290)
window.show()
win_id = int(window.winId())
print(win_id, flush=True)
previous = ""

def perform():
    global previous
    if not control.exists():
        return
    try:
        action = control.read_text(encoding="ascii")
    except OSError:
        return
    if previous == action:
        return
    previous = action
    if action == "cover":
        cover.show()
        cover.raise_()
    elif action == "move":
        cover.hide()
        window.setGeometry(220, 310, 400, 260)
    elif action == "minimize":
        window.showMinimized()
    elif action == "restore":
        window.showNormal()
    elif action == "close":
        window.close()
    elif action == "quit":
        app.quit()

timer = QTimer(interval=20)
timer.timeout.connect(perform)
timer.start()
app.exec()
"""


def test_windows_api_tracks_other_process_window_move_and_minimize(
    qapp, qtbot, tmp_path
):
    if qapp.platformName() != "windows":
        pytest.skip("requires the Windows Qt windowing backend")
    command = tmp_path / "command"
    process = QProcess()
    process.start(sys.executable, ["-c", FOREIGN_WINDOW, str(command)])
    try:
        assert process.waitForStarted(4000)
        assert process.waitForReadyRead(8000)
        window_id = int(bytes(process.readAllStandardOutput()).strip())

        def surfaces():
            return tuple(
                item for item in read_windows() if item.identity[0] == window_id
            )

        qtbot.waitUntil(lambda: bool(surfaces()), timeout=4000)
        original = surfaces()[0]
        screens = available_screens()
        width = 88
        pet = MovementEngine(original.left + 50, original.y - width, width)
        pet.release(screens, surfaces=surfaces())
        assert pet.platform is not None

        command.write_text("cover", encoding="ascii")
        qtbot.waitUntil(
            lambda: (
                len(surfaces()) == 2
                and sum(edge.right - edge.left for edge in surfaces())
                < original.right - original.left
            ),
            timeout=4000,
        )
        command.write_text("move", encoding="ascii")
        qtbot.waitUntil(
            lambda: any(top.y != original.y for top in surfaces()), timeout=4000
        )
        moved = surfaces()[0]
        pet.advance(0.03, 0, screens, surfaces())
        assert pet.y == pytest.approx(moved.y - width)
        assert pet.x == pytest.approx(moved.left + 50)
        assert (
            moved.window_right - moved.window_left
            < original.window_right - original.window_left
        )

        command.write_text("minimize", encoding="ascii")
        qtbot.waitUntil(lambda: not surfaces(), timeout=4000)
        pet.advance(0.12, 0, screens, ())
        assert pet.platform is None and pet.falling and pet.y > moved.y - width
    finally:
        command.write_text("quit", encoding="ascii")
        if not process.waitForFinished(2500):
            process.kill()
            process.waitForFinished(2000)
