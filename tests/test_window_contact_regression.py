from PySide6.QtCore import QPoint, QRect

from petiverse.movement import MovementEngine
from petiverse.overlay import available_screens
from petiverse.pets import BUILTIN, PetManager, PetState
from petiverse.settings import SettingsManager
from petiverse.window_manager import WindowManager, WindowSurface


def test_release_refreshes_window_that_appeared_during_drag(qapp):
    screen = available_screens()[0]
    y = screen.top() + 220
    left = screen.left()
    edges = []
    manager = PetManager()
    manager.window_manager = WindowManager(lambda: tuple(edges), interval=60)
    manager.configure_physics(True, 0.85, 0.16, True, False)
    try:
        pet = manager.add(BUILTIN, PetState("ember", left + 100, y - 128))
        assert pet.surfaces == ()
        edge = WindowSurface((1, 1), left + 30, left + 430, y, left + 30, left + 430)
        edges.append(edge)
        pet.drag(QPoint(left + 139, y - 128))
        pet.release(True)
        assert pet.movement.platform == edge
        assert pet.state.y == y - 128
    finally:
        manager.close()
        manager.deleteLater()


def test_releasing_below_one_way_surface_does_not_snap_up():
    screens = [QRect(0, 0, 1200, 800)]
    edge = WindowSurface((1, 1), 200, 750, 350, 200, 750)
    pet = MovementEngine(344, 258, 100)
    pet.release(screens, surfaces=(edge,))
    assert pet.platform is None and pet.y == 258
    pet.advance(0.16, 0, screens, (edge,))
    assert pet.falling and pet.y > 258


def test_window_keeps_local_seat_offset_when_partly_offscreen():
    screens = [QRect(0, 0, 1200, 800)]
    old = WindowSurface((1, 1), 200, 750, 350, 200, 750)
    moved = WindowSurface(old.identity, 1000, 1200, 350, 1000, 1550)
    pet = MovementEngine(440, 250, 100)
    pet.release(screens, surfaces=(old,))
    pet.advance(0.016, 0, screens, (moved,))
    assert pet.platform == moved and pet.x == 1100
    pet.advance(0.016, 0, screens, (old,))
    assert pet.platform == old and pet.x == 440


def test_gentle_drop_stays_seated_and_saves_roaming_choice(qapp, tmp_path):
    screen = available_screens()[0]
    left, y = screen.left(), screen.top() + 260
    edge = WindowSurface((1, 1), left + 30, left + 520, y, left + 30, left + 520)
    manager = PetManager()
    manager.window_manager = WindowManager(lambda: (edge,))
    manager.configure_physics(True, 0.85, 0.16, True, True)
    try:
        pet = manager.add(BUILTIN, PetState("ember", left + 140, y - 150))
        pet.drag(QPoint(left + 140, y - 160))
        pet.release(True)
        assert pet.movement.platform is None
        for _ in range(750):
            pet.tick(0.04, 2, [screen])
        assert pet.state.window_rest
        assert pet.movement.sitting is not None
        assert pet.movement.sitting.hwnd == 1
        assert (pet.state.x, pet.state.y) == (left + 140, y - 128)

        settings = SettingsManager(tmp_path)
        profile = settings.load()
        profile.pets = [pet.state]
        settings.save(profile)
        assert settings.load().pets[0].window_rest
        pet.state.window_rest = False
        settings.save(profile)
        assert not settings.load().pets[0].window_rest
    finally:
        manager.close()
        manager.deleteLater()
