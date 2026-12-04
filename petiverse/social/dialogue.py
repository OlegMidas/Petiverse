from random import Random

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

    def start(self, theme: str | None = None) -> tuple[str, ...]:
        exchanges = THEMES[theme or self.rng.choice(tuple(THEMES))]
        return tuple(emoji for exchange in exchanges for emoji in exchange)
