import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLockFile, QStandardPaths, QTimer, QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from .dashboard import Dashboard
from .i18n import QtLanguage, translate
from .importer import ImportManager
from .pets import BUILTIN, PetManager, PetState
from .settings import MAX_ACTIVE_PETS, SettingsManager
from .sprites import ASSETS
from .tray import TrayController
from .windows import WINDOWS, fullscreen_active, set_autostart


class Application:
    def __init__(self, app: QApplication, settings: SettingsManager):
        self.settings = settings
        self.stopping = False
        self.unrestored_pets: list[PetState] = []
        self.profile = settings.load()
        self.language = QtLanguage(app)
        self.language.apply(self.profile.preferences.language)
        self.importer = ImportManager(settings.root / "pets")
        try:
            installed, errors = self.importer.scan()
        except OSError:
            installed, errors = [], ["library"]
        self.definitions = {
            definition.id: definition for definition in [BUILTIN, *installed]
        }
        self.manager = PetManager(app)
        self.dashboard = Dashboard(
            self.profile,
            self.definitions,
            self.manager,
            self.importer,
            QSystemTrayIcon.isSystemTrayAvailable(),
            WINDOWS,
        )
        self.tray = TrayController(
            self.dashboard,
            self.toggle_visibility,
            self.toggle_click_through,
            app.quit,
            app,
        )
        self.fullscreen_timer = QTimer(app, interval=750)
        self.fullscreen_timer.timeout.connect(self.update_fullscreen)
        self.autosave_timer = QTimer(app, interval=12_000)
        self.autosave_timer.timeout.connect(self.save)
        self.autosave_timer.start()
        self.sound = QSoundEffect(app)
        self.sound.setSource(QUrl.fromLocalFile(str(ASSETS / "chime.wav")))
        self.dashboard.settings_changed.connect(self.update_setting)
        self.dashboard.save_requested.connect(self.save)
        self.dashboard.visibility_requested.connect(self.toggle_visibility)
        self.manager.interacted.connect(self.interaction)
        app.aboutToQuit.connect(self.shutdown)
        self.apply_settings()
        for state in self.profile.pets:
            if (
                state.pet_id in self.definitions
                and len(self.manager.instances) < MAX_ACTIVE_PETS
            ):
                try:
                    self.manager.add(self.definitions[state.pet_id], state)
                    continue
                except (OSError, ValueError):
                    errors.append(state.pet_id)
            elif state.pet_id not in self.definitions:
                errors.append(state.pet_id)
            self.unrestored_pets.append(state)
        if errors:
            self.dashboard.set_status("Some library entries could not be loaded.")
        if self.settings.warning:
            self.dashboard.set_status(
                "Settings were unreadable. Default values were restored."
            )
        if self.profile.first_run:
            self.save()

    def save(self):
        self.profile.pets = [
            pet.state for pet in self.manager.instances.values()
        ] + self.unrestored_pets
        try:
            self.settings.save(self.profile)
        except OSError:
            self.dashboard.set_status("Could not save settings.")

    def update_setting(self, key, value):
        if key == "autostart":
            try:
                set_autostart(value)
            except OSError:
                self.dashboard.set_status("Could not change Windows startup.")
                self.dashboard.refresh()
                return
        setattr(self.profile.preferences, key, value)
        self.apply_settings()
        if key == "language":
            self.language.apply(value)
            self.dashboard.render_shell()
        elif key == "theme":
            self.dashboard.apply_theme()
        self.save()

    def apply_settings(self):
        prefs = self.profile.preferences
        self.manager.hidden = prefs.hidden
        self.manager.animations_paused = prefs.animations_paused
        self.manager.on_top = prefs.on_top
        self.manager.click_through = prefs.click_through
        self.manager.frequency = prefs.frequency / 100
        self.manager.set_power_saving(prefs.power_saving)
        self.manager.set_fall_speed(prefs.fall_speed)
        self.manager.configure_physics(
            prefs.advanced_physics,
            prefs.throw_strength / 100,
            prefs.collision_elasticity / 100,
            WINDOWS and prefs.window_platforms,
            prefs.window_roaming,
        )
        self.manager.configure_social(
            prefs.social_enabled,
            prefs.social_frequency / 100,
            prefs.social_bubbles,
            prefs.social_activities,
            prefs.social_limit,
        )
        self.sound.setVolume(prefs.volume / 100)
        if WINDOWS and prefs.pause_fullscreen:
            if not self.fullscreen_timer.isActive():
                self.fullscreen_timer.start()
        else:
            self.fullscreen_timer.stop()
        self.update_fullscreen()
        self.manager.apply_visibility()
        self.dashboard.update_sidebar()
        self.dashboard.start_previews()
        self.dashboard.catalog.update_playback()
        self.tray.refresh(prefs.language, prefs.hidden, prefs.click_through)

    def update_fullscreen(self):
        hidden = self.fullscreen_timer.isActive() and fullscreen_active()
        if hidden != self.manager.fullscreen:
            self.manager.fullscreen = hidden
            self.manager.apply_visibility()
            if self.dashboard.page == "Active Pets":
                self.dashboard.refresh()

    def interaction(self):
        if self.sound.volume() and not self.sound.isPlaying():
            self.sound.play()
        self.save()

    def toggle_visibility(self):
        self.update_setting("hidden", not self.profile.preferences.hidden)
        if self.dashboard.page == "Active Pets":
            self.dashboard.refresh()

    def toggle_click_through(self):
        self.update_setting("click_through", not self.profile.preferences.click_through)
        self.dashboard.refresh()

    def shutdown(self):
        if self.stopping:
            return
        self.stopping = True
        self.autosave_timer.stop()
        self.fullscreen_timer.stop()
        self.tray.hide()
        self.save()
        self.manager.close()
        self.dashboard.stop_workers()


def smoke_test(app):
    """Exercise the frozen runtime and packaged assets with temporary settings."""
    import json

    from PIL import Image, ImageDraw

    from .social.interaction import Scene

    with TemporaryDirectory(prefix="petiverse-smoke-") as folder:
        root = Path(folder)
        controller = Application(app, SettingsManager(root / "profile"))
        controller.dashboard.show()
        first = controller.manager.add(BUILTIN, size=80)
        source = root / "sample"
        source.mkdir()
        sheet = Image.new("RGBA", (1536, 1872))
        ImageDraw.Draw(sheet).ellipse((30, 60, 140, 180), fill="#e68b54")
        sheet.save(source / "spritesheet.webp", lossless=True)
        (source / "pet.json").write_text(
            json.dumps(
                {
                    "displayName": "Smoke test",
                    "spritesheetPath": "spritesheet.webp",
                }
            ),
            encoding="utf-8",
        )
        definition = controller.importer.install(source)
        instance = controller.manager.add(definition, size=80)
        manager = controller.manager
        social_valid = False
        if manager.screens:
            screen = manager.screens[0]
            feet = screen.bottom() + 1
            for pet, inset in ((first, 100), (instance, 230)):
                pet.movement.x = screen.left() + inset
                pet.movement.y = feet - pet.state.size
                pet.movement.release(manager.screens)
                pet.place()
            participants = manager.social_participants()
            pair = (first.state.id, instance.state.id)
            if all(key in participants for key in pair):
                scene = Scene(
                    pair, participants[pair[0]].support, ("😊", "❤️", "👍", "😊"), 0.6
                )
                manager.social.scenes.append(scene)
                manager.update_social_views()
                bubble = manager.props.bubbles[pair]
                social_valid = bubble.isVisible() and not bubble.grab().isNull()
                scene.activity, scene.elapsed = "tea", 0.8
                manager.update_social_views()
                table = manager.props.tables[pair]
                social_valid &= table.isVisible() and not table.grab().isNull()
                manager.cancel_social()
                social_valid &= not (manager.props.bubbles or manager.props.tables)
        valid = (
            social_valid
            and len(controller.manager.instances) == 2
            and not instance.overlay.frame.isNull()
            and not controller.dashboard.windowIcon().isNull()
            and (ASSETS / "chime.wav").is_file()
        )
        QTimer.singleShot(100, lambda: app.exit(0 if valid else 1))
        return app.exec()


def startup_notice(icon, text):
    message = QMessageBox()
    message.setWindowTitle("Petiverse")
    message.setIcon(icon)
    message.setText(text)
    message.exec()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Petiverse")
    app.setApplicationDisplayName("Petiverse")
    app.setStyle("Fusion")
    if len(sys.argv) == 5 and sys.argv[1] == "--platform-smoke-test":
        from .platform_smoke import platform_smoke

        return platform_smoke(
            app, int(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
        )
    if "--smoke-test" in sys.argv:
        return smoke_test(app)
    language = "ru"
    root = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        )
    )
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        startup_notice(
            QMessageBox.Icon.Critical, translate(language, "Could not save settings.")
        )
        return 1
    lock = QLockFile(str(root / "petiverse.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        startup_notice(
            QMessageBox.Icon.Information,
            translate(language, "Petiverse is already running. Check the system tray."),
        )
        return 0
    controller = Application(app, SettingsManager(root, language))
    app.setQuitOnLastWindowClosed(not controller.dashboard.has_tray)
    if "--background" not in sys.argv or not controller.dashboard.has_tray:
        controller.dashboard.show()
        if not controller.profile.preferences.tutorial_done:
            QTimer.singleShot(
                0, controller.dashboard, controller.dashboard.tutorial.begin
            )
    result = app.exec()
    lock.unlock()
    return result


if __name__ == "__main__":
    sys.exit(main())
