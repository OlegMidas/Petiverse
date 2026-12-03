from collections import deque
from math import hypot

from PySide6.QtCore import QPointF

SAMPLE_WINDOW = 0.12
MIN_SPAN = 0.012
MAX_RELEASE_SPEED = 900.0


class ThrowSampler:
    """Estimate mouse velocity from recent global, logical-pixel positions."""

    def __init__(self):
        self.samples: deque[tuple[float, float, float]] = deque(maxlen=24)

    def record(self, position: QPointF, now: float, *, start: bool = False):
        if start:
            self.samples.clear()
        if not self.samples or position != QPointF(*self.samples[-1][1:]):
            self.samples.append((now, position.x(), position.y()))

    def velocity(self, now: float) -> tuple[float, float]:
        if not self.samples:
            return 0, 0
        newest = self.samples[-1]
        age = now - newest[0]
        if age >= SAMPLE_WINDOW:
            return 0, 0
        recent = [
            sample for sample in self.samples if newest[0] - sample[0] <= SAMPLE_WINDOW
        ]
        if len(recent) < 2 or newest[0] - recent[0][0] < MIN_SPAN:
            return 0, 0

        mean_time = sum(point[0] - newest[0] for point in recent) / len(recent)
        centered_time = [point[0] - newest[0] - mean_time for point in recent]
        denominator = sum(moment * moment for moment in centered_time)
        x = (
            sum(
                moment * (point[1] - newest[1])
                for moment, point in zip(centered_time, recent)
            )
            / denominator
        )
        y = (
            sum(
                moment * (point[2] - newest[2])
                for moment, point in zip(centered_time, recent)
            )
            / denominator
        )
        magnitude = hypot(x, y)
        if magnitude < 45:
            return 0, 0
        weight = min(1.0, MAX_RELEASE_SPEED / magnitude) * min(
            1, (SAMPLE_WINDOW - age) / 0.07
        )
        return x * weight, y * weight
