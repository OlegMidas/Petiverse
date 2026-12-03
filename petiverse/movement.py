import json
from dataclasses import dataclass
from math import ceil, exp, sqrt
from pathlib import Path

from PySide6.QtCore import QPoint, QRect

from .window_manager import WindowId, WindowSurface


@dataclass(frozen=True)
class FallPreset:
    gravity: float
    terminal: float
    braking: float
    landing: float


PRESETS = {
    name: FallPreset(**values)
    for name, values in json.loads(
        (Path(__file__).parent / "assets" / "physics.json").read_text(encoding="utf-8")
    ).items()
}


@dataclass(frozen=True)
class SittingOnWindow:
    surface: WindowSurface
    offset_x: float

    @property
    def hwnd(self) -> int:
        return self.surface.identity[0]


@dataclass
class MovementEngine:
    x: float
    y: float
    size: int
    facing: int = 1
    velocity_x: float = 0
    velocity_y: float = 0
    falling: bool = False
    landing: float = 0
    preset: FallPreset = PRESETS["slow"]
    elasticity: float = 0.16
    sitting: SittingOnWindow | None = None
    ignored_window: WindowId | None = None

    @property
    def platform(self) -> WindowSurface | None:
        return self.sitting.surface if self.sitting is not None else None

    def screen_for(self, screens: list[QRect], point: QPoint | None = None) -> QRect:
        center = (
            point
            if point is not None
            else QPoint(
                round(self.x + self.size / 2),
                round(self.y + self.size / 2),
            )
        )

        def distance(screen: QRect):
            x = max(screen.left() - center.x(), center.x() - screen.right(), 0)
            y = max(screen.top() - center.y(), center.y() - screen.bottom(), 0)
            return x * x + y * y

        return min(screens, key=distance)

    def bounds(self, screen: QRect) -> tuple[int, int]:
        return (
            max(screen.left(), screen.right() + 1 - self.size),
            max(screen.top(), screen.bottom() + 1 - self.size),
        )

    def horizontal_bounds(self, screen: QRect, screens: list[QRect]) -> tuple[int, int]:
        left, end = screen.left(), screen.right() + 1
        matching = [
            (other.left(), other.right() + 1)
            for other in screens
            if other.top() == screen.top() and other.bottom() == screen.bottom()
        ]
        for start, stop in sorted(matching, reverse=True):
            if start <= left <= stop:
                left = start
        for start, stop in sorted(matching):
            if start <= end <= stop:
                end = stop
        return left, max(left, end - self.size)

    def constrain(
        self,
        screens: list[QRect],
        point: QPoint | None = None,
        *,
        crossing: bool = False,
    ) -> QRect:
        screen = self.screen_for(screens, point)
        right, floor = self.bounds(screen)
        left = screen.left()
        if crossing:
            left, right = self.horizontal_bounds(screen, screens)
        self.x = min(max(self.x, left), right)
        self.y = min(max(self.y, screen.top()), floor)
        return screen

    def release(
        self,
        screens: list[QRect],
        point: QPoint | None = None,
        velocity: tuple[float, float] = (0, 0),
        surfaces: tuple[WindowSurface, ...] = (),
    ):
        screen = self.constrain(screens, point)
        self.sitting = None
        self.ignored_window = None
        vx, vy = velocity
        if self.y >= self.bounds(screen)[1] and vy >= 0 and abs(vx) >= 85:
            vy = -min(135.0, abs(vx) * 0.2)
        self.velocity_x = min(850, max(-850, vx))
        self.velocity_y = min(self.preset.terminal, max(-550, vy))
        self.falling = self.y < self.bounds(screen)[1] or self.velocity_y < 0
        if not self.falling:
            self.velocity_x = self.velocity_y = 0
        if self.velocity_x:
            self.facing = 1 if self.velocity_x > 0 else -1
        self.landing = 0
        if abs(vx) < 35 and abs(vy) < 35:
            candidates = [
                surface
                for surface in surfaces
                if screen.top() + self.size
                <= surface.y
                <= self.bounds(screen)[1] + self.size
                and -0.5 <= surface.y - self.y - self.size <= 12
                and surface.contains(self.x + self.size / 2)
            ]
            if candidates:
                self.land_on(
                    min(
                        candidates,
                        key=lambda surface: abs(surface.y - self.y - self.size),
                    )
                )

    def advance(
        self,
        seconds: float,
        speed: float,
        screens: list[QRect],
        surfaces: tuple[WindowSurface, ...] = (),
        *,
        roam_windows: bool = True,
    ):
        self.follow_platform(screens, surfaces)
        screen = self.constrain(screens, crossing=self.falling)
        if self.platform is not None and not roam_windows:
            self.velocity_x = 0
            speed = 0
        right, floor = self.bounds(screen)
        if self.falling:
            left, right = self.horizontal_bounds(screen, screens)
            steps = max(1, ceil(seconds * 120))
            step = seconds / steps
            for _ in range(steps):
                start_x, start_y = self.x, self.y
                self.air_step_x(step, left, right)
                floor_hit = self.fall_step(step, floor, screen.top())
                if surfaces and self.sweep_platforms(
                    start_x, start_y, screen, surfaces
                ):
                    break
                if floor_hit:
                    self.ignored_window = None
                    break
            return
        if self.landing > 0:
            self.landing = max(0, self.landing - seconds)
            return

        target = speed * self.facing
        start_speed = self.velocity_x
        ramp = min(seconds, abs(target - start_speed) / 240)
        change = 240 * ramp
        self.velocity_x += change if target >= start_speed else -change
        travel = (start_speed + self.velocity_x) * ramp / 2
        travel += self.velocity_x * (seconds - ramp)
        attempted = self.x + travel
        self.x = min(max(attempted, screen.left()), right)
        if self.sitting is not None:
            if not self.sitting.surface.contains(self.x + self.size / 2):
                self.leave_platform()
            else:
                if travel:
                    self.sitting = SittingOnWindow(
                        self.sitting.surface,
                        self.x + self.size / 2 - self.sitting.surface.window_left,
                    )
                if attempted != self.x and speed:
                    self.facing = -self.facing
                    self.velocity_x = 0
            return
        if attempted == self.x:
            return
        if speed:
            self.facing = -self.facing
        self.velocity_x = 0

    def follow_platform(
        self, screens: list[QRect], surfaces: tuple[WindowSurface, ...]
    ):
        seat = self.sitting
        if seat is None:
            return
        options = []
        for surface in surfaces:
            if surface.identity != seat.surface.identity:
                continue
            target = surface.window_left + seat.offset_x
            center = min(max(target, surface.window_left + 1), surface.window_right - 1)
            # Find the screen carrying this visible segment before clamping the seat.
            # A seat outside that screen must not be projected into a different segment
            # if it is merely covered by a foreground window.
            edge_center = (surface.left + surface.right) / 2
            reference = QPoint(round(edge_center), round(surface.y - self.size / 2))
            screen = self.screen_for(screens, reference)
            right, floor = self.bounds(screen)
            x = min(max(center - self.size / 2, screen.left()), right)
            if screen.top() <= surface.y - self.size <= floor and surface.contains(
                x + self.size / 2
            ):
                options.append(
                    (abs(x + self.size / 2 - target), abs(x - self.x), x, surface)
                )
        if not options:
            self.leave_platform()
            return
        _, _, self.x, surface = min(options, key=lambda item: item[:2])
        self.sitting = SittingOnWindow(surface, seat.offset_x)
        self.y = surface.y - self.size

    def leave_platform(self, *, jump: bool = False):
        if self.platform is None:
            return
        self.ignored_window = self.platform.identity
        self.sitting = None
        self.landing = 0
        self.falling = True
        self.velocity_y = -85 if jump else 0
        if jump:
            self.velocity_x = self.facing * 115

    def land_on(self, surface: WindowSurface):
        self.y = surface.y - self.size
        self.sitting = SittingOnWindow(
            surface, self.x + self.size / 2 - surface.window_left
        )
        self.ignored_window = None
        self.falling = False
        self.velocity_x = self.velocity_y = 0
        self.landing = self.preset.landing

    def sweep_platforms(
        self, x: float, y: float, screen: QRect, surfaces: tuple[WindowSurface, ...]
    ) -> bool:
        depth = self.y - y
        if depth <= 0:
            return False
        earliest = float("inf")
        candidate = None
        for surface in surfaces:
            if (
                surface.identity == self.ignored_window
                or surface.y - self.size < screen.top()
            ):
                continue
            time = (surface.y - self.size - y) / depth
            if not 0 <= time <= 1 or time >= earliest:
                continue
            center = x + (self.x - x) * time + self.size / 2
            if surface.contains(center):
                earliest, candidate = time, surface
        if candidate is None:
            return False
        self.x = x + (self.x - x) * earliest
        self.land_on(candidate)
        return True

    def air_step_x(self, step: float, left: int, right: int):
        decay = exp(-1.65 * step)
        attempted = self.x + self.velocity_x * (1 - decay) / 1.65
        self.velocity_x *= decay
        self.x = min(max(attempted, left), right)
        if attempted != self.x:
            self.velocity_x = -self.velocity_x * self.elasticity
        if abs(self.velocity_x) < 4:
            self.velocity_x = 0
        elif abs(self.velocity_x) > 18:
            self.facing = 1 if self.velocity_x > 0 else -1

    def fall_step(self, step: float, floor: int, ceiling: int) -> bool:
        if self.velocity_y < 0:
            boost = self.preset.gravity - self.velocity_y * 0.45
            next_speed = min(0, self.velocity_y + boost * step)
            attempted = self.y + (self.velocity_y + next_speed) * step / 2
            self.y = max(ceiling, attempted)
            self.velocity_y = (
                -next_speed * self.elasticity if attempted < ceiling else next_speed
            )
            return False
        distance = floor - self.y
        target = min(self.preset.terminal, sqrt(2 * self.preset.braking * distance))
        rate = self.preset.gravity if target >= self.velocity_y else self.preset.braking
        change = min(rate * step, abs(target - self.velocity_y))
        next_speed = self.velocity_y + (
            change if target >= self.velocity_y else -change
        )
        travel = (self.velocity_y + next_speed) * step / 2
        if distance <= max(0.35, travel):
            self.y = floor
            self.velocity_x = self.velocity_y = 0
            self.falling = False
            self.landing = self.preset.landing
            return True
        self.y += travel
        self.velocity_y = next_speed
        return False
