import json
from dataclasses import dataclass
from math import ceil, exp, sqrt
from pathlib import Path

from PySide6.QtCore import QPoint, QRect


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

    def constrain(self, screens: list[QRect], point: QPoint | None = None) -> QRect:
        screen = self.screen_for(screens, point)
        right, floor = self.bounds(screen)
        self.x = min(max(self.x, screen.left()), right)
        self.y = min(max(self.y, screen.top()), floor)
        return screen

    def release(
        self,
        screens: list[QRect],
        point: QPoint | None = None,
        velocity: tuple[float, float] = (0, 0),
    ):
        screen = self.constrain(screens, point)
        vx, vy = velocity
        self.velocity_x = min(850, max(-850, vx))
        self.velocity_y = min(self.preset.terminal, max(-550, vy))
        self.falling = self.y < self.bounds(screen)[1] or self.velocity_y < 0
        if not self.falling:
            self.velocity_x = self.velocity_y = 0
        if self.velocity_x:
            self.facing = 1 if self.velocity_x > 0 else -1
        self.landing = 0

    def advance(self, seconds: float, speed: float, screens: list[QRect]):
        screen = self.constrain(screens)
        right, floor = self.bounds(screen)
        if self.falling:
            steps = max(1, ceil(seconds * 120))
            step = seconds / steps
            for _ in range(steps):
                self.air_step_x(step, screen.left(), right)
                if self.fall_step(step, floor, screen.top()):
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
        if attempted == self.x:
            return
        if speed:
            self.facing = -self.facing
        self.velocity_x = 0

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
