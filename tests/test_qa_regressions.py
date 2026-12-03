from io import BytesIO
from time import monotonic

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QLabel

from petiverse.app import Application
from petiverse.catalog import CatalogPet, CatalogRepository, fetch_response
from petiverse.importer import ImportManager
from petiverse.movement import MovementEngine
from petiverse.pets import PetState
from petiverse.settings import Preferences, Profile, SettingsManager


def test_truncated_http_body_reports_failure():
    class Response(BytesIO):
        headers = {"Content-Length": "30"}

    class Opener:
        def open(self, request, timeout):
            return Response(b'{"pets":[]}')

    with pytest.raises(OSError, match="Incomplete"):
        fetch_response(Opener(), None, 1024, monotonic() + 1)


def test_catalog_replaces_corrupt_cached_preview(make_package, tmp_path):
    source = make_package()
    metadata = "https://assets.petdex.dev/cat.json"
    image = "https://assets.petdex.dev/cat.png"
    responses = {
        metadata: (source / "pet.json").read_bytes(),
        image: (source / "spritesheet.png").read_bytes(),
    }
    repo = CatalogRepository(
        tmp_path / "cache",
        ImportManager(tmp_path / "pets"),
        lambda url, limit: responses[url],
    )
    pet = CatalogPet("cat", "Cat", "creature", "Author", image, metadata, 1)
    sprite, _ = repo.preview(pet)
    sprite.path.write_bytes(b"incomplete image")
    sprite, _ = repo.preview(pet)
    assert sprite.path.read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("filename", ["pet.json", "spritesheet.png"])
def test_reinstall_repairs_missing_parts(make_package, tmp_path, filename):
    source = make_package()
    manager = ImportManager(tmp_path / "pets")
    installed = manager.install(source)
    (installed.sprite.path.parent / filename).unlink()
    manager.install(source)
    assert manager.scan() == ([installed], [])


def test_walking_position_independent_of_frame_intervals():
    screen = [QRect(0, 0, 1920, 1080)]

    def travel(steps):
        movement = MovementEngine(100, 952, 128)
        for dt in steps:
            movement.advance(dt, 82, screen)
        return movement.x

    expected = travel([1 / 120] * 120)
    assert travel([1 / 30] * 30) == pytest.approx(expected, abs=0.08)
    assert travel([0.16] + [0.04] * 21) == pytest.approx(expected, abs=0.08)


@pytest.fixture
def controller(qapp, qtbot, tmp_path):
    app = Application(qapp, SettingsManager(tmp_path))
    qtbot.addWidget(app.dashboard)
    yield app
    app.shutdown()
    qapp.aboutToQuit.disconnect(app.shutdown)
    for obj in (
        app.manager,
        app.autosave_timer,
        app.fullscreen_timer,
        app.sound,
        app.tray,
    ):
        obj.deleteLater()


def test_unavailable_pet_keeps_existing_profile(qapp, qtbot, tmp_path):
    manager = SettingsManager(tmp_path)
    pet = PetState("pet-" + "a" * 24, 125, 220)
    manager.save(Profile(Preferences(), pets=[pet]))
    app = Application(qapp, SettingsManager(tmp_path))
    qtbot.addWidget(app.dashboard)
    try:
        app.save()
        assert manager.load().pets == [pet]
    finally:
        app.shutdown()
        qapp.aboutToQuit.disconnect(app.shutdown)
        for obj in (
            app.manager,
            app.autosave_timer,
            app.fullscreen_timer,
            app.sound,
            app.tray,
        ):
            obj.deleteLater()


def test_skipping_tutorial_cancels_pending_auto_advance(controller, qtbot):
    view = controller.dashboard
    view.show()
    view.tutorial.begin()
    view.tutorial.index = 4
    view.spawn("ember")
    view.tutorial.finish()
    qtbot.wait(20)
    assert view.tutorial.index == 4
    assert view.page == "My Pets"


def test_shutdown_releases_overlays_and_is_idempotent(controller):
    view = controller.dashboard
    view.spawn("ember")
    controller.shutdown()
    assert not controller.manager.instances
    assert not controller.manager.timer.isActive()
    controller.shutdown()
    assert len(controller.settings.load().pets) == 1


def test_temporary_settings_read_failure_preserves_original(monkeypatch, tmp_path):
    from pathlib import Path

    manager = SettingsManager(tmp_path)
    manager.save(Profile(Preferences(language="ru")))
    initial = manager.path.read_bytes()
    original_open = Path.open

    def fail_read(path, mode="r", *args, **kwargs):
        if path == manager.path and mode == "rb":
            raise PermissionError("temporarily unavailable")
        return original_open(path, mode, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail_read)
        fallback = manager.load()
        with pytest.raises(OSError):
            manager.save(fallback)

    assert manager.path.read_bytes() == initial
    assert manager.load().preferences.language == "ru"


def test_network_cancel_interrupts_current_read():
    from threading import Event

    cancelled = Event()

    class Response(BytesIO):
        headers = {}

        def read1(self, size=-1):
            cancelled.set()
            return b"first chunk"

    class Opener:
        def open(self, request, timeout):
            return Response()

    with pytest.raises(OSError, match="cancelled"):
        fetch_response(Opener(), None, 1024, monotonic() + 1, cancelled)


def test_shutdown_waits_for_cancelled_catalog_worker(controller, qtbot):
    from threading import Event

    view = controller.dashboard
    started = Event()
    finished = Event()

    def download(url, limit):
        started.set()
        view.catalog.repository.cancelled.wait(2)
        finished.set()
        raise OSError("download interrupted")

    view.catalog.repository.download = download
    view.show()
    view.open_page("Catalog")
    qtbot.waitUntil(started.is_set)
    controller.shutdown()
    assert finished.is_set()
    assert view.catalog.pool.activeThreadCount() == 0
    assert not view.catalog.repository.cache.joinpath("manifest.json").exists()


def test_tray_restores_mouse_control_and_reopens_hidden_panel(
    qapp, qtbot, monkeypatch, tmp_path
):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QSystemTrayIcon

    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    app = Application(qapp, SettingsManager(tmp_path))
    view = app.dashboard
    try:
        view.show()
        view.spawn("ember")
        overlay = next(iter(app.manager.instances.values())).overlay
        assert app.tray.isVisible()
        if qapp.platformName() == "offscreen":
            event = QCloseEvent()
            qapp.sendEvent(view, event)
            assert not event.isAccepted()
        else:
            view.close()
        assert not view.isVisible() and overlay.isVisible()
        app.tray.activate(QSystemTrayIcon.ActivationReason.Trigger)
        assert view.isVisible()
        enable = next(
            action
            for action in app.tray.menu.actions()
            if action.text() == "Enable click-through"
        )
        enable.trigger()
        assert overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
        disable = next(
            action
            for action in app.tray.menu.actions()
            if action.text() == "Disable click-through"
        )
        disable.trigger()
        assert not overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
    finally:
        app.shutdown()
        qapp.aboutToQuit.disconnect(app.shutdown)
        view.deleteLater()
        for obj in (
            app.manager,
            app.autosave_timer,
            app.fullscreen_timer,
            app.sound,
            app.tray,
        ):
            obj.deleteLater()


@pytest.mark.parametrize(
    "pattern", [(1 / 30,), (1 / 60,), (1 / 120,), (0.016, 0.18, 0.016, 0.04)]
)
def test_fall_reaches_work_area_with_consistent_time(pattern):
    from itertools import cycle

    area = QRect(-900, 50, 900, 700)
    movement = MovementEngine(-500, 70, 128)
    movement.release([area])
    assert movement.y == 70 and movement.velocity_y == 0
    elapsed = 0.0
    for dt in cycle(pattern):
        before = movement.y
        movement.advance(dt, 0, [area])
        elapsed += dt
        assert before <= movement.y <= 622
        assert movement.velocity_y <= movement.preset.terminal
        assert elapsed < 6
        if not movement.falling:
            break
    # The first landed sample can be one callback later than contact.
    assert elapsed >= 1.95 and elapsed - dt <= 2.4
    reference = MovementEngine(-500, 70, 128)
    reference.release([area])
    remaining = 2.25
    for dt in cycle(pattern):
        step = min(dt, remaining)
        reference.advance(step, 0, [area])
        remaining -= step
        if remaining <= 1e-8:
            break
    assert reference.y == pytest.approx(615.26, abs=0.12)
    assert movement.y == 622 and movement.landing > 0
    for _ in range(30):
        movement.advance(0.05, 0, [area])
    assert movement.y == 622 and not movement.falling and movement.landing == 0


def test_geometry_change_rehomes_pet(controller, monkeypatch):
    from petiverse import pets

    primary, secondary = QRect(0, 0, 900, 700), QRect(-800, 0, 800, 600)
    controller.manager.screens = [primary, secondary]
    instance = controller.manager.add(
        pets.BUILTIN, PetState("ember", -400, 450, size=128)
    )
    assert instance.state.x < 0
    changed = QRect(0, 0, 640, 480)
    monkeypatch.setattr(pets, "available_screens", lambda: [changed])
    controller.manager.refresh_screens()
    assert instance.state.x == 0
    assert instance.state.y == changed.height() - instance.state.size


def test_missing_sprite_after_import_does_not_break_library(
    controller, qtbot, make_package
):
    source = make_package()
    installed = controller.importer.install(source)
    installed.sprite.path.unlink()
    view = controller.dashboard
    view.show()
    view.catalog_installed(installed)
    qtbot.waitUntil(
        lambda: any(
            label.text() == "Preview unavailable" for label in view.findChildren(QLabel)
        )
    )
    view.spawn(installed.id)
    assert not controller.manager.instances
    assert "could not be loaded" in view.status.text()


@pytest.mark.parametrize("content", [b"", b"\x89PNG\r\n\x1a\n", b"not a valid image"])
def test_damaged_sprite_is_rejected_without_publishing(tmp_path, make_package, content):
    from petiverse.importer import ImportProblem

    source = make_package()
    (source / "spritesheet.png").write_bytes(content)
    manager = ImportManager(tmp_path / "pets")
    with pytest.raises(ImportProblem, match="image"):
        manager.install(source)
    assert manager.scan() == ([], [])


def test_sprite_crops_correct_frame_and_preserves_alpha(qapp, tmp_path):
    from PIL import Image, ImageDraw

    from petiverse.sprites import AnimationEngine, Clip, Sprite, SpriteLoader

    sheet = Image.new("RGBA", (48, 24))
    graphics = ImageDraw.Draw(sheet)
    graphics.rectangle((5, 5, 15, 15), fill="#ff0000")
    graphics.rectangle((29, 5, 39, 15), fill="#008000")
    path = tmp_path / "sheet.png"
    sheet.save(path)
    animation = AnimationEngine(
        Sprite(path, 24, 24, {"idle": Clip(0, (100, 100))}), SpriteLoader()
    )
    first, _ = animation.frame("idle", 0, 1)
    second, flipped = animation.frame("idle", 0.11, -1)
    assert first.toImage().pixelColor(0, 0).alpha() == 0
    assert second.toImage().pixelColor(0, 0).alpha() == 0
    assert first.toImage().pixelColor(8, 8).name() == "#ff0000"
    assert second.toImage().pixelColor(8, 8).name() == "#008000"
    assert first.size() == second.size() and flipped


def test_teaching_finishes_and_second_pet_is_created(controller, qtbot):
    from PySide6.QtWidgets import QPushButton

    view = controller.dashboard
    view.catalog.repository.download = lambda *_: b'{"pets":[]}'
    view.show()
    tutorial = view.tutorial
    tutorial.begin()
    tutorial.forward.click()
    tutorial.back.click()
    assert tutorial.index == 0
    for _ in range(4):
        tutorial.forward.click()
    assert tutorial.index == 4 and isinstance(tutorial.target, QPushButton)
    tutorial.target.click()
    qtbot.waitUntil(lambda: tutorial.index == 5)
    controller.manager.dragged.emit()
    assert tutorial.index == 6
    tutorial.forward.click()
    assert tutorial.index == 7 and isinstance(tutorial.target, QPushButton)
    tutorial.target.click()
    qtbot.waitUntil(lambda: tutorial.index == 8 and not view.catalog.jobs)
    assert len(controller.manager.instances) == 2 and view.page == "Catalog"
    tutorial.forward.click()
    assert tutorial.index == 9
    tutorial.forward.click()
    assert tutorial.isHidden() and controller.settings.load().preferences.tutorial_done


def test_windows_autostart_registry_round_trip_in_isolated_key(monkeypatch):
    import sys
    from uuid import uuid4

    from petiverse import windows

    if sys.platform != "win32":
        pytest.skip("Windows registry is unavailable")
    import winreg

    key = f"Software\\Petiverse-QA-{uuid4().hex}"
    monkeypatch.setattr(windows, "RUN_KEY", key)
    try:
        windows.set_autostart(True)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as registry:
            command, kind = winreg.QueryValueEx(registry, "Petiverse")
            assert command.endswith("--background") and kind == winreg.REG_SZ
        windows.set_autostart(False)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as registry:
            with pytest.raises(FileNotFoundError):
                winreg.QueryValueEx(registry, "Petiverse")
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


def test_unresolvable_local_manifest_is_an_import_error(monkeypatch, tmp_path):
    from pathlib import Path

    from petiverse.importer import ImportProblem

    path = tmp_path / "pet.json"
    path.write_text("{}")
    original = Path.resolve

    def resolve(current, *args, **kwargs):
        if current == path:
            raise RuntimeError("Symlink loop")
        return original(current, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(ImportProblem, match="path"):
        ImportManager(tmp_path / "pets").read(path)
