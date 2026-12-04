from random import Random

from petiverse.social.dialogue import THEMES
from petiverse.social.interaction import Participant, SocialInteractionEngine
from petiverse.social.personality import CHARACTERS, PersonalityProfile, profile_for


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


def test_activity_starts_after_dialogue_and_restores_behavior(monkeypatch):
    engine = SocialInteractionEngine(Random(1))
    monkeypatch.setattr(engine.activities, "choose", lambda gap, weights: "rest")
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


def test_starter_profiles_resolve_slugs_and_localized_names():
    assert profile_for("Киллуа Золдик", "killua-2") == CHARACTERS["killua"]
    assert profile_for("Ryuzaki", "lawliet") == CHARACTERS["l"]
    assert profile_for("Почита", "pochita-mini") == CHARACTERS["pochita"]
    assert profile_for("Ангел").sleepiness > PersonalityProfile().sleepiness
    assert profile_for("Custom newcomer") == PersonalityProfile()


def test_relationships_reward_proximity_and_completions_and_are_bounded():
    engine = SocialInteractionEngine(Random(1))
    engine.activities.enabled = False
    pets = {
        "a": Participant("a", 100, 320, 96, ("floor",)),
        "b": Participant("b", 200, 320, 96, ("floor",)),
    }
    engine.update(6, pets)
    nearby = engine.relationships.weight("a", "b")
    assert 1 < nearby < 1.01
    engine.update(engine.scenes[0].duration, pets)
    assert engine.relationships.weight("b", "a") > nearby
    engine.relationships.add("a", "b", 500)
    assert engine.relationships.weight("a", "b") == 1.28
    engine.relationships.remove("a")
    assert engine.relationships.weight("a", "b") == 1
