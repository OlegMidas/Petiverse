from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QPixmap, QRegion

ASSETS = Path(__file__).parent / "assets"


@dataclass(frozen=True)
class Clip:
    row: int
    durations: tuple[int, ...]
    mirror: bool = False


@dataclass(frozen=True)
class Sprite:
    path: Path
    width: int
    height: int
    clips: dict[str, Clip]


EMBER = Sprite(
    ASSETS / "ember.png",
    96,
    96,
    {
        "idle": Clip(0, (240, 240, 180, 280, 250, 180)),
        "walking": Clip(1, (115,) * 6),
        "running": Clip(1, (75,) * 6),
        "sleeping": Clip(2, (330,) * 6),
        "sitting": Clip(2, (210,) * 6),
        "playing": Clip(3, (120,) * 6),
        "dragging": Clip(4, (160,) * 6),
        "falling": Clip(4, (110,) * 6),
        "happy": Clip(3, (140,) * 6),
        "confused": Clip(4, (230,) * 6),
    },
)


class SpriteLoader:
    def __init__(self):
        self.sheets: OrderedDict[Path, QPixmap] = OrderedDict()
        self.frames: OrderedDict[tuple, QPixmap] = OrderedDict()
        self.feet: OrderedDict[int, float] = OrderedDict()

    def frame(self, sprite: Sprite, row: int, column: int) -> QPixmap:
        key = (sprite.path, sprite.width, sprite.height, row, column)
        if key not in self.frames:
            if sprite.path not in self.sheets:
                sheet = QPixmap(str(sprite.path))
                if sheet.isNull():
                    raise ValueError("Could not decode spritesheet")
                self.sheets[sprite.path] = sheet
                if len(self.sheets) > 3:
                    self.sheets.popitem(last=False)
            self.sheets.move_to_end(sprite.path)
            self.frames[key] = self.sheets[sprite.path].copy(
                QRect(
                    column * sprite.width,
                    row * sprite.height,
                    sprite.width,
                    sprite.height,
                )
            )
            if len(self.frames) > 320:
                self.frames.popitem(last=False)
        self.frames.move_to_end(key)
        return self.frames[key]

    def foot_ratio(self, frame: QPixmap) -> float:
        key = frame.cacheKey()
        if key not in self.feet:
            mask = frame.mask()
            bottom = (
                QRegion(mask).boundingRect().bottom() + 1
                if not mask.isNull()
                else frame.height()
            )
            self.feet[key] = bottom / frame.height() if bottom > 0 else 1.0
            if len(self.feet) > 320:
                self.feet.popitem(last=False)
        self.feet.move_to_end(key)
        return self.feet[key]

    def discard(self, path: Path):
        self.sheets.pop(path, None)
        self.frames = OrderedDict(
            (key, pixmap) for key, pixmap in self.frames.items() if key[0] != path
        )


class AnimationEngine:
    def __init__(self, sprite: Sprite, loader: SpriteLoader):
        self.sprite = sprite
        self.loader = loader
        self.state = ""
        self.elapsed = 0.0

    def frame(self, state: str, elapsed: float, facing: int) -> tuple[QPixmap, bool]:
        if state != self.state:
            self.state = state
            self.elapsed = 0
        else:
            self.elapsed += elapsed * 1000
        clip = self.sprite.clips.get(
            f"{state}_left" if facing < 0 else state,
        )
        if clip is None:
            clip = self.sprite.clips.get(state)
        if clip is None and state in {"landing", "sitting_on_window"}:
            clip = self.sprite.clips.get("sitting")
        if clip is None:
            clip = self.sprite.clips["idle"]
        explicit_left = facing < 0 and f"{state}_left" in self.sprite.clips
        timestamp = self.elapsed % sum(clip.durations)
        for column, duration in enumerate(clip.durations):
            if timestamp < duration:
                return (
                    self.loader.frame(self.sprite, clip.row, column),
                    clip.mirror ^ (facing < 0 and not explicit_left),
                )
            timestamp -= duration
        raise RuntimeError("Invalid animation timing")
