from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Personality:
    activity: float = 1.0
    sociability: float = 0.5
    curiosity: float = 0.5
    sleepiness: float = 1.0
    friendliness: float = 0.5
    playfulness: float = 0.5


class BehaviorEngine:
    speeds = {"walking": 42, "running": 82}

    def __init__(self, rng: Random, personality: Personality):
        self.rng = rng
        self.personality = personality
        self.pace = rng.uniform(0.8, 1.2)
        self.state = "idle"
        self.remaining = rng.uniform(2, 5)
        self.since_interaction = 0.0

    @property
    def speed(self):
        return self.speeds.get(self.state, 0) * self.pace

    def react(self):
        self.since_interaction = 0
        self.state = self.rng.choices(["happy", "confused"], weights=[4, 1])[0]
        self.remaining = 1.4

    def advance(self, seconds: float, frequency: float):
        self.since_interaction += seconds
        if self.state in {"happy", "confused", "sleeping"}:
            self.remaining -= seconds
        else:
            if frequency <= 0:
                self.state = "idle"
                return
            self.remaining -= seconds * frequency * self.personality.activity

        if self.remaining > 0:
            return
        if frequency <= 0:
            self.state = "idle"
        elif self.state == "sleeping":
            self.since_interaction = 0
            self.state = "idle"
        elif self.since_interaction * self.personality.sleepiness >= 85:
            self.state = "sleeping"
        elif self.state in self.speeds:
            self.state = self.rng.choice(["idle", "sitting"])
        else:
            self.state = self.rng.choices(
                ["idle", "walking", "running", "sitting", "playing"],
                [2, 6, 1, 2, 0.5 + self.personality.playfulness],
            )[0]
        ranges = {"walking": (2, 6), "running": (1, 2), "sleeping": (12, 24)}
        self.remaining = self.rng.uniform(*ranges.get(self.state, (2, 5)))
