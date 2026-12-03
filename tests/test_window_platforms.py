import json

import pytest
from PySide6.QtCore import QRect

from petiverse.movement import MovementEngine
from petiverse.settings import Preferences, Profile, SettingsManager
from petiverse.window_manager import (
    MonitorMap,
    WindowBounds,
    WindowManager,
    WindowSurface,
    visible_surfaces,
)

AREA = [QRect(0, 0, 1200, 900)]


def ledge(left=260, right=800, y=440, identity=(10, 100)):
    return WindowSurface(identity, left, right, y, left, right)


def test_occlusion_and_per_monitor_dpi_conversion():
    left = MonitorMap((-1600, 0, 0, 1000), (-1600, 0, 0, 960), -1600, 0, 1, 1)
    right = MonitorMap((0, 0, 1920, 1080), (0, 0, 1920, 1020), 0, 0, 1.5, 1.5)
    back = WindowBounds((2, 100), (-300, 300, 1200, 800))
    front = WindowBounds((1, 200), (300, 200, 600, 550))
    surfaces = visible_surfaces([front, back], [left, right])
    assert [
        (s.left, s.right, s.y) for s in surfaces if s.identity == back.identity
    ] == [(-300, 0, 300), (0, 200, 200), (400, 800, 200)]
    assert (
        visible_surfaces(
            [back], [MonitorMap(left.physical, (-1600, 350, 0, 960), -1600, 0, 1, 1)]
        )
        == ()
    )


def test_shared_window_cache_reads_at_most_once_per_interval():
    reads = []

    def read():
        reads.append(1)
        return (ledge(),)

    manager = WindowManager(read, interval=0.05)
    for now in [0, 0.01, 0.03, 0.049, 0.051]:
        assert manager.snapshot(now) == (ledge(),)
    assert len(reads) == 2
    manager.clear()
    assert manager.snapshot(0.052) == (ledge(),)
    assert len(reads) == 3


def test_swept_landing_selects_first_platform_at_high_speed():
    pet = MovementEngine(400, 150, 100)
    high, low = ledge(y=265), ledge(y=290, identity=(20, 100))
    pet.release(AREA, velocity=(720, 500))
    pet.advance(0.25, 0, AREA, (low, high))
    assert pet.platform == high
    assert pet.y == high.y - pet.size and not pet.falling
    assert pet.x > 400


def test_upward_throw_does_not_attach_from_below():
    pet = MovementEngine(400, 460, 100)
    surface = ledge(y=530)
    pet.release(AREA, velocity=(0, -380))
    pet.advance(0.35, 0, AREA, (surface,))
    assert pet.platform is None
    assert pet.y + pet.size < surface.y
    for _ in range(160):
        pet.advance(1 / 60, 0, AREA, (surface,))
    assert pet.platform == surface


def test_platform_tracks_window_movement_and_resize_then_falls_on_minimize():
    old = ledge()
    pet = MovementEngine(470, 333, 100)
    pet.release(AREA, surfaces=(old,))
    assert pet.platform == old and pet.y == 340
    moved = ledge(left=380, right=920, y=480)
    pet.advance(0.02, 0, AREA, (moved,))
    assert (pet.x, pet.y) == (590, 380)
    narrow = ledge(left=380, right=560, y=480)
    pet.advance(0.02, 0, AREA, (narrow,))
    assert narrow.contains(pet.x + 50)
    pet.advance(0.12, 0, AREA, ())
    assert pet.platform is None and pet.falling and pet.y > 380


def test_occlusion_over_walking_pet_detaches_platform():
    pet = MovementEngine(500, 340, 100)
    surface = ledge()
    pet.release(AREA, surfaces=(surface,))
    occluded = WindowSurface(surface.identity, 260, 470, surface.y, 260, 800)
    pet.advance(0.03, 0, AREA, (occluded,))
    assert pet.platform is None and pet.falling


def test_walk_off_and_manual_jump_do_not_reland_on_same_window():
    surface = ledge(right=540)
    pet = MovementEngine(470, 340, 100)
    pet.release(AREA, surfaces=(surface,))
    for _ in range(20):
        pet.advance(0.05, 82, AREA, (surface,))
    assert pet.falling and pet.platform is None
    pet = MovementEngine(440, 340, 100)
    pet.release(AREA, surfaces=(surface,))
    pet.leave_platform(jump=True)
    pet.advance(0.1, 0, AREA, (surface,))
    assert pet.y < 340
    for _ in range(40):
        pet.advance(0.1, 0, AREA, (surface,))
    assert pet.platform is None and pet.y == 800


def test_no_window_roaming_preserves_seated_position():
    pet = MovementEngine(400, 340, 100)
    surface = ledge()
    pet.release(AREA, surfaces=(surface,))
    for _ in range(40):
        pet.advance(0.04, 82, AREA, (surface,), roam_windows=False)
    assert pet.x == 400 and pet.platform == surface


def test_physics_settings_round_trip_and_legacy_defaults(tmp_path):
    settings = SettingsManager(tmp_path)
    settings.path.write_text(
        json.dumps({"version": 1, "preferences": {"fall_speed": "fast"}})
    )
    assert settings.load().preferences == Preferences(fall_speed="fast")
    prefs = Preferences(
        advanced_physics=False,
        throw_strength=123,
        collision_elasticity=32,
        window_platforms=False,
        window_roaming=False,
        fall_speed="normal",
    )
    settings.save(Profile(prefs))
    assert settings.load().preferences == prefs


def test_window_sit_uses_animation_and_feet_touch_surface(qapp):
    from petiverse.overlay import DesktopOverlay
    from petiverse.sprites import EMBER, AnimationEngine, SpriteLoader

    loader = SpriteLoader()
    frame, flipped = AnimationEngine(EMBER, loader).frame("sitting_on_window", 0, 1)
    assert (
        frame.cacheKey()
        == loader.frame(EMBER, EMBER.clips["sitting"].row, 0).cacheKey()
    )
    overlay = DesktopOverlay(128)
    foot = loader.foot_ratio(frame)
    overlay.present(frame, flipped, foot)
    target = overlay.target()
    assert target.y() + target.height() * foot == pytest.approx(128)
    overlay.close()


def test_disabling_physics_detaches_both_pets_and_clears_throws(qapp):
    from petiverse.pets import BUILTIN, PetManager, PetState

    surface = ledge()
    manager = PetManager()
    manager.screens = AREA
    manager.window_manager = WindowManager(lambda: (surface,))
    manager.configure_physics(True, 1.1, 0.2, True, False)
    try:
        first = manager.add(BUILTIN, PetState("ember", 400, 340, 100))
        second = manager.add(BUILTIN, PetState("ember", 510, 340, 100))
        assert first.movement.platform == second.movement.platform == surface
        manager.configure_physics(False, 1.1, 0.2, True, True)
        for pet in (first, second):
            assert pet.throw_multiplier == 0 and pet.movement.elasticity == 0
            assert pet.movement.platform is None and pet.movement.falling
            assert not pet.surfaces and pet.movement.velocity_x == 0
    finally:
        manager.close()
        manager.deleteLater()
