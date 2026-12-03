"""Bounded diagnostic for the frozen Windows build and an external HWND."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QPoint, QTimer

from .app import Application
from .pets import BUILTIN
from .settings import SettingsManager


def platform_smoke(app, hwnd: int, control: Path, result: Path) -> int:
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory(prefix="petiverse-platform-") as folder:
        controller = Application(app, SettingsManager(Path(folder)))
        controller.update_setting("pause_fullscreen", False)
        manager = controller.manager
        if app.platformName() != "windows" or not manager.use_windows:
            result.write_text("Windows Qt platform and window physics required")
            controller.shutdown()
            return 1
        seated = manager.add(BUILTIN, size=72)
        thrown = manager.add(BUILTIN, size=72)
        screen = app.primaryScreen()
        dpr = screen.devicePixelRatio()
        timer = QTimer(app, interval=20)
        stage = "place"
        started = monotonic()
        before = None
        moved = None

        def finish(message: str, success: bool = False):
            timer.stop()
            result.write_text(f"DPR {dpr:g}: {message}", encoding="utf-8")
            app.exit(0 if success else 1)

        def check():
            nonlocal stage, started, before, moved
            elapsed = monotonic() - started
            if elapsed > (35 if stage == "hold" else 8):
                finish(f"timed out in {stage}")
                return
            tops = [
                edge
                for edge in manager.window_manager.snapshot()
                if edge.identity[0] == hwnd
            ]
            if stage == "place" and tops:
                edge = max(tops, key=lambda top: top.right - top.left)
                if edge.right - edge.left < 300:
                    return
                before = edge
                for pet, inset, above, velocity in (
                    (seated, 90, 3, (0.0, 0.0)),
                    (thrown, 160, 35, (105.0, -100.0)),
                ):
                    pet.overlay.dragged.emit(
                        QPoint(round(edge.left + inset), round(edge.y - 72 - above))
                    )
                    pet.overlay.release_velocity = velocity
                    pet.overlay.released.emit(True)
                # Pause autonomous walking of the thrown pet, without changing its flight.
                thrown.roam_windows = False
                stage, started = "arc", monotonic()
            elif stage == "arc":
                if seated.movement.sitting is None or not seated.state.window_rest:
                    finish("gentle drop did not remain seated")
                elif thrown.movement.sitting is not None:
                    if thrown.movement.sitting.hwnd != hwnd:
                        finish("throw landed on another window")
                    else:
                        stage, started = "hold", monotonic()
            elif stage == "hold" and before is not None:
                for pet in (seated, thrown):
                    seat = pet.movement.sitting
                    if (
                        seat is None
                        or seat.hwnd != hwnd
                        or abs(pet.overlay.y() + pet.overlay.height() - before.y) > 1
                    ):
                        finish("lost contact during the 30-second hold")
                        return
                if elapsed >= 30:
                    control.write_text("move", encoding="ascii")
                    stage, started = "follow", monotonic()
            elif (
                stage == "follow"
                and before is not None
                and tops
                and tops[0].y != before.y
            ):
                edge = tops[0]
                if (
                    all(
                        pet.movement.sitting is not None
                        and pet.movement.sitting.hwnd == hwnd
                        and abs(pet.overlay.y() + 72 - edge.y) <= 1
                        and abs(
                            pet.overlay.x()
                            + pet.overlay.width() / 2
                            - edge.window_left
                            - pet.movement.sitting.offset_x
                        )
                        <= 1
                        for pet in (seated, thrown)
                    )
                    and edge.window_right - edge.window_left
                    < before.window_right - before.window_left
                ):
                    moved = edge
                    control.write_text("minimize", encoding="ascii")
                    stage, started = "fall", monotonic()
            elif (
                stage == "fall"
                and moved is not None
                and not tops
                and all(
                    pet.movement.sitting is None and pet.overlay.y() + 72 > moved.y + 2
                    for pet in (seated, thrown)
                )
            ):
                control.write_text("restore", encoding="ascii")
                stage, started = "restore", monotonic()
            elif stage == "restore" and tops:
                edge = max(tops, key=lambda top: top.right - top.left)
                seated.overlay.dragged.emit(
                    QPoint(round(edge.left + 90), round(edge.y - 75))
                )
                seated.overlay.released.emit(True)
                if (
                    seated.movement.sitting is None
                    or seated.movement.sitting.hwnd != hwnd
                ):
                    finish("could not reseat after restoring the window")
                    return
                moved = edge
                control.write_text("close", encoding="ascii")
                stage, started = "close", monotonic()
            elif (
                stage == "close"
                and moved is not None
                and not tops
                and seated.movement.sitting is None
                and seated.overlay.y() + 72 > moved.y + 2
            ):
                finish(
                    "gentle drop, arc, two pets seated for 30 s, move, resize, minimize, close and fall passed",
                    True,
                )

        timer.timeout.connect(check)
        timer.start()
        return app.exec()
