from random import Random

from PySide6.QtCore import QPoint, QRect, Qt

from petiverse.behavior import BehaviorEngine, Personality
from petiverse.movement import MovementEngine
from petiverse.pets import BUILTIN, PetManager
from petiverse.sprites import AnimationEngine, SpriteLoader


def test_gravity_and_screen_disconnect():
    left = QRect(-1600, -200, 1600, 900)
    right = QRect(0, 0, 1920, 1040)
    pet = MovementEngine(-500, 50, 100)
    pet.release([left, right])
    assert pet.falling
    for _ in range(100):
        pet.advance(0.04, 0, [left, right])
    assert (pet.x, pet.y, pet.falling) == (-500, 600, False)
    pet.release([right])
    assert pet.x == right.left() and pet.falling
    for _ in range(100):
        pet.advance(0.04, 0, [right])
    assert pet.y == 940 and not pet.falling


def test_bounces_and_brakes():
    screen = QRect(0, 0, 640, 500)
    pet = MovementEngine(539, 400, 100, velocity_x=42)
    pet.advance(0.05, 42, [screen])
    assert pet.x == 540 and pet.facing == -1
    for _ in range(5):
        pet.advance(0.05, 42, [screen])
    speed = abs(pet.velocity_x)
    pet.advance(0.05, 0, [screen])
    assert 0 < abs(pet.velocity_x) < speed


def test_sleep_reaction_and_zero_activity():
    behavior = BehaviorEngine(Random(10), Personality())
    behavior.since_interaction = 85
    behavior.remaining = 0
    behavior.advance(0.1, 1)
    assert behavior.state == "sleeping"
    behavior.react()
    assert behavior.state in {"happy", "confused"}
    behavior.advance(1.5, 0)
    assert behavior.state == "idle" and behavior.speed == 0


def test_sprite_timing_and_facing(qapp):
    loader = SpriteLoader()
    engine = AnimationEngine(BUILTIN.sprite, loader)
    before, flipped = engine.frame("idle", 0, -1)
    same, _ = engine.frame("idle", 0.10, -1)
    after, _ = engine.frame("idle", 0.16, 1)
    assert flipped and before.cacheKey() == same.cacheKey() != after.cacheKey()


def test_instances_drag_resize_and_visibility(qapp, qtbot):
    manager = PetManager(qapp)
    try:
        first = manager.add(BUILTIN)
        second = manager.add(BUILTIN, size=96)
        assert first.behavior is not second.behavior
        assert first.animation.loader is second.animation.loader
        assert manager.timer.isActive()
        screen = manager.screens[0]
        first.drag(QPoint(screen.left(), screen.top()))
        first.release(True)
        assert first.movement.falling and first.state.y == screen.top()
        first.resize(144, manager.screens)
        assert first.state.size == first.overlay.width() == 144
        manager.click_through = True
        manager.apply_visibility()
        assert first.overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
        manager.hidden = True
        manager.apply_visibility()
        assert not manager.timer.isActive() and not second.overlay.isVisible()
        manager.remove(first.state.id)
        assert list(manager.instances.values()) == [second]
    finally:
        manager.close()
        manager.deleteLater()


def test_gentle_fall_is_capped_and_lands_once():
    from petiverse.movement import PRESETS

    screen = QRect(0, 0, 900, 1200)
    pet = MovementEngine(50, 20, 100)
    pet.release([screen])
    pet.advance(0.016, 0, [screen])
    assert 0 < pet.velocity_y < 10
    speeds = []
    for _ in range(600):
        if not pet.falling:
            break
        speeds.append(pet.velocity_y)
        pet.advance(0.016, 0, [screen])
    assert max(speeds) == PRESETS["slow"].terminal
    assert speeds[-1] < speeds[len(speeds) // 2]
    assert pet.y == 1100 and pet.landing > 0
    pet.advance(0.25, 0, [screen])
    assert pet.y == 1100 and not pet.falling and pet.landing == 0
