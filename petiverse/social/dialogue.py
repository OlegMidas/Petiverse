from random import Random

from .personality import PersonalityProfile

THEMES = {
    "friendly": (("😊", "❤️"), ("❤️", "🤝")),
    "play": (("🎮", "😊"), ("⚡", "👍"), ("😆", "🎮")),
    "sleepy": (("😴", "💤"), ("💤", "🙂")),
    "food": (("🍎", "😊"), ("🍰", "😍"), ("👍", "❤️")),
    "surprise": (("❓", "👀"), ("🤔", "😆")),
    "invite": (("🎴", "👍"), ("🤝", "😊")),
    "calm": (("🍵", "❤️"), ("🙂", "🍵")),
    "funny": (("👀", "❓"), ("😆", "😆"), ("😊", "👍"), ("❤️", "🙂")),
}


class DialogueEngine:
    turn_seconds = 0.95

    def __init__(self, rng: Random):
        self.rng = rng

    def start(
        self,
        first: PersonalityProfile,
        second: PersonalityProfile,
        poses: tuple[str, str],
    ) -> tuple[str, ...]:
        weights = {
            "friendly": 0.5 + (first.friendliness + second.friendliness) * 0.8,
            "play": 0.3 + (first.playfulness + second.playfulness),
            "sleepy": 0.2 + max(0, first.sleepiness + second.sleepiness - 1.4),
            "food": 1.0,
            "surprise": 0.5 + (first.curiosity + second.curiosity) * 0.6,
            "invite": 0.55 + (first.sociability + second.sociability) * 0.45,
            "calm": 0.35 + (first.calmness + second.calmness),
            "funny": 0.6 + (first.playfulness + second.playfulness) * 0.45,
        }
        for theme, exchanges in THEMES.items():
            palette = {emoji for pair in exchanges for emoji in pair}
            weights[theme] += 0.28 * len(
                palette.intersection(first.emojis + second.emojis)
            )
        if "sleeping" in poses:
            weights["sleepy"] *= 2
        if any(pose in {"running", "playing"} for pose in poses):
            weights["play"] *= 1.4
        theme = self.rng.choices(tuple(weights), weights=tuple(weights.values()))[0]
        return tuple(emoji for exchange in THEMES[theme] for emoji in exchange)
