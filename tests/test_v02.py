import json

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from petiverse.app import Application
from petiverse.catalog import HOST, MANIFESTS, CatalogRepository
from petiverse.collection import COLLECTION, collection_name, install_collection
from petiverse.i18n import dictionary
from petiverse.settings import SettingsManager


def stop(controller, qapp):
    controller.shutdown()
    qapp.aboutToQuit.disconnect(controller.shutdown)
    for widget in (
        controller.manager,
        controller.autosave_timer,
        controller.fullscreen_timer,
        controller.tray,
        controller.sound,
        controller.dashboard,
    ):
        widget.deleteLater()


def test_catalog_ui_bilingual_install_and_reopen_offline(
    qapp, qtbot, tmp_path, make_package
):
    root = tmp_path / "profile"
    folder = make_package()
    controller = Application(qapp, SettingsManager(root, "ru"))
    view = controller.dashboard
    img = f"https://{HOST}/killua.png"
    conf = f"https://{HOST}/killua.json"
    payload = json.dumps(
        {
            "pets": [
                {
                    "slug": "killua",
                    "displayName": "Killua",
                    "kind": "character",
                    "submittedBy": "Example",
                    "spritesheetUrl": img,
                    "petJsonUrl": conf,
                }
            ]
        }
    ).encode()
    responses = {
        MANIFESTS[0]: payload,
        img: (folder / "spritesheet.png").read_bytes(),
        conf: (folder / "pet.json").read_bytes(),
    }
    view.catalog.repository = CatalogRepository(
        root / "cache", controller.importer, lambda url, limit: responses[url]
    )
    view.show()
    try:
        view.open_page("Catalog")
        qtbot.waitUntil(
            lambda: not view.catalog.jobs and bool(view.catalog.entries), timeout=5000
        )
        for text in ("Киллуа", "Killua"):
            view.catalog.search.setText(text)
            assert view.catalog.list.count() == 1
            assert view.catalog.list.item(0).text() == "Киллуа Золдик"
        view.catalog.action.click()
        qtbot.waitUntil(view.catalog.add.isEnabled, timeout=5000)
        view.catalog.spawn_selected()
        first = next(iter(controller.manager.instances.values()))
        view.favorite(first.definition.id)
        view.open_page("Favorites")
        assert len(view.previews) == 1
        assert view.pet_name(first.definition) == "Киллуа Золдик"
        view.set_instance_flag(first, "pinned", True)
        view.set_instance_flag(first, "mouse_ignored", True)
        controller.update_setting("animations_paused", True)
        assert first.overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
    finally:
        stop(controller, qapp)
        qapp.processEvents()

    reopened = Application(qapp, SettingsManager(root))
    try:
        restored = next(iter(reopened.manager.instances.values()))
        assert restored.state.pinned and restored.state.mouse_ignored
        assert reopened.manager.animations_paused
        assert reopened.profile.options[restored.definition.id].favorite
        assert reopened.dashboard.pet_name(restored.definition) == "Киллуа Золдик"
    finally:
        stop(reopened, qapp)


def test_desktop_mouse_drag_context_and_global_visibility(qapp, qtbot, tmp_path):
    controller = Application(qapp, SettingsManager(tmp_path))
    view = controller.dashboard
    view.show()
    try:
        view.spawn("ember")
        instance = next(iter(controller.manager.instances.values()))
        window = instance.overlay
        initial = window.pos()
        QTest.mousePress(window, Qt.MouseButton.LeftButton, pos=QPoint(50, 90))
        QTest.mouseMove(window, QPoint(70, 36))
        QTest.mouseRelease(window, Qt.MouseButton.LeftButton, pos=QPoint(70, 36))
        assert window.pos() != initial and instance.movement.falling
        QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=QPoint(50, 90))
        menu = view.findChild(QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly)
        assert menu is not None
        action = next(
            action
            for menu in view.findChildren(QMenu)
            for action in menu.actions()
            if action.text() == "Pin in place"
        )
        action.trigger()
        assert instance.state.pinned and not instance.movement.falling
        controller.toggle_visibility()
        assert not window.isVisible() and not controller.manager.timer.isActive()
        controller.toggle_visibility()
        assert window.isVisible()
    finally:
        stop(controller, qapp)


def test_old_profile_migration(tmp_path):
    settings = SettingsManager(tmp_path, "ru")
    settings.path.write_text(
        json.dumps(
            {
                "version": 1,
                "preferences": {"language": "en", "autostart": True},
                "library": {"ember": {"size": 170, "activity": 55}},
                "pets": [
                    {"id": "a" * 32, "pet_id": "ember", "x": 123, "y": 456, "size": 180}
                ],
            }
        ),
        encoding="utf-8",
    )
    profile = settings.load()
    assert profile.preferences.language == "en" and profile.preferences.autostart
    assert (
        profile.preferences.theme == "system"
        and profile.preferences.fall_speed == "slow"
    )
    assert profile.options["ember"].activity == 55
    assert (profile.pets[0].x, profile.pets[0].y, profile.pets[0].size) == (
        123,
        456,
        180,
    )


def test_translation_and_collection_configuration(tmp_path):
    assert dictionary("ru").keys() == dictionary("en").keys()
    assert collection_name("ru", "gon", "Gon") == "Гон Фрикс"
    assert len(COLLECTION) == 8
    missing = [item for item in COLLECTION if not (item.get("zip") or item.get("slug"))]
    assert {item["key"] for item in missing} == {"aki-hayakawa", "angel-devil"}
    repository = CatalogRepository(tmp_path, None, lambda *_: b"")
    installed, unavailable = install_collection(
        repository, missing, lambda count, total: None
    )
    assert not installed and unavailable == missing


def test_theme_palette_is_restored(qapp, tmp_path):
    controller = Application(qapp, SettingsManager(tmp_path))
    try:
        controller.update_setting("theme", "dark")
        dark_window = QApplication.palette().window().color().name()
        controller.update_setting("theme", "light")
        assert QApplication.palette().window().color().name() != dark_window
    finally:
        stop(controller, qapp)
