"""Measure desktop pet workload without reading or modifying a user profile."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, process_time

import psutil
from PIL import Image, ImageDraw
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from petiverse.importer import ImportManager
from petiverse.pets import BUILTIN, PetManager

MIB = 1024 * 1024


def wait(milliseconds):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def atlas_variants(root, count):
    if count == 1:
        return [BUILTIN]
    importer = ImportManager(root / "pets")
    variants = []
    for variant in range(count):
        source = root / f"sample-{variant}"
        source.mkdir()
        sheet = Image.new("RGBA", (1536, 1872))
        draw = ImageDraw.Draw(sheet)
        color = (80 + variant * 21, 190 - variant * 15, 150, 255)
        for row in range(9):
            for frame in range(8):
                x, y = frame * 192, row * 208
                draw.ellipse((x + 30 + frame * 2, y + 55, x + 110, y + 175), fill=color)
        sheet.save(source / "spritesheet.png")
        (source / "pet.json").write_text(
            json.dumps({"displayName": f"Sample {variant}"}), encoding="utf-8"
        )
        variants.append(importer.install(source))
    return variants


def populate(manager, count, definitions):
    for index in range(count):
        manager.add(definitions[index % len(definitions)])


def remove_all(manager):
    windows = [pet.overlay for pet in manager.instances.values()]
    destroyed = []
    for window in windows:
        window.destroyed.connect(lambda: destroyed.append(True))
    for key in list(manager.instances):
        manager.remove(key)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    if manager.instances or manager.timer.isActive() or len(destroyed) != len(windows):
        raise RuntimeError("Removing pets left active windows or timers")


def sample(manager, process, duration, label):
    pets = list(manager.instances.values())
    keys = [pet.overlay.frame.cacheKey() for pet in pets]
    changes = [0] * len(keys)
    rss = [process.memory_info().rss]
    ticks = 0

    def tick():
        nonlocal ticks
        ticks += 1
        for index, pet in enumerate(pets):
            key = pet.overlay.frame.cacheKey()
            if key != keys[index]:
                keys[index] = key
                changes[index] += 1

    sampler = QTimer(interval=200)
    sampler.timeout.connect(lambda: rss.append(process.memory_info().rss))
    manager.timer.timeout.connect(tick)
    start, cpu = monotonic(), process_time()
    sampler.start()
    wait(round(duration * 1000))
    wall = monotonic() - start
    sampler.stop()
    manager.timer.timeout.disconnect(tick)
    print(
        json.dumps(
            {
                "case": label,
                "pets": len(keys),
                "seconds": round(wall, 2),
                "cpu_percent_one_core": round(100 * (process_time() - cpu) / wall, 2),
                "rss_start_mib": round(rss[0] / MIB, 2),
                "rss_peak_mib": round(max(rss) / MIB, 2),
                "rss_end_mib": round(process.memory_info().rss / MIB, 2),
                "ticks_per_second": round(ticks / wall, 2),
                "frame_changes_min": min(changes),
                "frame_changes_max": max(changes),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    if not all(changes):
        raise RuntimeError("An animation produced no frame changes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=6)
    parser.add_argument("--sustain", type=float, default=120)
    parser.add_argument("--cycles", type=int, default=12)
    parser.add_argument("--sheets", type=int, choices=range(1, 7), default=6)
    parser.add_argument("--include-engine-50", action="store_true")
    options = parser.parse_args()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    process = psutil.Process()
    with TemporaryDirectory(prefix="petiverse-stress-") as directory:
        definitions = atlas_variants(Path(directory), options.sheets)
        manager = PetManager(app)
        manager.frequency = 2
        print(
            json.dumps(
                {
                    "platform": app.platformName(),
                    "distinct_sheets": len(definitions),
                    "baseline_mib": round(process.memory_info().rss / MIB, 2),
                }
            ),
            flush=True,
        )
        counts = [1, 5, 10, 20]
        if options.include_engine_50:
            counts.append(50)
        for count in counts:
            populate(manager, count, definitions)
            sample(manager, process, options.seconds, "scale")
            remove_all(manager)
        if options.sustain:
            populate(manager, 20, definitions)
            sample(manager, process, options.sustain, "sustained")
            remove_all(manager)
        post_removal = []
        for _ in range(options.cycles):
            populate(manager, 20, definitions)
            wait(400)
            remove_all(manager)
            wait(100)
            post_removal.append(round(process.memory_info().rss / MIB, 2))
        print(
            json.dumps(
                {
                    "case": "churn",
                    "cycles": options.cycles,
                    "post_removal_mib": post_removal,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
