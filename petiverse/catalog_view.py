from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .collection import collection_name, collection_terms
from .sprites import AnimationEngine

PAGE_SIZE = 35
CATEGORIES = (
    ("character", "Characters"),
    ("creature", "Creatures"),
    ("object", "Objects"),
)


def plain(parent=None):
    widget = QLabel(parent)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    return widget


class Result(QObject):
    completed = Signal(str, object, bool)


class Job(QRunnable):
    def __init__(self, name, function):
        super().__init__()
        self.name, self.function = name, function
        self.result = Result()

    def run(self):
        try:
            data = self.function()
        except (OSError, ValueError, RecursionError):
            self.result.completed.emit(self.name, None, False)
        else:
            self.result.completed.emit(self.name, data, True)


class CatalogView(QWidget):
    installed = Signal(object)
    spawn = Signal(str)

    def __init__(self, owner, repository):
        super().__init__(owner)
        self.owner, self.repository = owner, repository
        self.entries, self.jobs = {}, {}
        self.filtered, self.offset = [], 0
        self.preview = None
        self.preview_slug = None
        self.requested_slug = None
        self.preview_failed = False
        self.message = ""
        self.offline = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.playback = QTimer(self, interval=100)
        self.playback.timeout.connect(self.animate)
        self.debounce = QTimer(self, interval=180, singleShot=True)
        self.debounce.timeout.connect(self.request_preview)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.textChanged.connect(self.filter_entries)
        filters.addWidget(self.search, 1)
        self.category = QComboBox()
        self.category.currentIndexChanged.connect(self.filter_entries)
        filters.addWidget(self.category)
        self.sort = QComboBox()
        self.sort.currentIndexChanged.connect(self.filter_entries)
        filters.addWidget(self.sort)
        self.reload = QPushButton()
        self.reload.clicked.connect(lambda: self.load(True))
        filters.addWidget(self.reload)
        root.addLayout(filters)
        columns = QHBoxLayout()
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.selection_changed)
        columns.addWidget(self.list, 1)
        detail = QFrame()
        detail.setObjectName("Panel")
        layout = QVBoxLayout(detail)
        layout.setContentsMargins(15, 12, 15, 12)
        self.art = plain()
        self.art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.art.setFixedHeight(112)
        layout.addWidget(self.art)
        self.name = plain()
        self.name.setObjectName("PetName")
        layout.addWidget(self.name)
        self.credit = plain()
        self.credit.setObjectName("Muted")
        layout.addWidget(self.credit)
        self.description = plain()
        self.description.setMaximumHeight(110)
        layout.addWidget(self.description)
        layout.addStretch()
        self.action = QPushButton()
        self.action.setObjectName("Primary")
        self.action.clicked.connect(self.install_or_spawn)
        layout.addWidget(self.action)
        self.add = QPushButton()
        self.add.clicked.connect(self.spawn_selected)
        layout.addWidget(self.add)
        columns.addWidget(detail, 1)
        root.addLayout(columns, 1)
        pagination = QHBoxLayout()
        self.previous, self.next = QPushButton(), QPushButton()
        self.previous.clicked.connect(lambda: self.page(-PAGE_SIZE))
        self.next.clicked.connect(lambda: self.page(PAGE_SIZE))
        self.count = plain()
        pagination.addWidget(self.previous)
        pagination.addWidget(self.count, 1)
        pagination.addWidget(self.next)
        root.addLayout(pagination)
        self.status = plain()
        root.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        root.addWidget(self.progress)
        self.retranslate()

    def retranslate(self):
        t = self.owner.translate_ui
        self.search.setPlaceholderText(t("Search Petdex"))
        self.search.setAccessibleName(t("Search Petdex"))
        self.reload.setText(t("Refresh"))
        self.previous.setText(t("Previous"))
        self.next.setText(t("Next"))
        for combo, options in (
            (self.category, (("", "All categories"), *CATEGORIES)),
            (
                self.sort,
                (("featured", "Catalog order"), ("az", "Name A–Z"), ("za", "Name Z–A")),
            ),
        ):
            old = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for value, title in options:
                combo.addItem(t(title), value)
            combo.setCurrentIndex(max(0, combo.findData(old)))
            combo.blockSignals(False)
        self.filter_entries()

    def title(self, pet):
        return collection_name(
            self.owner.profile.preferences.language, pet.slug, pet.name, catalog=True
        )

    def query_text(self, pet):
        return f"{self.title(pet)} {pet.name} {pet.slug} {pet.author} {collection_terms(pet.slug)}".casefold()

    def filter_entries(self):
        query = self.search.text().casefold().split()
        category = self.category.currentData()
        self.filtered = [
            pet
            for pet in self.entries.values()
            if (not category or pet.category == category)
            and all(part in self.query_text(pet) for part in query)
        ]
        order = self.sort.currentData()
        if order in {"az", "za"}:
            self.filtered.sort(
                key=lambda pet: self.title(pet).casefold(), reverse=order == "za"
            )
        self.offset = 0
        self.page(0)

    def page(self, change):
        self.offset = max(0, self.offset + change)
        current = self.selected()
        self.list.blockSignals(True)
        self.list.clear()
        selected_row = 0
        for row, pet in enumerate(self.filtered[self.offset : self.offset + PAGE_SIZE]):
            item = QListWidgetItem(self.title(pet))
            item.setData(Qt.ItemDataRole.UserRole, pet.slug)
            self.list.addItem(item)
            if current and pet.slug == current.slug:
                selected_row = row
        self.list.setCurrentRow(selected_row if self.list.count() else -1)
        self.list.blockSignals(False)
        self.previous.setEnabled(self.offset > 0)
        self.next.setEnabled(self.offset + PAGE_SIZE < len(self.filtered))
        self.count.setText(
            self.owner.translate_ui("{count} results", count=len(self.filtered))
        )
        self.selection_changed()

    def selected(self):
        item = self.list.currentItem()
        return self.entries.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def installed_id(self, slug):
        return next(
            (
                pet.id
                for pet in self.owner.definitions.values()
                if pet.catalog_slug == slug
            ),
            None,
        )

    def start(self, name, function):
        if name not in self.jobs:
            job = Job(name, function)
            job.result.completed.connect(self.completed)
            self.jobs[name] = job
            self.pool.start(job)
            self.render_status()

    def load(self, force=False):
        self.message = ""
        self.start("manifest", lambda: self.repository.entries(force))

    def selection_changed(self, *_):
        pet = self.selected()
        slug = pet.slug if pet else None
        if slug != self.preview_slug:
            self.preview_slug = slug
            self.preview = None
            self.preview_failed = False
            self.art.clear()
            self.description.clear()
            self.debounce.start()
        self.render_detail()

    def request_preview(self):
        pet = self.selected()
        if (
            self.isVisible()
            and pet
            and not self.preview
            and not self.preview_failed
            and "preview" not in self.jobs
        ):
            self.requested_slug = pet.slug
            self.start("preview", lambda: (pet.slug, self.repository.preview(pet)))
            self.render_detail()

    def render_detail(self):
        pet = self.selected()
        t = self.owner.translate_ui
        installed = self.installed_id(pet.slug) if pet else None
        self.name.setText(self.title(pet) if pet else "")
        self.credit.setText(
            " · ".join(
                filter(
                    None,
                    (
                        pet.author,
                        t(dict(CATEGORIES).get(pet.category, pet.category)),
                    ),
                )
            )
            if pet
            else ""
        )
        self.action.setText(t("Installed" if installed else "Install"))
        self.action.setEnabled(
            bool(pet and not installed and "install" not in self.jobs)
        )
        self.add.setText(t("Add to desktop"))
        self.add.setEnabled(installed is not None)
        self.add.setVisible(installed is not None)
        if not self.preview:
            self.art.setText(
                t("Preview unavailable" if self.preview_failed else "Loading preview…")
                if pet
                else ""
            )
        self.render_status()

    def render_status(self):
        self.reload.setEnabled("manifest" not in self.jobs)
        self.progress.setVisible(bool({"manifest", "install"} & self.jobs.keys()))
        if "manifest" in self.jobs:
            message = "Loading Petdex…"
        elif "install" in self.jobs:
            message = "Installing pets…"
        else:
            message = self.message or (
                "Showing the saved catalog." if self.offline else ""
            )
        self.status.setText(self.owner.translate_ui(message))

    def completed(self, name, data, ok):
        self.jobs.pop(name, None)
        if name == "manifest":
            if ok:
                self.entries, self.offline = data
                self.filter_entries()
            else:
                self.message = "Petdex is unavailable. Try refreshing."
        elif name == "preview":
            pet = self.selected()
            if ok and pet and data[0] == pet.slug:
                sprite, description = data[1]
                self.preview = AnimationEngine(sprite, self.owner.manager.loader)
                self.description.setText(description)
                self.animate()
            elif not ok and pet and self.requested_slug == pet.slug:
                self.preview_failed = True
            if not self.preview and not self.preview_failed:
                self.debounce.start()
        elif name == "install":
            if ok:
                self.installed.emit(data)
            self.message = "Pet installed." if ok else "Installation failed. Try again."
        self.render_detail()

    def animate(self):
        if self.preview and self.isVisible():
            ok = self.owner.set_preview(
                self.art,
                self.preview,
                0 if self.owner.profile.preferences.animations_paused else 0.10,
            )
            if not ok:
                self.preview = None
                self.preview_failed = True
                self.render_detail()

    def install_or_spawn(self):
        pet = self.selected()
        if pet and not self.installed_id(pet.slug):
            self.start("install", lambda: self.repository.install(pet))
            self.render_detail()

    def spawn_selected(self):
        pet = self.selected()
        installed = self.installed_id(pet.slug) if pet else None
        if installed:
            self.spawn.emit(installed)

    def update_playback(self):
        if self.isVisible() and not self.owner.profile.preferences.animations_paused:
            self.playback.start()
        else:
            self.playback.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self.update_playback()
        if not self.entries and not self.message:
            self.load()
        self.request_preview()

    def hideEvent(self, event):
        self.playback.stop()
        super().hideEvent(event)
