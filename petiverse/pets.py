from collections.abc import Callable
from dataclasses import dataclass, field
from random import Random
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .behavior import BehaviorEngine, Personality
from .movement import PRESETS, MovementEngine
from .overlay import DesktopOverlay, available_screens
from .social.activity import ACTIVITIES
from .social.interaction import Participant, SocialInteractionEngine
from .social.props import PropManager
from .sprites import EMBER, AnimationEngine, Sprite, SpriteLoader
from .window_manager import WindowManager, WindowSurface
from .windows_geometry import read_windows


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
    window_rest: bool = False


class PetInstance:
    def __init__(
        self, definition: PetDefinition, state: PetState, loader: SpriteLoader
    ):
        self.definition = definition
        self.throw_multiplier = 1.0
        self.surfaces: tuple[WindowSurface, ...] = ()
        self.read_drop_surfaces: Callable[[], tuple[WindowSurface, ...]] | None = None
        self.settle_on_window = False
        self.roam_windows = True
        self.align_feet = False
        self.social_pose: str | None = None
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
        self.movement.sitting = None
        self.state.window_rest = False
        self.settle_on_window = False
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
            if with_throw and self.read_drop_surfaces is not None:
                self.surfaces = self.read_drop_surfaces()
            vx, vy = self.overlay.release_velocity if with_throw else (0, 0)
            velocity = (vx * self.throw_multiplier, vy * self.throw_multiplier)
            self.settle_on_window = (
                self.align_feet and with_throw and all(abs(v) < 35 for v in velocity)
            )
            self.movement.release(screens, velocity=velocity, surfaces=self.surfaces)
            self.update_window_rest()
            self.place()
        else:
            self.behavior.react()

    def update_window_rest(self):
        if self.settle_on_window and self.movement.platform is not None:
            self.state.window_rest = True
            self.settle_on_window = False
        elif not self.movement.falling:
            self.settle_on_window = False

    def resize(self, size: int, screens):
        self.movement.y += self.movement.size - size
        self.state.size = self.movement.size = size
        self.overlay.resize(size, size)
        if screens:
            if self.movement.platform is not None:
                self.movement.follow_platform(screens, self.surfaces)
            else:
                self.movement.release(screens, surfaces=self.surfaces)
        self.place()

    def place(self):
        x, y = round(self.movement.x), round(self.movement.y)
        if (x, y) != (self.overlay.x(), self.overlay.y()):
            self.overlay.move(x, y)
        self.state.x, self.state.y = x, y

    def tick(self, seconds: float, frequency: float, screens, animations_paused=False):
        if self.overlay.offset is not None and not self.state.pinned:
            state = "dragging"
        elif (
            self.state.pinned
            and self.movement.platform is None
            and not self.movement.falling
        ):
            self.behavior.advance(seconds, 0)
            state = self.behavior.state
        else:
            roaming = not (self.state.pinned or self.state.paused or self.social_pose)
            roam_support = self.roam_windows and roaming and not self.state.window_rest
            previous = self.behavior.state
            if roaming and not (self.movement.falling or self.movement.landing):
                self.behavior.advance(seconds, frequency * self.state.activity / 100)
            if (
                self.movement.platform is not None
                and roam_support
                and previous != "playing"
                and self.behavior.state == "playing"
            ):
                center = self.movement.x + self.movement.size / 2
                ledge = self.movement.platform
                left, right = center - ledge.left, ledge.right - center
                if min(left, right) < 35:
                    self.movement.facing = -1 if left < right else 1
                    self.movement.leave_platform(jump=True)
            self.movement.advance(
                seconds,
                self.behavior.speed if roaming else 0,
                screens,
                self.surfaces,
                roam_windows=roam_support,
            )
            self.update_window_rest()
            if self.movement.falling:
                state = "falling"
            elif self.movement.platform is not None:
                state = (
                    self.behavior.state
                    if abs(self.movement.velocity_x) > 5 and roaming
                    else "sitting_on_window"
                )
            elif self.movement.landing:
                state = "landing"
            else:
                if not roaming and self.social_pose is None:
                    self.behavior.advance(seconds, 0)
                state = self.behavior.state
            if self.social_pose is not None and not self.movement.falling:
                state = self.social_pose
        self.place()
        compression = 0.08 * self.movement.landing / self.movement.preset.landing
        if animations_paused:
            self.overlay.set_compression(0)
            frame = self.overlay.frame
            foot = self.animation.loader.foot_ratio(frame) if self.align_feet else 1.0
            self.overlay.present(frame, self.overlay.flipped, foot)
            return
        self.overlay.set_compression(compression)
        frame, flipped = self.animation.frame(state, seconds, self.movement.facing)
        foot = self.animation.loader.foot_ratio(frame) if self.align_feet else 1.0
        self.overlay.present(frame, flipped, foot)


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
        self.window_manager = WindowManager(read_windows)
        self.social = SocialInteractionEngine()
        self.social_enabled = True
        self.social_bubbles = True
        self.props = PropManager()
        self.use_windows = False
        self.roam_windows = True
        self.throw_multiplier = 1.0
        self.elasticity = 0.16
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
        self.cancel_social()
        self.screens = available_screens()
        self.window_manager.clear()
        if self.screens:
            for pet in self.instances.values():
                if pet.movement.platform is None:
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
        self.configure_instance(instance)
        instance.read_drop_surfaces = self.drop_surfaces
        if self.use_windows and not (self.fullscreen or self.hidden or state.hidden):
            instance.surfaces = self.window_manager.snapshot()
        if self.screens:
            instance.movement.release(self.screens, surfaces=instance.surfaces)
            if state.pinned and instance.movement.platform is None:
                instance.movement.falling = False
        instance.place()
        self.instances[state.id] = instance
        instance.overlay.grabbed.connect(lambda key=state.id: self.cancel_social(key))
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
        self.cancel_social(instance_id)
        self.social.cooldown.pop(instance_id, None)
        self.social.relationships.remove(instance_id)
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
            if not visible or pet.state.pinned or pet.state.paused:
                self.cancel_social(pet.state.id)
            active |= visible
        if active and not self.timer.isActive():
            self.last_tick = monotonic()
            self.timer.start()
        elif not active:
            self.timer.stop()
        if self.animations_paused:
            self.cancel_social()

    def tick(self):
        now = monotonic()
        seconds = min(now - self.last_tick, 0.25)
        self.last_tick = now
        if self.screens:
            surfaces = self.window_manager.snapshot(now) if self.use_windows else ()
            for pet in self.instances.values():
                if pet.overlay.isVisible():
                    pet.surfaces = surfaces
                    pet.tick(
                        seconds, self.frequency, self.screens, self.animations_paused
                    )
            if self.social_enabled:
                self.social.update(seconds, self.social_participants())
                if (
                    self.social.scenes
                    or self.props.bubbles
                    or self.props.tables
                    or any(pet.social_pose for pet in self.instances.values())
                ):
                    self.update_social_views()
        else:
            self.cancel_social()
        self.reschedule()

    def social_participants(self) -> dict[str, Participant]:
        participants: dict[str, Participant] = {}
        if self.animations_paused:
            return participants
        for key, pet in self.instances.items():
            movement = pet.movement
            if (
                not pet.overlay.isVisible()
                or pet.overlay.offset is not None
                or pet.state.pinned
                or pet.state.paused
                or movement.falling
                or movement.landing
            ):
                continue
            seat = movement.platform
            screen = movement.screen_for(self.screens)
            position = (screen.x(), screen.y())
            support = (
                ("window", seat.identity, position) if seat else ("floor", position)
            )
            participants[key] = Participant(
                key,
                movement.x + movement.size / 2,
                movement.y + movement.size,
                movement.size,
                support,
                pet.behavior.state,
                (seat.left, seat.right) if seat else None,
                pet.definition.personality,
            )
        return participants

    def cancel_social(self, key: str | None = None):
        self.social.cancel(key)
        self.update_social_views()

    def update_social_views(self):
        for pet in self.instances.values():
            pet.social_pose = None
        active = set()
        furnished = set()
        for scene in self.social.scenes:
            left, right = (self.instances[key] for key in scene.pair)
            facing = (
                1
                if left.movement.x + left.state.size / 2
                < right.movement.x + right.state.size / 2
                else -1
            )
            for pet, direction in ((left, facing), (right, -facing)):
                pet.movement.velocity_x = 0
                pet.movement.facing = direction
                pet.social_pose = scene.pose or (
                    "sitting_on_window" if pet.movement.platform else "idle"
                )
            if self.social_bubbles:
                active.add(scene.pair)
            if scene.activity:
                activity = ACTIVITIES[scene.activity]
                if activity.prop is not None:
                    furnished.add(scene.pair)
                    center_x = (
                        left.movement.x
                        + left.state.size / 2
                        + right.movement.x
                        + right.state.size / 2
                    ) / 2
                    feet = left.movement.y + left.state.size
                    anchor = QPoint(round(center_x), round(feet))
                    screen = left.movement.screen_for(self.screens)
                    alpha = min(
                        1.0,
                        scene.elapsed / 0.35,
                        (scene.duration - scene.elapsed) / 0.35,
                    )
                    self.props.table(
                        scene.pair, activity.prop, alpha, anchor, screen, self.on_top
                    )
            bubble = scene.bubble() if self.social_bubbles else None
            if bubble is None:
                self.props.hide(scene.pair)
                continue
            speaker, emoji, opacity = bubble
            pet = self.instances[speaker]
            screen = pet.movement.screen_for(self.screens)
            visual_top = max(0, round(pet.overlay.target().top()))
            anchor = pet.overlay.pos() + QPoint(pet.state.size // 2, visual_top + 4)
            self.props.bubble(scene.pair, emoji, opacity, anchor, screen, self.on_top)
        self.props.retain(active, furnished)

    def configure_social(
        self,
        enabled: bool,
        frequency: float,
        bubbles: bool,
        activities: bool,
        limit: int,
    ):
        self.social_enabled = enabled
        self.social_bubbles = bubbles
        self.social.frequency = frequency
        self.social.activities.enabled = activities
        self.social.limit = limit
        if not enabled:
            self.cancel_social()
            return
        for index, scene in enumerate(self.social.scenes[:]):
            if index >= limit or (scene.activity is not None and not activities):
                self.social.finish(scene)
        self.update_social_views()

    def drop_surfaces(self) -> tuple[WindowSurface, ...]:
        return self.window_manager.snapshot(fresh=True) if self.use_windows else ()

    def configure_instance(self, pet: PetInstance):
        pet.throw_multiplier = self.throw_multiplier
        pet.movement.elasticity = self.elasticity
        pet.align_feet = self.use_windows
        pet.roam_windows = self.roam_windows
        if not self.use_windows:
            pet.surfaces = ()
            pet.movement.leave_platform()

    def configure_physics(
        self,
        advanced: bool,
        multiplier: float,
        elasticity: float,
        use_windows: bool,
        roam_windows: bool,
    ):
        self.throw_multiplier = multiplier if advanced else 0.0
        self.elasticity = elasticity if advanced else 0.0
        self.use_windows = advanced and use_windows
        self.roam_windows = roam_windows
        if not self.use_windows:
            self.window_manager.clear()
        for pet in self.instances.values():
            self.configure_instance(pet)
            if not advanced and pet.movement.falling:
                pet.movement.velocity_x = 0
                pet.movement.velocity_y = max(0, pet.movement.velocity_y)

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
                or (
                    pet.behavior.speed
                    and not pet.state.paused
                    and pet.social_pose is None
                )
                or pet.overlay.offset is not None
            )
            for pet in self.instances.values()
        )
        interval = 67 if self.power_saving else 16 if moving else 40
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)

    def close(self):
        self.timer.stop()
        self.cancel_social()
        for pet in self.instances.values():
            pet.overlay.close()
            pet.overlay.deleteLater()
        self.instances.clear()
        self.social.relationships.scores.clear()
