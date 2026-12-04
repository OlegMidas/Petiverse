from dataclasses import dataclass
from itertools import combinations
from random import Random

from .dialogue import DialogueEngine


@dataclass(frozen=True)
class Participant:
    key: str
    x: float
    feet: float
    size: int
    support: tuple
    pose: str = "idle"


@dataclass
class Scene:
    pair: tuple[str, str]
    support: tuple
    turns: tuple[str, ...]
    elapsed: float = 0
    activity: str | None = None

    @property
    def duration(self) -> float:
        return len(self.turns) * DialogueEngine.turn_seconds + 0.55

    def bubble(self) -> tuple[str, str, float] | None:
        index, offset = divmod(self.elapsed - 0.35, DialogueEngine.turn_seconds)
        if not 0 <= index < len(self.turns) or offset >= 0.83:
            return None
        opacity = min(1.0, offset / 0.14, (0.83 - offset) / 0.19)
        turn = int(index)
        return self.pair[turn % 2], self.turns[turn], opacity


class SocialInteractionEngine:
    def __init__(self, rng: Random | None = None):
        self.rng = rng if rng is not None else Random()
        self.dialogue = DialogueEngine(self.rng)
        self.scenes: list[Scene] = []
        self.cooldown: dict[str, float] = {}
        self.clock = 0.0
        self.next_scan = 6.0
        self.next_scene = 6.0
        self.frequency = 1.0
        self.limit = 1

    @staticmethod
    def near(left: Participant, right: Participant) -> bool:
        distance = abs(left.x - right.x)
        average_size = (left.size + right.size) / 2
        return (
            left.support == right.support
            and abs(left.feet - right.feet) <= 3
            and 0.42 * average_size <= distance <= min(280, 1.75 * average_size + 24)
        )

    def cancel(self, key: str | None = None):
        for scene in self.scenes[:]:
            if key is None or key in scene.pair:
                self.finish(scene)

    def finish(self, scene: Scene):
        self.scenes.remove(scene)
        self.cooldown.update(dict.fromkeys(scene.pair, self.clock + 38))
        self.next_scene = max(self.next_scene, self.clock + 8)

    def update(self, seconds: float, pets: dict[str, Participant]):
        self.clock += seconds
        for scene in self.scenes[:]:
            left, right = (pets.get(key) for key in scene.pair)
            if (
                left is None
                or right is None
                or not self.near(left, right)
                or left.support != scene.support
            ):
                self.finish(scene)
                continue
            scene.elapsed += seconds
            if scene.elapsed >= scene.duration:
                self.finish(scene)
        if self.clock < self.next_scan:
            return
        self.next_scan = self.clock + 1.25
        self.cooldown = {
            key: until for key, until in self.cooldown.items() if until > self.clock
        }
        if self.clock < self.next_scene or len(self.scenes) >= self.limit:
            return
        occupied = {key for scene in self.scenes for key in scene.pair}
        ready = [
            pet
            for key, pet in pets.items()
            if key not in occupied and key not in self.cooldown
        ]
        candidates = [pair for pair in combinations(ready, 2) if self.near(*pair)]
        if candidates and self.rng.random() < 0.19 * self.frequency:
            left, right = self.rng.choice(candidates)
            self.scenes.append(
                Scene((left.key, right.key), left.support, self.dialogue.start())
            )
            self.next_scene = self.clock + 5
