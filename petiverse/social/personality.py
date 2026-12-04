from dataclasses import dataclass


@dataclass(frozen=True)
class PersonalityProfile:
    activity: float = 1.0
    sociability: float = 0.5
    curiosity: float = 0.5
    sleepiness: float = 1.0
    friendliness: float = 0.5
    playfulness: float = 0.5
    calmness: float = 0.5
    emojis: tuple[str, ...] = ()


CHARACTERS = {
    "ryuk": PersonalityProfile(
        curiosity=0.94, friendliness=0.35, emojis=("🍎", "😆", "👀")
    ),
    "l": PersonalityProfile(
        activity=0.83, sociability=0.38, calmness=0.88, emojis=("🍰", "🤔", "😊")
    ),
    "killua": PersonalityProfile(
        activity=1.16, playfulness=0.94, sleepiness=0.82, emojis=("⚡", "🎮", "😆")
    ),
    "gon": PersonalityProfile(
        sociability=0.96,
        friendliness=0.91,
        playfulness=0.79,
        emojis=("😊", "❤️", "🎮", "👍"),
    ),
    "kurapika": PersonalityProfile(
        calmness=0.9, playfulness=0.28, emojis=("🙂", "🍵", "👍")
    ),
    "pochita": PersonalityProfile(
        activity=1.14, sociability=0.88, friendliness=0.99, emojis=("❤️", "😊", "😍")
    ),
    "aki": PersonalityProfile(
        sociability=0.42, calmness=0.91, playfulness=0.24, emojis=("🍵", "🙂", "👍")
    ),
    "angel devil": PersonalityProfile(
        activity=0.72, calmness=0.83, sleepiness=1.42, emojis=("😴", "💤", "🙂")
    ),
}

ALIASES = {
    "ryuk": ("ryuk", "рюк", "рюук"),
    "l": ("l", "lawliet", "l lawliet", "ryuzaki", "л", "эл", "эль", "эл лоулайт"),
    "killua": ("killua", "killua zoldyck", "киллуа", "киллуа золдик"),
    "gon": ("gon", "gon freecss", "гон", "гон фрикс"),
    "kurapika": ("kurapika", "курапика"),
    "pochita": ("pochita", "pochita mini", "почита", "почита chainsaw man"),
    "aki": ("aki", "aki hayakawa", "аки", "аки хаякава"),
    "angel devil": ("angel devil", "angel", "ангел", "ангел дьявол"),
}

BY_NAME = {
    alias: CHARACTERS[key] for key, aliases in ALIASES.items() for alias in aliases
}


def profile_for(name: str, slug: str | None = None) -> PersonalityProfile:
    if slug:
        base = slug.casefold().replace("-", " ").rsplit(maxsplit=1)
        normalized = " ".join(base[:-1] if base and base[-1].isdigit() else base)
        if normalized in BY_NAME:
            return BY_NAME[normalized]
    return BY_NAME.get(" ".join(name.casefold().split()), PersonalityProfile())
