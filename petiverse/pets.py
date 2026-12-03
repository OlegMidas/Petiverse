from dataclasses import dataclass, field
from random import Random
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .behavior import BehaviorEngine, Personality
from .movement import PRESETS, MovementEngine
from .overlay import DesktopOverlay, available_screens
from .sprites import EMBER, AnimationEngine, Sprite, SpriteLoader


@dataclass(frozen=True)
class PetDefinition:
    id: str
    name: str
    sprite: Sprite
    personality: Personality = Personality()
    catalog_slug: str | None = None


BUILTIN = PetDefinition("ember", "Ember", EMBER)


@dataclass
class PetState:
    pet_id: str
    x: int
    y: int
    size: int = 128
    activity: int = 100
    hidden: bool = False
    id: str = field(default_factory=lambda: uuid4().hex)
    pinned: bool = False
    paused: bool = False
    mouse_ignored: bool = False


class PetInstance:
    def __init__(
        self, definition: PetDefinition, state: PetState, loader: SpriteLoader
    ):
        self.definition = definition
        self.throw_multiplier = 1.0
        self.state = state
        self.overlay = DesktopOverlay(state.size)
        self.movement = MovementEngine(state.x, state.y, state.size)
        self.behavior = BehaviorEngine(Random(state.id), definition.personality)
        self.animation = AnimationEngine(definition.sprite, loader)
        self.overlay.grabbed.connect(self.grab)
        self.overlay.dragged.connect(self.drag)
        self.overlay.released.connect(self.release)
        self.overlay.present(*self.animation.frame("idle", 0, 1))

    def grab(self):
        self.behavior.since_interaction = 0

    def drag(self, position: QPoint):
        self.movement.x, self.movement.y = position.x(), position.y()
        screens = available_screens()
        if screens:
            self.movement.constrain(
                screens, position + QPoint(self.state.size // 2, self.state.size // 2)
            )
        self.place()

    def release(self, moved: bool, *, with_throw=True):
        screens = available_screens()
        if screens and moved:
            vx, vy = self.overlay.release_velocity if with_throw else (0, 0)
            self.movement.release(
                screens,
                velocity=(vx * self.throw_multiplier, vy * self.throw_multiplier),
            )
        else:
            self.behavior.react()

    def resize(self, size: int, screens):
        self.movement.y += self.movement.size - size
        self.state.size = self.movement.size = size
        self.overlay.resize(size, size)
        if screens:
            self.movement.release(screens)
        self.place()

    def place(self):
        x, y = round(self.movement.x), round(self.movement.y)
        if (x, y) != (self.overlay.x(), self.overlay.y()):
            self.overlay.move(x, y)
        self.state.x, self.state.y = x, y

    def tick(self, seconds: float, frequency: float, screens, animations_paused=False):
        if self.overlay.offset is not None and not self.state.pinned:
            state = "dragging"
        elif self.state.pinned:
            self.behavior.advance(seconds, 0)
            state = self.behavior.state
        else:
            if not (
                self.movement.falling or self.movement.landing or self.state.paused
            ):
                self.behavior.advance(seconds, frequency * self.state.activity / 100)
            self.movement.advance(
                seconds, 0 if self.state.paused else self.behavior.speed, screens
            )
            if self.movement.falling:
                state = "falling"
            elif self.movement.landing:
                state = "landing"
            else:
                if self.state.paused:
                    self.behavior.advance(seconds, 0)
                state = self.behavior.state
        self.place()
        compression = 0.08 * self.movement.landing / self.movement.preset.landing
        if animations_paused:
            self.overlay.set_compression(0)
            return
        self.overlay.set_compression(compression)
        self.overlay.present(
            *self.animation.frame(state, seconds, self.movement.facing)
        )


class PetManager(QObject):
    changed = Signal()
    interacted = Signal()
    dragged = Signal()
    context_requested = Signal(str, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.loader = SpriteLoader()
        self.instances: dict[str, PetInstance] = {}
        self.hidden = False
        self.fullscreen = False
        self.on_top = True
        self.click_through = False
        self.frequency = 1.0
        self.power_saving = False
        self.animations_paused = False
        self.fall_preset = PRESETS["slow"]
        self.screens = available_screens()
        self.last_tick = monotonic()
        self.timer = QTimer(self, interval=40, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication):
            raise RuntimeError("PetManager requires a Qt GUI application")
        app.screenAdded.connect(self.screen_added)
        app.screenRemoved.connect(self.refresh_screens)
        for screen in app.screens():
            self.screen_added(screen)

    def screen_added(self, screen):
        screen.availableGeometryChanged.connect(self.refresh_screens)
        self.refresh_screens()

    def refresh_screens(self, *_):
        self.screens = available_screens()
        if self.screens:
            for pet in self.instances.values():
                pet.movement.release(self.screens)
                pet.place()

    def add(
        self, definition: PetDefinition, state: PetState | None = None, size: int = 128
    ):
        if state is None:
            from PySide6.QtGui import QCursor

            point = QCursor.pos()
            movement = MovementEngine(point.x(), point.y(), size)
            if self.screens:
                region = movement.screen_for(self.screens, point)
                movement.x = (
                    region.center().x() - size // 2 + 36 * (len(self.instances) % 5 - 2)
                )
                movement.y = movement.bounds(region)[1]
            state = PetState(definition.id, round(movement.x), round(movement.y), size)
        instance = PetInstance(definition, state, self.loader)
        instance.movement.preset = self.fall_preset
        if self.screens:
            instance.movement.release(self.screens)
        instance.place()
        self.instances[state.id] = instance
        instance.overlay.released.connect(self.overlay_released)
        instance.overlay.context_requested.connect(
            lambda point, key=state.id: self.context_requested.emit(key, point)
        )
        self.apply_visibility()
        self.changed.emit()
        return instance

    def overlay_released(self, moved):
        if moved:
            self.dragged.emit()
        self.interacted.emit()

    def remove(self, instance_id: str):
        pet = self.instances.pop(instance_id)
        pet.overlay.close()
        pet.overlay.deleteLater()
        self.apply_visibility()
        self.changed.emit()

    def apply_visibility(self):
        active = False
        for pet in self.instances.values():
            pet.overlay.pinned = pet.state.pinned
            ignore = self.click_through or pet.state.mouse_ignored
            pet.overlay.configure(self.on_top, ignore)
            visible = not (pet.state.hidden or self.hidden or self.fullscreen)
            if not visible or ignore:
                if pet.overlay.offset is not None:
                    pet.overlay.offset = None
                    pet.release(True, with_throw=False)
            pet.overlay.setVisible(visible)
            active |= visible
        if active and not self.timer.isActive():
            self.last_tick = monotonic()
            self.timer.start()
        elif not active:
            self.timer.stop()

    def tick(self):
        now = monotonic()
        seconds = min(now - self.last_tick, 0.25)
        self.last_tick = now
        if self.screens:
            for pet in self.instances.values():
                if pet.overlay.isVisible():
                    pet.tick(
                        seconds, self.frequency, self.screens, self.animations_paused
                    )
        self.reschedule()

    def set_power_saving(self, enabled: bool):
        self.power_saving = enabled
        self.reschedule()

    def set_fall_speed(self, speed):
        self.fall_preset = PRESETS[speed]
        for pet in self.instances.values():
            pet.movement.preset = self.fall_preset

    def reschedule(self):
        moving = any(
            pet.overlay.isVisible()
            and not pet.state.pinned
            and (
                pet.movement.falling
                or pet.movement.landing
                or pet.movement.velocity_x
                or (pet.behavior.speed and not pet.state.paused)
                or pet.overlay.offset is not None
            )
            for pet in self.instances.values()
        )
        interval = 67 if self.power_saving else 16 if moving else 40
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)

    def close(self):
        self.timer.stop()
        for pet in self.instances.values():
            pet.overlay.close()
            pet.overlay.deleteLater()
        self.instances.clear()
