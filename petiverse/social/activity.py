from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Activity:
    duration: float
    pose: str
    prop: str | None
    reaction: tuple[str, str]
    minimum_gap: float = 0


ACTIVITIES = {
    "tea": Activity(7, "sitting", "tea", ("🍵", "❤️"), 25),
    "cards": Activity(7.8, "sitting", "cards", ("😆", "❓"), 25),
    "rest": Activity(6.5, "sitting", None, ("💤", "😊")),
}


class ActivityManager:
    def __init__(self, rng: Random):
        self.rng = rng
        self.enabled = True

    def choose(self, gap: float, weights: dict[str, float] | None = None) -> str | None:
        if not self.enabled or self.rng.random() >= 0.42:
            return None
        choices = [
            key for key, activity in ACTIVITIES.items() if gap >= activity.minimum_gap
        ]
        return self.rng.choices(
            choices,
            weights=[weights.get(key, 1) for key in choices] if weights else None,
        )[0]
