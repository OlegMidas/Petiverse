from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .i18n import translate
from .sprites import ASSETS


class TrayController(QSystemTrayIcon):
    def __init__(self, dashboard, toggle, toggle_mouse, quit_app, parent):
        super().__init__(QIcon(str(ASSETS / "petiverse.ico")), parent)
        self.dashboard = dashboard
        self.toggle = toggle
        self.toggle_mouse = toggle_mouse
        self.quit_app = quit_app
        self.setToolTip("Petiverse")
        self.menu = QMenu(dashboard)
        self.setContextMenu(self.menu)
        self.activated.connect(self.activate)
        if dashboard.has_tray:
            self.show()

    def activate(self, reason):
        if reason in (self.ActivationReason.Trigger, self.ActivationReason.DoubleClick):
            self.show_dashboard()

    def show_dashboard(self, settings=False):
        if settings:
            self.dashboard.open_page("Settings")
        if self.dashboard.isMinimized():
            self.dashboard.showNormal()
        else:
            self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def refresh(self, language, hidden, click_through):
        self.menu.clear()
        self.menu.addAction(translate(language, "Open Petiverse"), self.show_dashboard)
        self.menu.addAction(
            translate(language, "Settings"), lambda: self.show_dashboard(settings=True)
        )
        self.menu.addAction(
            translate(language, "Show all pets" if hidden else "Hide all pets"),
            self.toggle,
        )
        self.menu.addAction(
            translate(
                language,
                "Disable click-through" if click_through else "Enable click-through",
            ),
            self.toggle_mouse,
        )
        self.menu.addSeparator()
        self.menu.addAction(translate(language, "Quit"), self.quit_app)
