from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QMenu, QPushButton, QSlider, QVBoxLayout


def show_desktop_menu(view, instance, position):
    t = view.translate_ui
    state = instance.state
    menu = QMenu(view)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    if instance.animation.sprite.clips.get("happy") not in (
        None,
        instance.animation.sprite.clips["idle"],
    ):
        menu.addAction(t("Pet"), lambda: view.pet_reaction(instance))
    menu.addAction(
        t("Resume movement" if state.paused else "Stop movement"),
        lambda: view.set_instance_flag(instance, "paused", not state.paused),
    )
    menu.addAction(
        t("Allow roaming" if state.pinned else "Pin in place"),
        lambda: view.set_instance_flag(instance, "pinned", not state.pinned),
    )
    if instance.movement.platform is not None:
        menu.addAction(
            t("Allow walking on window" if state.window_rest else "Sit on window"),
            lambda: view.set_instance_flag(
                instance, "window_rest", not state.window_rest
            ),
        )
    menu.addAction(t("Change size"), lambda: resize_dialog(view, instance))
    menu.addSeparator()
    menu.addAction(
        t("Disable mouse interaction"),
        lambda: view.set_instance_flag(instance, "mouse_ignored", True),
    )
    menu.addAction(t("Hide"), lambda: view.toggle_instance(instance))
    menu.addAction(t("Remove from desktop"), lambda: view.remove_instance(state.id))
    menu.addSeparator()
    menu.addAction(t("Settings"), view.open_settings)
    menu.popup(position)


def resize_dialog(view, instance):
    dialog = QDialog(view)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(view.translate_ui("Change size"))
    layout = QVBoxLayout(dialog)
    value = QLabel()
    layout.addWidget(value)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(48, 384)
    slider.setValue(instance.state.size)
    slider.setAccessibleName(view.translate_ui("Size"))
    layout.addWidget(slider)

    def size_changed(size):
        value.setText(f"{size} {view.translate_ui('px')}")
        if instance.state.id in view.manager.instances:
            view.resize_instance(instance, size)

    size_changed(instance.state.size)
    slider.setTracking(False)
    slider.valueChanged.connect(size_changed)
    done = QPushButton(view.translate_ui("Done"))
    done.clicked.connect(dialog.accept)
    layout.addWidget(done)
    dialog.finished.connect(
        lambda _: view.refresh() if view.page == "Active Pets" else None
    )
    dialog.open()
