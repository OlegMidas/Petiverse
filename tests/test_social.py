from random import Random

from petiverse.social.dialogue import THEMES
from petiverse.social.interaction import Participant, SocialInteractionEngine


def test_dialogue_alternates_and_releases_pair_with_cooldown():
    engine = SocialInteractionEngine(Random(1))
    engine.activities.enabled = False
    pets = {
        pet.key: pet
        for pet in (
            Participant("a", 100, 320, 96, ("floor",)),
            Participant("b", 200, 320, 96, ("floor",)),
        )
    }
    engine.update(6, pets)
    scene = engine.scenes[0]
    assert scene.turns in [
        tuple(emoji for exchange in theme for emoji in exchange)
        for theme in THEMES.values()
    ]
    for index in range(len(scene.turns)):
        scene.elapsed = (index * 0.95) + 0.55
        assert scene.bubble()[:2] == (scene.pair[index % 2], scene.turns[index])
    scene.elapsed = 0.35
    assert scene.bubble()[2] == 0
    engine.update(scene.duration, pets)
    assert not engine.scenes and set(engine.cooldown) == {"a", "b"}
    engine.update(30, pets)
    assert not engine.scenes


def test_window_scene_requires_shared_visible_segment():
    base = ("window", 11)
    left = Participant("a", 100, 320, 96, base, ledge=(20, 150))
    right = Participant("b", 200, 320, 96, base, ledge=(160, 420))
    assert not SocialInteractionEngine.near(left, right)


def test_activity_starts_after_dialogue_and_restores_behavior():
    engine = SocialInteractionEngine(Random(1))
    pets = {
        "a": Participant("a", 100, 320, 96, ("floor",)),
        "b": Participant("b", 200, 320, 96, ("floor",)),
    }
    engine.update(6, pets)
    scene = engine.scenes[0]
    engine.update(scene.duration, pets)
    assert scene.activity == "rest" and scene.pose == "sitting"
    engine.update(scene.duration, pets)
    assert not engine.scenes
