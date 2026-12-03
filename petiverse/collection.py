import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QRunnable, Signal

from .importer import MAX_ZIP
from .sprites import ASSETS

ALTERNATE_HOST = "pets.ydb-qdrant.tech"
COLLECTION = json.loads((ASSETS / "starter.json").read_text(encoding="utf-8"))
BY_SLUG = {
    slug: item
    for item in COLLECTION
    for slug in (item["key"], item.get("slug"), *item.get("alternates", ()))
    if slug
}
BY_NAME = {
    name.casefold(): item
    for item in COLLECTION
    for name in (item["ru"], item["en"], *item["aliases"])
}


def collection_name(language, slug, default, catalog=False):
    item = BY_SLUG.get(slug) if slug else BY_NAME.get(default.casefold())
    if item is None:
        return default
    title = item["ru" if language == "ru" else "en"]
    return (
        f"{title} · {default}"
        if catalog and slug in item.get("alternates", ())
        else title
    )


def collection_terms(slug):
    item = BY_SLUG.get(slug)
    return " ".join((item["ru"], item["en"], *item["aliases"])) if item else ""


def install_collection(repository, items, report):
    entries = {}
    if any(item.get("slug") for item in items):
        try:
            entries, _ = repository.entries()
        except (OSError, ValueError):
            pass
    successes, failures = [], []
    for index, item in enumerate(items, 1):
        if repository.cancelled.is_set():
            break
        try:
            if item.get("zip"):
                archive = repository.read(item["zip"], MAX_ZIP, host=ALTERNATE_HOST)
                with TemporaryDirectory(prefix="petiverse-starter-") as temporary:
                    path = Path(temporary) / "pet.zip"
                    path.write_bytes(archive)
                    package = repository.importer.read(path)
                if repository.cancelled.is_set():
                    break
                definition = repository.importer.install_package(package, item["key"])
            else:
                pet = entries.get(item.get("slug"))
                if pet is None:
                    raise ValueError("Starter entry unavailable")
                definition = repository.install(pet)
            successes.append(definition)
        except (OSError, ValueError):
            failures.append(item)
        report(index, len(items))
    return successes, failures


class CollectionSignals(QObject):
    progress = Signal(int, int)
    completed = Signal(list, list)


class CollectionJob(QRunnable):
    def __init__(self, repository, items):
        super().__init__()
        self.repository, self.items = repository, items
        self.signals = CollectionSignals()

    def run(self):
        self.signals.completed.emit(
            *install_collection(self.repository, self.items, self.signals.progress.emit)
        )
