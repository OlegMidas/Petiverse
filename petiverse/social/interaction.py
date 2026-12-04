from dataclasses import dataclass
from itertools import combinations
from random import Random

from .activity import ACTIVITIES, ActivityManager
from .dialogue import DialogueEngine
from .personality import PersonalityProfile
from .relationships import RelationshipManager


@dataclass(frozen=True)
class Participant:
    key: str
    x: float
    feet: float
    size: int
    support: tuple
    pose: str = "idle"
    ledge: tuple[float, float] | None = None
    personality: PersonalityProfile = PersonalityProfile()


@dataclass
class Scene:
    pair: tuple[str, str]
    support: tuple
    turns: tuple[str, ...]
    elapsed: float = 0
    activity: str | None = None
    activity_emojis: bool = True

    def activity_gap(self, left: Participant, right: Participant) -> float:
        return abs(left.x - right.x) - (left.size + right.size) * 0.27

    @property
    def pose(self) -> str | None:
        return ACTIVITIES[self.activity].pose if self.activity else None

    @property
    def duration(self) -> float:
        if self.activity:
            return ACTIVITIES[self.activity].duration
        return len(self.turns) * DialogueEngine.turn_seconds + 0.55

    def bubble(self) -> tuple[str, str, float] | None:
        if self.activity:
            if not self.activity_emojis:
                return None
            activity = ACTIVITIES[self.activity]
            first_turn = activity.duration * (
                0.62 if self.activity == "cards" else 0.39
            )
            index, offset = divmod(
                self.elapsed - first_turn, DialogueEngine.turn_seconds
            )
            if not 0 <= index < 2 or offset >= 0.83:
                return None
            turn = int(index)
            return (
                self.pair[turn],
                activity.reaction[turn],
                min(1.0, offset / 0.14, (0.83 - offset) / 0.19),
            )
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
        self.activities = ActivityManager(self.rng)
        self.relationships = RelationshipManager()
        self.scenes: list[Scene] = []
        self.cooldown: dict[str, float] = {}
        self.clock = 0.0
        self.next_scan = 6.0
        self.last_scan = 0.0
        self.next_scene = 6.0
        self.frequency = 1.0
        self.limit = 1

    @staticmethod
    def near(left: Participant, right: Participant) -> bool:
        distance = abs(left.x - right.x)
        average_size = (left.size + right.size) / 2
        return (
            left.support == right.support
            and (left.ledge is None or left.ledge[0] <= right.x < left.ledge[1])
            and (right.ledge is None or right.ledge[0] <= left.x < right.ledge[1])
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
                self.relationships.add(*scene.pair, 0.15 if scene.activity else 0.08)
                activity = None
                if scene.activity is None:
                    a, b = left.personality, right.personality
                    activity = self.activities.choose(
                        scene.activity_gap(left, right),
                        {
                            "tea": 0.7 + (a.calmness + b.calmness) * 0.6,
                            "cards": 0.4 + a.playfulness + b.playfulness,
                            "rest": 0.4
                            + (a.calmness + b.calmness + a.sleepiness + b.sleepiness)
                            * 0.32,
                        },
                    )
                if activity is None:
                    self.finish(scene)
                else:
                    scene.activity = activity
                    scene.activity_emojis = (
                        activity == "rest" or self.rng.random() < 0.65
                    )
                    scene.elapsed = 0
        if self.clock < self.next_scan:
            return
        nearby = [pair for pair in combinations(pets.values(), 2) if self.near(*pair)]
        proximity = min(1.5, self.clock - self.last_scan) * 0.003
        self.last_scan = self.clock
        self.next_scan = self.clock + 1.25
        for left, right in nearby:
            self.relationships.add(left.key, right.key, proximity)
        self.cooldown = {
            key: until for key, until in self.cooldown.items() if until > self.clock
        }
        if self.clock < self.next_scene or len(self.scenes) >= self.limit:
            return
        occupied = {key for scene in self.scenes for key in scene.pair}
        unavailable = occupied | self.cooldown.keys()
        candidates = [
            (left, right)
            for left, right in nearby
            if left.key not in unavailable and right.key not in unavailable
        ]
        affinity = [
            self.relationships.weight(left.key, right.key) for left, right in candidates
        ]
        if candidates and self.rng.random() < 0.19 * self.frequency * max(affinity):
            left, right = self.rng.choices(
                candidates,
                weights=[
                    (a.personality.sociability + b.personality.sociability + 0.3)
                    * weight
                    for (a, b), weight in zip(candidates, affinity, strict=True)
                ],
            )[0]
            if self.rng.random() < (0.5 + right.personality.sociability) / (
                1 + left.personality.sociability + right.personality.sociability
            ):
                left, right = right, left
            self.scenes.append(
                Scene(
                    (left.key, right.key),
                    left.support,
                    self.dialogue.start(
                        left.personality, right.personality, (left.pose, right.pose)
                    ),
                )
            )
            self.next_scene = self.clock + 5
