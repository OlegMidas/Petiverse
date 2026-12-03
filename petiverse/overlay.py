from time import monotonic

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap, QRegion, QTransform
from PySide6.QtWidgets import QWidget

from .throw import ThrowSampler


class DesktopOverlay(QWidget):
    grabbed = Signal()
    dragged = Signal(QPoint)
    released = Signal(bool)
    context_requested = Signal(QPoint)

    def __init__(self, size: int = 128):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.frame = QPixmap()
        self.flipped = False
        self.compression = 0.0
        self.foot_ratio = 1.0
        self.offset: QPoint | None = None
        self.start = QPoint()
        self.moved = False
        self.throw_sampler = ThrowSampler()
        self.release_velocity = (0.0, 0.0)
        self.click_through = False
        self.pinned = False
        self.resize(size, size)
        self.configure(True, False)

    def configure(self, on_top: bool, click_through: bool):
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.click_through = click_through
        if flags != self.windowFlags():
            visible, position = self.isVisible(), self.pos()
            self.setWindowFlags(flags)
            self.move(position)
            if visible:
                self.show()
        self.update_input_region()

    def target(self) -> QRectF:
        if self.frame.isNull():
            return QRectF()
        ratio = min(
            self.width() / self.frame.width(), self.height() / self.frame.height()
        )
        width, height = self.frame.width() * ratio, self.frame.height() * ratio
        height *= 1 - self.compression
        return QRectF(
            (self.width() - width) / 2,
            self.height() - height * self.foot_ratio,
            width,
            height,
        )

    def set_compression(self, amount):
        if amount != self.compression:
            self.compression = amount
            self.update_input_region()
            self.update()

    def update_input_region(self):
        # Windows layered windows already hit-test nonzero-alpha pixels.
        if QGuiApplication.platformName() in {"windows", "offscreen"}:
            return
        if self.frame.isNull() or self.click_through:
            self.clearMask()
            return
        target = self.target().toRect()
        pixmap = self.frame.scaled(
            target.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        if self.flipped:
            pixmap = pixmap.transformed(QTransform().scale(-1, 1))
        mask = pixmap.mask()
        if not mask.isNull():
            self.setMask(
                QRegion(mask).translated(target.topLeft()) & QRegion(self.rect())
            )
        else:
            self.clearMask()

    def present(self, frame: QPixmap, flipped: bool, foot_ratio: float = 1.0):
        if (
            self.frame.cacheKey() != frame.cacheKey()
            or flipped != self.flipped
            or foot_ratio != self.foot_ratio
        ):
            self.frame, self.flipped, self.foot_ratio = frame, flipped, foot_ratio
            self.update_input_region()
            self.update()

    def resizeEvent(self, event):
        self.update_input_region()
        super().resizeEvent(event)

    def paintEvent(self, event):
        if self.frame.isNull():
            return
        painter = QPainter(self)
        if self.flipped:
            painter.translate(self.width(), 0)
            painter.scale(-1, 1)
        painter.drawPixmap(self.target(), self.frame, QRectF(self.frame.rect()))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.throw_sampler.record(event.globalPosition(), monotonic(), start=True)
            self.release_velocity = (0.0, 0.0)
            self.start = event.globalPosition().toPoint()
            self.offset = self.start - self.pos()
            self.moved = False
            self.grabbed.emit()

    def mouseMoveEvent(self, event):
        if self.offset is not None:
            self.throw_sampler.record(event.globalPosition(), monotonic())
            point = event.globalPosition().toPoint()
            self.moved |= (point - self.start).manhattanLength() >= 4
            if self.moved and not self.pinned:
                self.dragged.emit(point - self.offset)

    def mouseReleaseEvent(self, event):
        if self.offset is not None and event.button() == Qt.MouseButton.LeftButton:
            now = monotonic()
            self.throw_sampler.record(event.globalPosition(), now)
            self.release_velocity = self.throw_sampler.velocity(now)
            point = event.globalPosition().toPoint()
            self.moved |= (point - self.start).manhattanLength() >= 4
            if self.moved and not self.pinned:
                self.dragged.emit(point - self.offset)
            self.offset = None
            self.released.emit(self.moved and not self.pinned)
        elif event.button() == Qt.MouseButton.RightButton:
            self.context_requested.emit(event.globalPosition().toPoint())


def available_screens():
    return [screen.availableGeometry() for screen in QGuiApplication.screens()]
