from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QObject,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .catalog import CatalogRepository
from .catalog_view import CatalogView
from .collection import COLLECTION, CollectionJob, collection_name
from .desktop_menu import show_desktop_menu
from .i18n import import_error, translate
from .importer import ImportManager, ImportProblem
from .pets import BUILTIN, PetManager
from .settings import LibraryOptions, Profile
from .sprites import ASSETS, AnimationEngine
from .theme import is_dark, stylesheet, update_palette
from .tutorial import Tutorial

PAGES = {
    "My Pets": "Pick a companion and bring it onto your desktop.",
    "Favorites": "Keep your favorite companions together.",
    "Starter collection": "Install your favorite characters together or one by one.",
    "Catalog": "Find and install pets from Petdex.",
    "Active Pets": "Manage each companion on your desktop.",
    "Import": "Add a Codex or PetDex companion to your library.",
    "Settings": "Choose how Petiverse runs on your computer.",
}


def label(text, name="", wrap=False):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.clicked.connect(action)
    return widget


def panel(name="Panel"):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def number(value, low, high, suffix, action, name):
    widget = QSpinBox()
    widget.setAccelerated(True)
    widget.setKeyboardTracking(False)
    widget.setRange(low, high)
    widget.setValue(value)
    widget.setSuffix(suffix)
    widget.setAccessibleName(name)
    widget.valueChanged.connect(action)
    return widget


class ImportSignals(QObject):
    finished = Signal(list, list)


class ImportJob(QRunnable):
    def __init__(self, importer, sources):
        super().__init__()
        self.importer = importer
        self.sources = sources
        self.signals = ImportSignals()

    def run(self):
        results, failures = [], []
        for source in self.sources:
            try:
                results.append(self.importer.install(source))
            except ImportProblem as error:
                failures.append((source.name, error.code))
            except OSError:
                failures.append((source.name, "storage"))
        self.signals.finished.emit(results, failures)


class Dashboard(QWidget):
    settings_changed = Signal(str, object)
    save_requested = Signal()
    visibility_requested = Signal()

    def __init__(
        self,
        profile: Profile,
        definitions: dict,
        manager: PetManager,
        importer: ImportManager,
        has_tray: bool,
        windows: bool,
    ):
        super().__init__()
        self.setObjectName("Root")
        self.profile, self.definitions, self.manager = profile, definitions, manager
        self.importer, self.has_tray, self.windows = importer, has_tray, windows
        self.setWindowTitle("Petiverse")
        self.setWindowIcon(QIcon(str(ASSETS / "petiverse.ico")))

        self.setMinimumSize(850, 530)
        self.resize(1000, 690)
        self.page = "My Pets"
        self.status_data: tuple[str, dict] = ("", {})
        self.previews: list[tuple[QLabel, AnimationEngine]] = []
        self.catalog = CatalogView(
            self, CatalogRepository(importer.library.parent / "catalog-cache", importer)
        )
        self.catalog.hide()
        self.catalog.installed.connect(self.catalog_installed)
        self.catalog.spawn.connect(self.spawn)
        self.job: ImportJob | None = None
        self.collection_job: CollectionJob | None = None
        self.collection_progress = (0, 0)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.preview_timer = QTimer(self, interval=100)
        self.preview_timer.timeout.connect(self.animate_previews)
        self.manager.changed.connect(self.refresh)
        self.tutorial = Tutorial(self)
        self.manager.dragged.connect(self.tutorial.pet_dragged)
        self.manager.context_requested.connect(self.desktop_menu)
        self.render_shell()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)

    def translate_ui(self, key, **values):
        return translate(self.profile.preferences.language, key, **values)

    def render_shell(self):
        tutorial_visible = not self.tutorial.isHidden()
        self.tutorial.clear_target()
        self.tutorial.setParent(self)
        self.catalog.hide()
        self.catalog.setParent(self)
        self.catalog.retranslate()
        base = self.layout()
        if base is None:
            base = QHBoxLayout(self)
            base.setContentsMargins(0, 0, 0, 0)
            base.setSpacing(0)
        else:
            if not isinstance(base, QHBoxLayout):
                raise RuntimeError("Unexpected dashboard layout")
            while base.count():
                widget = base.takeAt(0).widget()
                widget.hide()
                widget.deleteLater()

        sidebar = panel("Sidebar")
        sidebar.setFixedWidth(244)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(18, 23, 18, 22)
        sidebar_layout.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(9)
        icon = label("")
        icon.setPixmap(QIcon(str(ASSETS / "petiverse.ico")).pixmap(QSize(35, 35)))
        brand.addWidget(icon)
        brand.addWidget(label("Petiverse", "Wordmark"), 1)
        sidebar_layout.addLayout(brand)
        sidebar_layout.addSpacing(22)
        self.navigation = QButtonGroup(sidebar)
        for name in PAGES:
            nav = button(
                self.translate_ui(name), lambda _, key=name: self.open_page(key), "Nav"
            )
            nav.setCheckable(True)
            nav.setProperty("page", name)
            self.navigation.addButton(nav)
            sidebar_layout.addWidget(nav)
        sidebar_layout.addStretch()
        rule = panel("SidebarRule")
        rule.setFixedHeight(1)
        sidebar_layout.addWidget(rule)
        sidebar_layout.addSpacing(8)
        self.counter = label("", "SidebarStatus")
        sidebar_layout.addWidget(self.counter)
        self.visibility = button("", self.visibility_requested.emit, "Visibility")
        sidebar_layout.addWidget(self.visibility)
        base.addWidget(sidebar)

        content = QWidget()
        self.content = QVBoxLayout(content)
        self.content.setContentsMargins(26, 25, 26, 16)
        self.content.setSpacing(8)
        self.heading = label("", "PageTitle")
        self.description = label("", "Muted", True)
        header = QHBoxLayout()
        header.addWidget(self.heading, 1)
        self.theme_button = button("", self.toggle_theme, "ThemeSwitch")
        self.theme_button.setFixedSize(44, 40)
        header.addWidget(self.theme_button)
        self.content.addLayout(header)
        self.content.addWidget(self.description)
        self.content.addWidget(self.tutorial)
        self.tutorial.setVisible(tutorial_visible)
        self.tutorial.retranslate()
        self.content.addSpacing(12)
        self.content_scroll = QScrollArea()
        self.content_scroll.setWidgetResizable(True)
        self.content.addWidget(self.content_scroll, 1)
        self.status = label("", "Status", True)
        self.content.addWidget(self.status)
        base.addWidget(content, 1)
        self.set_status(*self.status_data)
        self.apply_theme()
        self.refresh()

    def apply_theme(self, *_):
        dark = is_dark(self.profile.preferences.theme)
        update_palette(dark)
        self.setStyleSheet(stylesheet(dark))
        title = self.translate_ui(
            "Switch to light theme" if dark else "Switch to dark theme"
        )
        self.theme_button.setText("☀" if dark else "☾")
        self.theme_button.setToolTip(title)
        self.theme_button.setAccessibleName(title)

    def toggle_theme(self):
        choice = "light" if is_dark(self.profile.preferences.theme) else "dark"
        self.settings_changed.emit("theme", choice)
        if self.page == "Settings":
            self.refresh()

    def choice(self, key, options):
        control = QComboBox()
        for value, caption in options:
            control.addItem(self.translate_ui(caption), value)
        control.setCurrentIndex(
            control.findData(getattr(self.profile.preferences, key))
        )
        control.currentIndexChanged.connect(
            lambda _: self.settings_changed.emit(key, control.currentData())
        )
        return control

    def set_status(self, message, values=None):
        self.status_data = (message, values or {})
        self.status.setText(self.translate_ui(message, **self.status_data[1]))
        self.status.setVisible(bool(message))

    def update_sidebar(self):
        hidden = self.manager.hidden
        self.visibility.setText(
            self.translate_ui("Show all pets" if hidden else "Hide all pets")
        )
        self.counter.setText(
            self.translate_ui("{count} active", count=len(self.manager.instances))
        )

    def open_page(self, page):
        self.page = page
        self.set_status("")
        self.refresh()

    def refresh(self):
        self.tutorial.clear_target()
        self.update_sidebar()
        for nav in self.navigation.buttons():
            nav.setChecked(nav.property("page") == self.page)
        self.heading.setText(self.translate_ui(self.page))
        self.description.setText(self.translate_ui(PAGES[self.page]))
        self.previews.clear()
        self.preview_timer.stop()
        self.catalog.hide()
        self.catalog.setParent(self)
        page = QWidget()
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 0, 2)
        body.setSpacing(12)
        if self.page in {"My Pets", "Favorites"}:
            self.library_page(body)
        elif self.page == "Starter collection":
            self.collection_page(body)
        elif self.page == "Catalog":
            body.addWidget(self.catalog, 1)
            self.catalog.show()
            self.catalog.render_detail()
        elif self.page == "Active Pets":
            self.active_page(body)
        elif self.page == "Import":
            self.import_page(body)
        else:
            self.settings_page(body)
        if self.page != "Catalog":
            body.addStretch()
        previous_position = self.content_scroll.verticalScrollBar().value()
        previous = self.content_scroll.takeWidget()
        if previous is not None:
            previous.deleteLater()
        self.content_scroll.setWidget(page)
        self.content_scroll.verticalScrollBar().setValue(previous_position)
        self.start_previews()
        self.tutorial.highlight()

    def library_page(self, body):
        definitions = sorted(
            self.definitions.values(),
            key=lambda pet: (pet.id != BUILTIN.id, pet.name.casefold()),
        )
        if self.page == "Favorites":
            definitions = [
                pet
                for pet in definitions
                if self.profile.options.get(
                    pet.id, LibraryOptions(self.profile.preferences.default_size)
                ).favorite
            ]
            if not definitions:
                body.addWidget(
                    self.callout(
                        "No favorites yet",
                        "Mark a pet as a favorite in your library.",
                        [
                            button(
                                self.translate_ui("Open library"),
                                lambda: self.open_page("My Pets"),
                                "Primary",
                            )
                        ],
                    )
                )
        for index, definition in enumerate(definitions):
            card = panel()
            row = QHBoxLayout(card)
            row.setContentsMargins(13, 13, 15, 13)
            row.setSpacing(17)
            well = panel("PreviewWell")
            well.setFixedSize(143, 139)
            image = label("")
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setFixedSize(107, 107)
            animation = AnimationEngine(definition.sprite, self.manager.loader)
            self.previews.append((image, animation))
            preview_layout = QVBoxLayout(well)
            preview_layout.addWidget(image, alignment=Qt.AlignmentFlag.AlignCenter)
            row.addWidget(well)
            content = QVBoxLayout()
            content.setSpacing(6)
            name = label(self.pet_name(definition), "PetName", True)
            content.addWidget(name)
            content.addWidget(
                label(
                    self.translate_ui(
                        "Built-in pet"
                        if definition.id == BUILTIN.id
                        else "Imported pet"
                    ),
                    "Muted",
                )
            )
            copies = [
                pet
                for pet in self.manager.instances.values()
                if pet.state.pet_id == definition.id
            ]
            if copies:
                content.addWidget(
                    label(
                        self.translate_ui("{count} active", count=len(copies)), "Muted"
                    )
                )
            content.addSpacing(3)
            options = self.profile.options.get(
                definition.id, LibraryOptions(self.profile.preferences.default_size)
            )
            settings = QHBoxLayout()
            settings.setSpacing(9)
            self.pet_fields(
                settings,
                options.size,
                options.activity,
                lambda size, key=definition.id: self.set_option(key, "size", size),
                lambda activity, key=definition.id: self.set_option(
                    key, "activity", activity
                ),
            )
            content.addLayout(settings)
            actions = QHBoxLayout()
            add = button(
                self.translate_ui("Add to desktop"),
                lambda _, key=definition.id: self.spawn(key),
                "Primary",
            )
            if index == 0:
                add.setProperty("tourRole", "first")
            actions.addWidget(add)
            favorite = button(
                "★" if options.favorite else "☆",
                lambda _, key=definition.id: self.favorite(key),
                "Quiet",
            )
            favorite_title = self.translate_ui(
                "Remove from favorites" if options.favorite else "Add to favorites"
            )
            favorite.setToolTip(favorite_title)
            favorite.setAccessibleName(favorite_title)
            actions.addWidget(favorite)
            if copies:
                show = all(pet.state.hidden for pet in copies)
                actions.addWidget(
                    button(
                        self.translate_ui("Show" if show else "Hide"),
                        lambda _, items=copies, hidden=not show: self.hide_copies(
                            items, hidden
                        ),
                        "Quiet",
                    )
                )
            if definition.id != BUILTIN.id:
                remove = button(
                    self.translate_ui("Remove"),
                    lambda _, key=definition.id: self.uninstall(key),
                    "Quiet",
                )
                remove.setEnabled(self.job is None)
                actions.addWidget(remove)
            actions.addStretch()
            content.addSpacing(3)
            content.addLayout(actions)
            row.addLayout(content, 1)
            body.addWidget(card)

    def pet_name(self, definition):
        return collection_name(
            self.profile.preferences.language, definition.catalog_slug, definition.name
        )

    def favorite(self, pet_id):
        options = self.profile.options.setdefault(
            pet_id, LibraryOptions(self.profile.preferences.default_size)
        )
        self.set_option(pet_id, "favorite", not options.favorite)
        self.refresh()

    def hide_copies(self, copies, hidden):
        for pet in copies:
            pet.state.hidden = hidden
        self.manager.apply_visibility()
        self.save_requested.emit()
        self.refresh()

    def collection_page(self, body):
        installed = {pet.catalog_slug for pet in self.definitions.values()}
        pending = [
            item
            for item in COLLECTION
            if (item.get("slug") or item.get("zip")) and item["key"] not in installed
        ]
        action = button(
            self.translate_ui("Install all"),
            lambda: self.start_collection(pending),
            "Primary",
        )
        action.setEnabled(bool(pending and self.collection_job is None))
        action.setProperty("tourRole", "collection")
        box = panel()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(15, 12, 15, 12)
        layout.addWidget(action, alignment=Qt.AlignmentFlag.AlignLeft)
        self.collection_bar = QProgressBar()
        self.collection_bar.setFormat(self.translate_ui("Installed packages %v / %m"))
        self.collection_bar.setVisible(self.collection_job is not None)
        count, total = self.collection_progress
        self.collection_bar.setRange(0, total)
        self.collection_bar.setValue(count)
        layout.addWidget(self.collection_bar)
        body.addWidget(box)
        language = self.profile.preferences.language
        for item in COLLECTION:
            card = panel()
            row = QHBoxLayout(card)
            row.setContentsMargins(13, 9, 13, 9)
            row.addWidget(label(item[language], "Field"), 1)
            row.addWidget(label(self.translate_ui(item["series"]), "Muted"))
            if item["key"] in installed:
                row.addWidget(label(self.translate_ui("Installed"), "Muted"))
            elif item.get("slug") or item.get("zip"):
                install = button(
                    self.translate_ui("Install"),
                    lambda _, entry=item: self.start_collection([entry]),
                )
                install.setEnabled(self.collection_job is None)
                row.addWidget(install)
            else:
                row.addWidget(label(self.translate_ui("Package not found"), "Muted"))
            body.addWidget(card)

    def start_collection(self, items):
        if self.collection_job is not None or not items:
            return
        job = CollectionJob(self.catalog.repository, items)
        self.collection_job = job
        self.collection_progress = (0, len(items))
        job.signals.progress.connect(self.update_collection_progress)
        job.signals.completed.connect(self.collection_finished)
        self.pool.start(job)
        self.set_status("Installing pets…")
        self.refresh()

    def update_collection_progress(self, count, total):
        self.collection_progress = (count, total)
        if self.page == "Starter collection":
            self.collection_bar.setValue(count)

    def collection_finished(self, installed, failures):
        self.collection_job = None
        for definition in installed:
            self.definitions[definition.id] = definition
        self.refresh()
        if failures:
            names = ", ".join(
                item[self.profile.preferences.language] for item in failures
            )
            self.set_status("Could not install: {names}. Try again.", {"names": names})
        else:
            self.set_status("Imported {count} pet(s).", {"count": len(installed)})

    def pet_fields(self, row, size, activity, resize, adjust):
        for caption, value, low, high, suffix, callback in (
            ("Size", size, 48, 384, " " + self.translate_ui("px"), resize),
            ("Activity", activity, 0, 200, "%", adjust),
        ):
            field = label(self.translate_ui(caption), "Field")
            spin = number(
                value, low, high, suffix, callback, self.translate_ui(caption)
            )
            field.setBuddy(spin)
            row.addWidget(field)
            row.addWidget(spin)
        row.addStretch()

    def active_page(self, body):
        if not self.manager.instances:
            body.addWidget(
                self.callout(
                    "No active pets",
                    "Choose a pet from your library to get started.",
                    [
                        button(
                            self.translate_ui("Open library"),
                            lambda: self.open_page("My Pets"),
                            "Primary",
                        )
                    ],
                )
            )
            return
        for index, instance in enumerate(self.manager.instances.values()):
            state = instance.state
            card = panel()
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 13, 16, 13)
            title_row = QHBoxLayout()
            title_row.addWidget(
                label(self.pet_name(instance.definition), "PetName", True), 1
            )
            hidden = state.hidden or self.manager.hidden
            caption = (
                "Hidden"
                if hidden
                else "Paused for fullscreen"
                if self.manager.fullscreen
                else "On desktop"
            )
            title_row.addWidget(label(self.translate_ui(caption), "Muted"))
            title_row.addWidget(
                button(
                    self.translate_ui("Show" if state.hidden else "Hide"),
                    lambda _, pet=instance: self.toggle_instance(pet),
                )
            )
            title_row.addWidget(
                button(
                    self.translate_ui("Remove"),
                    lambda _, key=state.id: self.remove_instance(key),
                    "Quiet",
                )
            )
            layout.addLayout(title_row)
            controls = QHBoxLayout()
            self.pet_fields(
                controls,
                state.size,
                state.activity,
                lambda size, pet=instance: self.resize_instance(pet, size),
                lambda activity, pet=instance: self.adjust_instance(pet, activity),
            )
            layout.addLayout(controls)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(48, 384)
            slider.setValue(state.size)
            slider.setTracking(False)
            slider.setAccessibleName(self.translate_ui("Size"))
            if index == 0:
                slider.setProperty("tourRole", "size")
            size_field = controls.itemAt(1).widget()
            if not isinstance(size_field, QSpinBox):
                raise RuntimeError("Missing pet size control")
            slider.valueChanged.connect(size_field.setValue)
            size_field.valueChanged.connect(slider.setValue)
            controls.insertWidget(2, slider, 1)
            if state.mouse_ignored:
                layout.addWidget(
                    button(
                        self.translate_ui("Enable mouse interaction"),
                        lambda _, pet=instance: self.set_instance_flag(
                            pet, "mouse_ignored", False
                        ),
                    ),
                    alignment=Qt.AlignmentFlag.AlignLeft,
                )
            body.addWidget(card)

    def callout(self, title, hint, buttons, name="Panel"):
        card = panel(name)
        box = QVBoxLayout(card)
        box.setContentsMargins(25, 28, 25, 28)
        box.setSpacing(8)
        box.addWidget(label(self.translate_ui(title), "SectionTitle", True))
        box.addWidget(label(self.translate_ui(hint), "Muted", True))
        box.addSpacing(7)
        row = QHBoxLayout()
        for action in buttons:
            row.addWidget(action)
        row.addStretch()
        box.addLayout(row)
        return card

    def import_page(self, body):
        self.setAcceptDrops(True)
        actions = [
            button(self.translate_ui("Choose file"), self.choose_file, "Primary"),
            button(self.translate_ui("Choose folder"), self.choose_folder),
            button(self.translate_ui("Local Codex pets"), self.choose_codex),
        ]
        for action in actions:
            action.setEnabled(self.job is None)
        body.addWidget(
            self.callout(
                "Drop a pet package here",
                "ZIP, JSON or a folder containing pet.json",
                actions,
                "DropZone",
            )
        )

    def settings_page(self, body):
        preferences = self.profile.preferences
        general = panel()
        grid = QGridLayout(general)
        grid.setContentsMargins(17, 13, 17, 13)
        grid.setSpacing(9)
        grid.setColumnStretch(0, 1)
        grid.addWidget(label(self.translate_ui("General"), "SectionTitle"), 0, 0, 1, 2)
        language = QComboBox()
        language.addItem("English", "en")
        language.addItem("Русский", "ru")
        language.setCurrentIndex(language.findData(preferences.language))
        language.currentIndexChanged.connect(
            lambda _: self.settings_changed.emit("language", language.currentData())
        )
        caption = label(self.translate_ui("Language"), "Field")
        caption.setBuddy(language)
        grid.addWidget(caption, 1, 0)
        grid.addWidget(language, 1, 1)
        settings = (
            ("volume", "Sound volume", 0, 100, "%"),
            ("frequency", "Random action frequency", 0, 200, "%"),
            (
                "default_size",
                "Default pet size",
                48,
                384,
                " " + self.translate_ui("px"),
            ),
            ("limit", "Active pet limit", 1, 20, ""),
        )
        for row, (key, caption, low, high, suffix) in enumerate(settings, 2):
            field = label(self.translate_ui(caption), "Field")
            spin = number(
                getattr(preferences, key),
                low,
                high,
                suffix,
                lambda value, option=key: self.settings_changed.emit(option, value),
                self.translate_ui(caption),
            )
            field.setBuddy(spin)
            grid.addWidget(field, row, 0)
            grid.addWidget(spin, row, 1)
        grid.addWidget(
            self.check("autostart", "Start with Windows", self.windows), 6, 0, 1, 2
        )
        theme = self.choice(
            "theme", (("system", "System"), ("light", "Light"), ("dark", "Dark"))
        )
        grid.addWidget(label(self.translate_ui("Theme"), "Field"), 7, 0)
        grid.addWidget(theme, 7, 1)
        body.addWidget(general)
        desktop = panel()
        layout = QVBoxLayout(desktop)
        layout.setContentsMargins(17, 13, 17, 13)
        layout.addWidget(label(self.translate_ui("Desktop behavior"), "SectionTitle"))
        fall_row = QHBoxLayout()
        fall_row.addWidget(label(self.translate_ui("Fall speed"), "Field"), 1)
        fall_row.addWidget(
            self.choice(
                "fall_speed", (("slow", "Slow"), ("normal", "Normal"), ("fast", "Fast"))
            )
        )
        layout.addWidget(self.check("on_top", "Always on top"))
        layout.addWidget(
            self.check(
                "click_through",
                "Click-through",
                hint="Allow the mouse to pass through every pet.",
            )
        )
        layout.addWidget(
            self.check(
                "power_saving",
                "Power saving",
                hint="Lower the animation and movement refresh rate.",
            )
        )
        layout.addWidget(
            self.check("pause_fullscreen", "Hide during fullscreen apps", self.windows)
        )
        layout.addWidget(self.check("animations_paused", "Pause all animations"))
        body.addWidget(desktop)
        physics = panel()
        controls = QVBoxLayout(physics)
        controls.setContentsMargins(17, 13, 17, 13)
        controls.addWidget(label(self.translate_ui("Pet physics"), "SectionTitle"))
        controls.addWidget(
            self.check(
                "advanced_physics",
                "Throw and window physics",
                hint="Turn off to restore vertical dropping without window platforms.",
            )
        )
        controls.addLayout(fall_row)
        for key, caption, maximum in (
            ("throw_strength", "Throw strength", 150),
            ("collision_elasticity", "Collision bounce", 45),
        ):
            option_row = QHBoxLayout()
            field = label(self.translate_ui(caption), "Field")
            control = number(
                getattr(preferences, key),
                0,
                maximum,
                "%",
                lambda value, option=key: self.settings_changed.emit(option, value),
                self.translate_ui(caption),
            )
            field.setBuddy(control)
            option_row.addWidget(field, 1)
            option_row.addWidget(control)
            controls.addLayout(option_row)
        controls.addWidget(
            self.check("window_platforms", "Use window tops as platforms", self.windows)
        )
        controls.addWidget(
            self.check("window_roaming", "Roam and jump from windows", self.windows)
        )
        body.addWidget(physics)
        social = panel()
        social_controls = QVBoxLayout(social)
        social_controls.setContentsMargins(17, 13, 17, 13)
        social_controls.addWidget(
            label(self.translate_ui("Pet social life"), "SectionTitle")
        )
        for key, caption in (
            ("social_enabled", "Enable social interactions"),
            ("social_bubbles", "Show emoji bubbles"),
            ("social_activities", "Allow shared activities"),
        ):
            social_controls.addWidget(self.check(key, caption))
        for key, caption, low, high, suffix in (
            ("social_frequency", "Social interaction frequency", 25, 175, "%"),
            ("social_limit", "Simultaneous social scenes", 1, 2, ""),
        ):
            social_row = QHBoxLayout()
            field = label(self.translate_ui(caption), "Field")
            control = number(
                getattr(preferences, key),
                low,
                high,
                suffix,
                lambda value, option=key: self.settings_changed.emit(option, value),
                self.translate_ui(caption),
            )
            field.setBuddy(control)
            social_row.addWidget(field, 1)
            social_row.addWidget(control)
            social_controls.addLayout(social_row)
        body.addWidget(social)
        body.addWidget(
            button(self.translate_ui("Start tutorial"), self.tutorial.begin),
            alignment=Qt.AlignmentFlag.AlignLeft,
        )

    def check(self, key, text, supported=True, hint=""):
        control = QCheckBox(self.translate_ui(text))
        control.setChecked(
            getattr(self.profile.preferences, key) if supported else False
        )
        control.setEnabled(supported)
        if not supported or hint:
            control.setToolTip(self.translate_ui(hint if supported else "Windows only"))
        control.toggled.connect(
            lambda enabled: self.settings_changed.emit(key, enabled)
        )
        return control

    def set_option(self, pet_id, key, value):
        options = self.profile.options.setdefault(
            pet_id, LibraryOptions(self.profile.preferences.default_size)
        )
        setattr(options, key, value)
        self.save_requested.emit()

    def spawn(self, pet_id):
        if len(self.manager.instances) >= self.profile.preferences.limit:
            self.set_status(
                "The active pet limit is {limit}.",
                {"limit": self.profile.preferences.limit},
            )
            return
        options = self.profile.options.get(
            pet_id, LibraryOptions(self.profile.preferences.default_size)
        )
        try:
            instance = self.manager.add(self.definitions[pet_id], size=options.size)
        except (OSError, ValueError):
            self.set_status("Some library entries could not be loaded.")
            return
        instance.state.activity = options.activity
        self.tutorial.pet_added()
        self.set_status("")
        self.save_requested.emit()

    def uninstall(self, pet_id):
        if self.job is not None:
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Petiverse")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(
            self.translate_ui(
                "Remove {name} from the library and desktop?",
                name=self.pet_name(self.definitions[pet_id]),
            )
        )
        confirm = dialog.addButton(
            self.translate_ui("Remove"), QMessageBox.ButtonRole.DestructiveRole
        )
        cancel = dialog.addButton(
            self.translate_ui("Cancel"), QMessageBox.ButtonRole.RejectRole
        )
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() is not confirm:
            return
        try:
            self.importer.remove(pet_id)
        except (OSError, ImportProblem):
            self.set_status("Could not remove the pet.")
            return
        path = self.definitions.pop(pet_id).sprite.path
        self.profile.options.pop(pet_id, None)
        self.previews.clear()
        for key, pet in list(self.manager.instances.items()):
            if pet.state.pet_id == pet_id:
                self.manager.remove(key)
        self.manager.loader.discard(path)
        self.refresh()
        self.save_requested.emit()

    def pet_reaction(self, instance):
        instance.behavior.react()
        instance.behavior.state = "happy"
        self.manager.interacted.emit()

    def desktop_menu(self, instance_id, point):
        if instance_id in self.manager.instances:
            show_desktop_menu(self, self.manager.instances[instance_id], point)

    def open_settings(self):
        self.open_page("Settings")
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def set_instance_flag(self, instance, key, enabled):
        setattr(instance.state, key, enabled)
        if key == "pinned":
            instance.movement.velocity_x = 0
            if enabled:
                instance.movement.falling = False
                instance.movement.landing = 0
            elif self.manager.screens and instance.movement.platform is None:
                instance.movement.release(
                    self.manager.screens, surfaces=instance.surfaces
                )
        self.manager.apply_visibility()
        self.refresh()
        self.save_requested.emit()

    def toggle_instance(self, instance):
        instance.state.hidden = not instance.state.hidden
        self.manager.apply_visibility()
        self.refresh()
        self.save_requested.emit()

    def remove_instance(self, instance_id):
        self.manager.remove(instance_id)
        self.save_requested.emit()

    def resize_instance(self, instance, size):
        instance.resize(size, self.manager.screens)
        self.save_requested.emit()

    def adjust_instance(self, instance, activity):
        instance.state.activity = activity
        self.save_requested.emit()

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.translate_ui("Choose file"),
            "",
            self.translate_ui("Pet packages (*.zip *.json)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if path:
            self.import_paths([Path(path)])

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            self.translate_ui("Choose folder"),
            options=QFileDialog.Option.DontUseNativeDialog
            | QFileDialog.Option.ShowDirsOnly,
        )
        if folder:
            self.import_paths([Path(folder)])

    def choose_codex(self):
        try:
            paths = self.importer.codex_sources()
        except OSError:
            paths = []
        if not paths:
            self.set_status("No local Codex pets were found.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.translate_ui("Local Codex pets"))
        dialog.resize(460, 360)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            label(
                self.translate_ui("Select pets to copy to your Petiverse library."),
                "Muted",
                True,
            )
        )
        listing = QListWidget()
        listing.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        listing.addItems([path.name for path in paths])
        layout.addWidget(listing, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button(self.translate_ui("Cancel"), dialog.reject))
        execute = button(self.translate_ui("Import selected"), dialog.accept, "Primary")
        execute.setEnabled(False)
        listing.itemSelectionChanged.connect(
            lambda: execute.setEnabled(bool(listing.selectedItems()))
        )
        actions.addWidget(execute)
        layout.addLayout(actions)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.import_paths(
                [paths[listing.row(item)] for item in listing.selectedItems()]
            )

    def import_paths(self, sources):
        if self.job is not None:
            return
        self.job = ImportJob(self.importer, sources)
        self.job.signals.finished.connect(self.imported)
        self.pool.start(self.job)
        self.set_status("Importing pets…")
        self.refresh()

    def catalog_installed(self, definition):
        self.definitions[definition.id] = definition
        if self.page != "Catalog":
            self.refresh()

    def imported(self, results, failures):
        self.job = None
        for definition in results:
            self.definitions[definition.id] = definition
        self.refresh()
        if results:
            self.set_status(
                "Imported {count} pet(s).",
                {"count": len({item.id for item in results})},
            )
        elif failures:
            self.set_status("Import failed")
        if failures:
            dialog = QMessageBox(self)
            dialog.setWindowTitle(self.translate_ui("Import failed"))
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(
                "\n".join(
                    f"{name} — {import_error(self.profile.preferences.language, reason)}"
                    for name, reason in failures[:10]
                )
                + (f"\n… (+{len(failures) - 10})" if len(failures) > 10 else "")
            )
            dialog.setIcon(QMessageBox.Icon.Warning)
            dialog.finished.connect(dialog.deleteLater)
            dialog.open()

    def dragEnterEvent(self, event):
        if self.page == "Import" and self.job is None and event.mimeData().hasUrls():
            if all(url.isLocalFile() for url in event.mimeData().urls()):
                event.acceptProposedAction()

    def dropEvent(self, event):
        if self.page == "Import" and self.job is None and event.mimeData().hasUrls():
            paths = [
                Path(url.toLocalFile())
                for url in event.mimeData().urls()
                if url.isLocalFile()
            ]
            if paths:
                self.import_paths(paths)
                event.acceptProposedAction()

    @staticmethod
    def set_preview(image, animation, delta):
        try:
            pixmap, _ = animation.frame("idle", delta, 1)
        except (OSError, ValueError):
            image.clear()
            return False
        if image.property("frame") != pixmap.cacheKey():
            image.setProperty("frame", pixmap.cacheKey())
            image.setPixmap(
                pixmap.scaled(
                    107,
                    107,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
            )

        return True

    def animate_previews(self):
        if not self.isVisible() or self.isMinimized():
            return
        delta = (
            0
            if self.profile.preferences.animations_paused
            else self.preview_timer.interval() / 1000
        )
        healthy = []
        for image, animation in self.previews:
            if image.visibleRegion().isEmpty() or self.set_preview(
                image, animation, delta
            ):
                healthy.append((image, animation))
            else:
                image.setText(self.translate_ui("Preview unavailable"))
        self.previews = healthy
        if not healthy:
            self.preview_timer.stop()

    def start_previews(self):
        self.preview_timer.setInterval(
            250 if self.profile.preferences.power_saving else 100
        )
        if self.profile.preferences.animations_paused:
            self.preview_timer.stop()
            self.animate_previews()
        elif self.previews and self.isVisible() and not self.isMinimized():
            self.preview_timer.start()
            QTimer.singleShot(0, self, self.animate_previews)

    def showEvent(self, event):
        super().showEvent(event)
        self.start_previews()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self.preview_timer.stop()
            else:
                self.start_previews()

    def hideEvent(self, event):
        self.preview_timer.stop()
        super().hideEvent(event)

    def stop_workers(self):
        self.catalog.repository.cancelled.set()
        self.catalog.debounce.stop()
        self.catalog.playback.stop()
        self.preview_timer.stop()
        for pool in (self.catalog.pool, self.pool):
            pool.clear()
        for pool in (self.catalog.pool, self.pool):
            pool.waitForDone()

    def closeEvent(self, event):
        if self.has_tray:
            self.hide()
            event.ignore()
        else:
            event.accept()
