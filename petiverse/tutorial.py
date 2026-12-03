from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

STEPS = (
    (
        "Welcome to Petiverse",
        "Bring a companion onto your desktop and make it your own.",
        "My Pets",
        "",
    ),
    (
        "Choose a theme",
        "Use the sun or moon in the header to change the look.",
        "My Pets",
        "theme",
    ),
    (
        "Starter collection",
        "Install the available characters together. You can continue offline.",
        "Starter collection",
        "collection",
    ),
    (
        "Choose your first pet",
        "Find a companion in your library. Ember is ready to use.",
        "My Pets",
        "first",
    ),
    (
        "Bring it onto your desktop",
        "Use the highlighted button to add a pet.",
        "My Pets",
        "first",
    ),
    (
        "Try dragging your pet",
        "Hold the left mouse button, move your pet upward and release it.",
        "Active Pets",
        "",
    ),
    (
        "Adjust its size",
        "Move the highlighted slider or enter a size.",
        "Active Pets",
        "size",
    ),
    (
        "Add a second pet",
        "Add another companion or a second copy of the same pet.",
        "My Pets",
        "first",
    ),
    (
        "Explore Petdex",
        "Use search and categories to find new pets and install them directly.",
        "Catalog",
        "search",
    ),
    (
        "Hide and bring back your pets",
        "Use the highlighted button or the tray menu at any time.",
        "Active Pets",
        "visibility",
    ),
)


class Tutorial(QFrame):
    def __init__(self, dashboard):
        super().__init__(dashboard)
        self.setObjectName("Panel")
        self.dashboard = dashboard
        self.index = 0
        self.target = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        self.title = QLabel()
        self.title.setObjectName("SectionTitle")
        self.tip = QLabel()
        self.tip.setWordWrap(True)
        row = QHBoxLayout()
        self.skip = QPushButton()
        self.back = QPushButton()
        self.forward = QPushButton()
        self.forward.setObjectName("Primary")
        self.skip.clicked.connect(self.finish)
        self.back.clicked.connect(lambda: self.go(-1))
        self.forward.clicked.connect(lambda: self.go(1))
        row.addWidget(self.skip)
        row.addStretch()
        row.addWidget(self.back)
        row.addWidget(self.forward)
        layout.addWidget(self.title)
        layout.addWidget(self.tip)
        layout.addLayout(row)
        self.hide()

    def begin(self):
        self.index = 0
        self.show()
        self.display()

    def retranslate(self):
        key, note, _, _ = STEPS[self.index]
        t = self.dashboard.translate_ui
        self.title.setText(f"{self.index + 1} / {len(STEPS)} · {t(key)}")
        self.tip.setText(t(note))
        self.skip.setText(t("Skip"))
        self.back.setText(t("Back"))
        self.forward.setText(t("Done" if self.index == len(STEPS) - 1 else "Next"))
        self.back.setEnabled(self.index > 0)

    def display(self):
        _, _, page, _ = STEPS[self.index]
        self.retranslate()
        self.dashboard.open_page(page)
        self.highlight()

    def clear_target(self):
        if self.target is not None:
            self.target.setProperty("tourTarget", False)
            self.target.style().unpolish(self.target)
            self.target.style().polish(self.target)
            self.target = None

    def highlight(self):
        self.clear_target()
        if self.isHidden():
            return
        key = STEPS[self.index][3]
        targets = {
            "theme": self.dashboard.theme_button,
            "visibility": self.dashboard.visibility,
            "search": self.dashboard.catalog.search,
        }
        target = targets.get(key)
        if target is None and key:
            target = next(
                (
                    widget
                    for widget in self.dashboard.content_scroll.widget().findChildren(
                        QWidget
                    )
                    if widget.property("tourRole") == key
                ),
                None,
            )
        if target is not None and target.isVisibleTo(self.dashboard):
            self.target = target
            target.setProperty("tourTarget", True)
            target.style().unpolish(target)
            target.style().polish(target)
            if self.dashboard.content_scroll.isAncestorOf(target):
                self.dashboard.content_scroll.ensureWidgetVisible(target, 12, 12)
        self.tip.setText(
            ("↳ " if self.target else "")
            + self.dashboard.translate_ui(STEPS[self.index][1])
        )

    def go(self, delta):
        next_step = self.index + delta
        if next_step == len(STEPS):
            self.finish()
        elif next_step >= 0:
            self.index = next_step
            self.display()

    def pet_added(self):
        if not self.isHidden() and self.index in (4, 7):
            starting_step = self.index

            def advance_if_current():
                if not self.isHidden() and self.index == starting_step:
                    self.go(1)

            QTimer.singleShot(0, self, advance_if_current)

    def pet_dragged(self):
        if not self.isHidden() and self.index == 5:
            self.go(1)

    def finish(self):
        self.clear_target()
        self.hide()
        self.dashboard.profile.preferences.tutorial_done = True
        self.dashboard.save_requested.emit()
