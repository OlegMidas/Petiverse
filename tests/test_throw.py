import pytest
from PySide6.QtCore import QPointF, QRect

from petiverse.movement import MovementEngine
from petiverse.throw import ThrowSampler

SCREEN = [QRect(0, 0, 1000, 800)]


def test_smoothed_throw_uses_direction_and_ignores_stale_motion():
    sampler = ThrowSampler()
    for i in range(5):
        sampler.record(QPointF(60 + i * 10, 200 - i * 6), i * 0.02)
    assert sampler.velocity(0.084) == pytest.approx((500, -300))
    assert sampler.velocity(0.25) == (0, 0)


def test_throw_right_and_up_lands_and_stops():
    pet = MovementEngine(300, 400, 100)
    pet.release(SCREEN, velocity=(500, -340))
    pet.advance(0.3, 0, SCREEN)
    assert pet.x > 380 and pet.y < 360
    assert 0 < pet.velocity_x < 500
    for _ in range(180):
        pet.advance(1 / 60, 0, SCREEN)
    assert pet.y == 700 and not pet.falling
    assert pet.velocity_x == pet.velocity_y == 0


def test_throw_bounces_gently_but_stays_inside_work_area():
    pet = MovementEngine(890, 5, 100)
    pet.release(SCREEN, velocity=(4500, -4500))
    assert (pet.velocity_x, pet.velocity_y) == (850, -550)
    pet.advance(0.04, 0, SCREEN)
    assert 0 <= pet.x <= 900 and 0 <= pet.y <= 700
    assert -160 <= pet.velocity_x < 0
    assert 0 < pet.velocity_y < 150
