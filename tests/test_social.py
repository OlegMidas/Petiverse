from random import Random

import pytest
from PySide6.QtCore import QPoint, Qt
from shiboken6 import isValid

from petiverse.pets import BUILTIN, PetManager, PetState
from petiverse.settings import SettingsManager
from petiverse.social.dialogue import THEMES
from petiverse.social.interaction import Participant, Scene, SocialInteractionEngine
from petiverse.social.personality import CHARACTERS, PersonalityProfile, profile_for
from petiverse.window_manager import WindowManager, WindowSurface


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


@pytest.mark.parametrize("count", [5, 10, 20])
def test_many_pets_respect_budget_and_keep_scenes_disjoint(count):
    engine = SocialInteractionEngine(Random(12))
    engine.limit = 2
    engine.frequency = 1.75
    pets = {
        str(i): Participant(str(i), 90 * i, 320, 72, ("floor",)) for i in range(count)
    }
    peak = 0
    starts = set()
    for _ in range(2_400):
        engine.update(0.125, pets)
        pairs = [key for scene in engine.scenes for key in scene.pair]
        assert len(pairs) == len(set(pairs))
        assert len(engine.scenes) <= 2
        peak = max(peak, len(engine.scenes))
        starts.update(
            (scene.pair, round(engine.clock - scene.elapsed, 2))
            for scene in engine.scenes
        )
    assert 1 <= peak <= 2
    assert len(starts) > 5
    assert len(engine.relationships.scores) <= count * (count - 1) // 2


@pytest.mark.parametrize("activity", ["tea", "cards", "rest"])
def test_scene_draws_and_disposes_temporary_widgets(qapp, qtbot, activity):
    manager = PetManager()
    screen = manager.screens[0]
    size = 80
    y = screen.bottom() + 1 - size
    try:
        left = manager.add(
            BUILTIN, PetState("ember", screen.left() + 105, y, size=size)
        )
        right = manager.add(
            BUILTIN, PetState("ember", screen.left() + 236, y, size=size)
        )
        manager.timer.stop()
        left.behavior.state = "walking"
        right.behavior.state = "running"
        participants = manager.social_participants()
        scene = Scene(
            (left.state.id, right.state.id),
            participants[left.state.id].support,
            ("😊", "❤️", "👍", "😊"),
            0.6,
        )
        manager.social.scenes.append(scene)
        manager.update_social_views()
        assert left.social_pose == right.social_pose == "idle"
        assert (left.movement.facing, right.movement.facing) == (1, -1)
        x = left.state.x
        left.tick(0.1, 1, [screen])
        assert left.state.x == x
        bubble = manager.props.bubbles[scene.pair]
        assert bubble.isVisible() and not bubble.grab().isNull()
        assert bubble.windowFlags() & Qt.WindowType.WindowTransparentForInput
        assert bubble.opacity == pytest.approx(1)

        scene.elapsed = 0.39
        manager.update_social_views()
        assert 0 < bubble.opacity < 1
        scene.elapsed = 1.24
        manager.update_social_views()
        assert not bubble.isVisible()
        scene.activity, scene.elapsed = activity, 0.8
        manager.update_social_views()
        table = manager.props.tables.get(scene.pair)
        if activity == "rest":
            assert table is None
        else:
            assert table is not None and table.isVisible()
            image = table.grab().toImage()
            assert image.pixelColor(0, 0).alpha() == 0
            assert (
                image.pixelColor(
                    round(15 * image.devicePixelRatio()),
                    round(15 * image.devicePixelRatio()),
                ).alpha()
                > 0
            )
        assert left.social_pose == right.social_pose == "sitting"
        left.overlay.grabbed.emit()
        assert not manager.social.scenes
        assert not manager.props.bubbles and not manager.props.tables
        assert left.social_pose is right.social_pose is None
        qtbot.waitUntil(lambda: not isValid(bubble))
        if table is not None:
            qtbot.waitUntil(lambda: not isValid(table))
    finally:
        manager.close()
        manager.deleteLater()


def test_social_settings_round_trip_with_previous_profile(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"version":1,"preferences":{"language":"ru"}}', encoding="utf-8")
    settings = SettingsManager(tmp_path)
    profile = settings.load()
    assert profile.preferences.social_enabled and profile.preferences.social_limit == 1
    prefs = profile.preferences
    prefs.social_enabled = prefs.social_bubbles = prefs.social_activities = False
    prefs.social_frequency, prefs.social_limit = 135, 2
    settings.save(profile)
    assert settings.load().preferences == prefs


def test_window_activity_follows_platform_and_cleans_up_when_it_disappears(qapp):
    manager = PetManager()
    screen = manager.screens[0]
    left, top = screen.left() + 32, screen.top() + 200
    initial = WindowSurface((1234, 56), left, left + 460, top, left, left + 460)
    surfaces = [initial]
    manager.window_manager = WindowManager(lambda: tuple(surfaces), interval=0)
    manager.configure_physics(True, 0.85, 0.16, True, False)
    try:
        first = manager.add(BUILTIN, PetState("ember", left + 100, top - 80, size=80))
        second = manager.add(BUILTIN, PetState("ember", left + 238, top - 80, size=80))
        manager.timer.stop()

        def tick():
            manager.last_tick -= 0.25
            manager.tick()

        tick()
        participants = manager.social_participants()
        pair = (first.state.id, second.state.id)
        scene = Scene(pair, participants[pair[0]].support, (), 0.8, "tea")
        manager.social.scenes.append(scene)
        manager.update_social_views()
        table = manager.props.tables[pair]
        position = table.pos()

        surfaces[0] = WindowSurface(
            initial.identity, left + 30, left + 490, top + 35, left + 30, left + 490
        )
        tick()
        assert table.pos() - position == QPoint(30, 35)
        assert manager.social.scenes == [scene]
        assert first.social_pose == second.social_pose == "sitting"

        surfaces.clear()
        tick()
        assert not manager.social.scenes and not manager.props.tables
        assert first.movement.falling and second.movement.falling
    finally:
        manager.close()
        manager.deleteLater()
