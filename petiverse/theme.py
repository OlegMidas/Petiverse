import json
import re
from functools import cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .sprites import ASSETS


def is_dark(choice):
    return choice == "dark" or (
        choice == "system"
        and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    )


@cache
def stylesheet(dark):
    css = (ASSETS / "interface.qss").read_text(encoding="utf-8")
    if dark:
        mapping = json.loads((ASSETS / "dark.json").read_text(encoding="utf-8"))
        css = re.sub(
            r"#[0-9a-f]{6}\b", lambda match: mapping.get(match[0], match[0]), css
        )
    if dark:
        css += "\nQPushButton#Primary { color: #292432; } QPushButton#Primary:disabled { color: #b8aab8; }"
    return css.replace("@assets@", ASSETS.as_posix())


def update_palette(dark):
    palette = QApplication.style().standardPalette()
    if dark:
        colors = {
            "Window": "#222129",
            "WindowText": "#ede7ef",
            "Base": "#34303b",
            "AlternateBase": "#2e2a35",
            "Text": "#ede7ef",
            "Button": "#35323e",
            "ButtonText": "#eee7f0",
            "Highlight": "#f0aa8e",
            "HighlightedText": "#1e171e",
            "ToolTipBase": "#35323e",
            "ToolTipText": "#ede7ef",
            "PlaceholderText": "#baaebf",
            "Link": "#f0aa8e",
            "Mid": "#494152",
        }
        for role_name, color in colors.items():
            palette.setColor(getattr(QPalette.ColorRole, role_name), QColor(color))
        for role in (
            QPalette.ColorRole.Text,
            QPalette.ColorRole.ButtonText,
            QPalette.ColorRole.WindowText,
        ):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#a49ba8"))
    QApplication.setPalette(palette)
