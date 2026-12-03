"""Window geometry and visible top-edge segments. No window contents are read."""

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

Bounds = tuple[int, int, int, int]
WindowId = tuple[int, int]


@dataclass(frozen=True)
class WindowBounds:
    identity: WindowId
    bounds: Bounds


@dataclass(frozen=True)
class MonitorMap:
    physical: Bounds
    work: Bounds
    qt_x: int
    qt_y: int
    scale_x: float
    scale_y: float

    def x(self, px: int) -> float:
        return self.qt_x + (px - self.physical[0]) / self.scale_x

    def y(self, px: int) -> float:
        return self.qt_y + (px - self.physical[1]) / self.scale_y


@dataclass(frozen=True)
class WindowSurface:
    identity: WindowId
    left: float
    right: float
    y: float
    window_left: float
    window_right: float

    def contains(self, center: float) -> bool:
        return self.left <= center < self.right


def visible_surfaces(
    windows: list[WindowBounds], monitors: list[MonitorMap]
) -> tuple[WindowSurface, ...]:
    result: list[WindowSurface] = []
    for index, window in enumerate(windows):
        left, top, right, _ = window.bounds
        for monitor in monitors:
            wx, wy, wr, wb = monitor.work
            first, last = max(left, wx), min(right, wr)
            if not (wy <= top < wb and first < last):
                continue
            segments = [(first, last)]
            for blocker in windows[:index]:
                x, y, r, b = blocker.bounds
                if not y <= top < b or r <= first or x >= last:
                    continue
                pieces = []
                for start, end in segments:
                    if r <= start or x >= end:
                        pieces.append((start, end))
                    else:
                        if start < x:
                            pieces.append((start, x))
                        if r < end:
                            pieces.append((r, end))
                segments = pieces
                if not segments:
                    break
            result.extend(
                WindowSurface(
                    window.identity,
                    monitor.x(start),
                    monitor.x(end),
                    monitor.y(top),
                    monitor.x(left),
                    monitor.x(right),
                )
                for start, end in segments
                if end - start >= monitor.scale_x * 3
            )
    return tuple(result)


class WindowManager:
    def __init__(self, read: Callable[[], tuple[WindowSurface, ...]], interval=0.05):
        self.read = read
        self.interval = interval
        self.surfaces: tuple[WindowSurface, ...] = ()
        self.updated = float("-inf")

    def snapshot(
        self, now: float | None = None, *, fresh: bool = False
    ) -> tuple[WindowSurface, ...]:
        timestamp = monotonic() if now is None else now
        if fresh or timestamp - self.updated >= self.interval:
            self.surfaces = self.read()
            self.updated = timestamp
        return self.surfaces

    def clear(self):
        self.surfaces = ()
        self.updated = float("-inf")
