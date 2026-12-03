from PySide6.QtWidgets import QComboBox, QPushButton, QSpinBox

from petiverse.app import Application
from petiverse.settings import SettingsManager


def test_dashboard_workflow(qapp, qtbot, tmp_path, make_package):
    controller = Application(qapp, SettingsManager(tmp_path / "profile"))
    view = controller.dashboard
    qtbot.addWidget(view)
    view.show()
    try:
        assert len(controller.manager.instances) == 0
        add = next(
            button
            for button in view.findChildren(QPushButton)
            if button.text() == "Add to desktop" and button.isVisible()
        )
        add.click()
        view.spawn("ember")
        assert len(controller.manager.instances) == 2
        view.open_page("Active Pets")
        size = next(
            field
            for field in view.content_scroll.widget().findChildren(QSpinBox)
            if field.accessibleName() == "Size"
        )
        size.setValue(150)
        hidden = next(
            button
            for button in view.content_scroll.widget().findChildren(QPushButton)
            if button.text() == "Hide"
        )
        hidden.click()
        view.visibility.click()
        assert controller.manager.hidden and not controller.manager.timer.isActive()

        view.tutorial.begin()
        assert view.tutorial.isVisible()
        view.tutorial.go(1)
        assert view.theme_button.property("tourTarget")
        view.theme_button.click()
        assert controller.profile.preferences.theme in {"dark", "light"}
        view.tutorial.finish()
        assert controller.profile.preferences.tutorial_done
        view.open_page("Settings")
        view.content_scroll.widget().findChild(QComboBox).setCurrentIndex(1)
        assert view.heading.text() == "Настройки"
        view.open_page("Import")
        view.import_paths([make_package()])
        qtbot.waitUntil(lambda: view.job is None, timeout=5000)
        assert len(controller.definitions) == 2
        assert "Импортировано питомцев" in view.status.text()
        profile = SettingsManager(tmp_path / "profile").load()
        assert profile.preferences.language == "ru" and profile.preferences.hidden
        assert profile.preferences.tutorial_done
        assert profile.pets[0].hidden and profile.pets[0].size == 150
    finally:
        controller.shutdown()
        qapp.aboutToQuit.disconnect(controller.shutdown)
        controller.manager.deleteLater()
        controller.autosave_timer.deleteLater()
        controller.fullscreen_timer.deleteLater()
        controller.tray.deleteLater()
        controller.sound.deleteLater()
