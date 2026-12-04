import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .pets import PetState

MAX_ACTIVE_PETS = 20


def integer(value, default, low, high):
    return min(high, max(low, value)) if type(value) is int else default


def flag(value, default=False):
    return value if type(value) is bool else default


@dataclass
class Preferences:
    language: str = "en"
    autostart: bool = False
    theme: str = "system"
    volume: int = 30
    fall_speed: str = "slow"
    advanced_physics: bool = True
    throw_strength: int = 85
    collision_elasticity: int = 16
    window_platforms: bool = True
    window_roaming: bool = True
    social_enabled: bool = True
    social_frequency: int = 100
    social_bubbles: bool = True
    social_activities: bool = True
    social_limit: int = 1
    frequency: int = 100
    default_size: int = 128
    limit: int = 8
    on_top: bool = True
    click_through: bool = False
    power_saving: bool = False
    pause_fullscreen: bool = True
    hidden: bool = False
    animations_paused: bool = False
    tutorial_done: bool = False


@dataclass
class LibraryOptions:
    size: int
    activity: int = 100
    favorite: bool = False


@dataclass
class Profile:
    preferences: Preferences
    options: dict[str, LibraryOptions] = field(default_factory=dict)
    pets: list[PetState] = field(default_factory=list)
    first_run: bool = False


class SettingsManager:
    def __init__(self, root: Path, language="en"):
        self.root = root
        self.path = root / "settings.json"
        self.default_language = language
        self.warning = False
        self.write_blocked = False
        self.last_saved: str | None = None

    def load(self) -> Profile:
        defaults = Preferences(language=self.default_language)
        self.warning = self.write_blocked = False
        self.last_saved = None
        try:
            with self.path.open("rb") as reader:
                payload = reader.read(512 * 1024 + 1)
            if len(payload) > 512 * 1024:
                raise ValueError("Configuration too large")
            raw = json.loads(payload)
            if not isinstance(raw, dict) or raw.get("version") != 1:
                raise ValueError("Invalid configuration")
        except FileNotFoundError:
            return Profile(defaults, first_run=True)
        except OSError:
            self.warning = self.write_blocked = True
            return Profile(defaults)
        except (ValueError, RecursionError):
            self.warning = True
            try:
                self.path.rename(self.root / f"settings-recovery-{uuid4().hex}.json")
            except OSError:
                self.write_blocked = True
            return Profile(defaults)
        values = raw.get("preferences")
        if isinstance(values, dict):
            if values.get("theme") in ("system", "light", "dark"):
                defaults.theme = values["theme"]
            if values.get("fall_speed") in ("slow", "normal", "fast"):
                defaults.fall_speed = values["fall_speed"]
            if values.get("language") in ("en", "ru"):
                defaults.language = values["language"]
            for key in (
                "autostart",
                "advanced_physics",
                "window_platforms",
                "window_roaming",
                "social_enabled",
                "social_bubbles",
                "social_activities",
                "on_top",
                "click_through",
                "power_saving",
                "pause_fullscreen",
                "hidden",
                "animations_paused",
                "tutorial_done",
            ):
                setattr(defaults, key, flag(values.get(key), getattr(defaults, key)))
            for key, low, high in (
                ("volume", 0, 100),
                ("throw_strength", 0, 150),
                ("collision_elasticity", 0, 45),
                ("frequency", 0, 200),
                ("social_frequency", 25, 175),
                ("social_limit", 1, 2),
                ("default_size", 48, 384),
                ("limit", 1, MAX_ACTIVE_PETS),
            ):
                setattr(
                    defaults,
                    key,
                    integer(values.get(key), getattr(defaults, key), low, high),
                )

        options = {}
        saved_options = raw.get("library")
        if isinstance(saved_options, dict):
            for pet_id, values in saved_options.items():
                if isinstance(values, dict):
                    options[pet_id] = LibraryOptions(
                        integer(values.get("size"), defaults.default_size, 48, 384),
                        integer(values.get("activity"), 100, 0, 200),
                        flag(values.get("favorite")),
                    )
        pets: list[PetState] = []
        seen: set[str] = set()
        saved_pets = raw.get("pets")
        if isinstance(saved_pets, list):
            for item in saved_pets:
                if not isinstance(item, dict) or not isinstance(
                    item.get("pet_id"), str
                ):
                    continue
                pet_id = item.get("id")
                if (
                    not isinstance(pet_id, str)
                    or not re.fullmatch(r"[0-9a-f]{32}", pet_id)
                    or pet_id in seen
                ):
                    pet_id = uuid4().hex
                seen.add(pet_id)
                pets.append(
                    PetState(
                        item["pet_id"],
                        integer(item.get("x"), 0, -100_000, 100_000),
                        integer(item.get("y"), 0, -100_000, 100_000),
                        integer(item.get("size"), defaults.default_size, 48, 384),
                        integer(item.get("activity"), 100, 0, 200),
                        flag(item.get("hidden")),
                        pet_id,
                        flag(item.get("pinned")),
                        flag(item.get("paused")),
                        flag(item.get("mouse_ignored")),
                        flag(item.get("window_rest")),
                    )
                )
        return Profile(defaults, options, pets)

    def save(self, profile: Profile):
        if self.write_blocked:
            raise OSError("Cannot replace unreadable settings")
        payload = json.dumps(
            {
                "version": 1,
                "preferences": asdict(profile.preferences),
                "library": {
                    key: asdict(value) for key, value in profile.options.items()
                },
                "pets": [asdict(pet) for pet in profile.pets],
            },
            ensure_ascii=False,
            indent=2,
        )
        if payload == self.last_saved:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        filename: Path | None = None
        try:
            with NamedTemporaryFile(
                dir=self.root, prefix=".settings-", delete=False
            ) as writer:
                filename = Path(writer.name)
                writer.write(payload.encode())
                writer.flush()
                os.fsync(writer.fileno())
            filename.replace(self.path)
        finally:
            if filename is not None:
                filename.unlink(missing_ok=True)
        self.last_saved = payload
