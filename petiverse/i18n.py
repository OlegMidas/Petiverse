import json
from functools import cache

from PySide6.QtCore import QLibraryInfo, QTranslator

from .sprites import ASSETS


@cache
def dictionary(language):
    suffix = "ru" if language == "ru" else "en"
    return json.loads((ASSETS / f"{suffix}.json").read_text(encoding="utf-8"))


def translate(language, key, **values):
    label = dictionary(language).get(key, key)
    return label.format(**values) if values else label


def import_error(language, key):
    table = dictionary(language)
    return table.get(f"import.{key}", table["import.read"])


class QtLanguage:
    def __init__(self, app):
        self.app = app
        self.translator = QTranslator(app)
        self.current = None

    def apply(self, language):
        if language != self.current:
            self.current = language
            self.app.removeTranslator(self.translator)
            if language == "ru" and self.translator.load(
                "qtbase_ru",
                QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
            ):
                self.app.installTranslator(self.translator)
