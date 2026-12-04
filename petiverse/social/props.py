from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class Bubble(QWidget):
    def __init__(self, on_top: bool):
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.resize(43, 39)
        self.emoji = ""
        self.opacity = 0.0

    def present(self, emoji: str, opacity: float, anchor: QPoint, screen: QRect):
        self.emoji, self.opacity = emoji, opacity
        x = max(
            screen.left(),
            min(anchor.x() - self.width() // 2, screen.right() + 1 - self.width()),
        )
        y = max(
            screen.top(),
            min(anchor.y() - self.height(), screen.bottom() + 1 - self.height()),
        )
        self.move(x, y)
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.opacity)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(1.5, 1.5, 40, 30), 10, 10)
        tail = QPainterPath()
        tail.moveTo(16, 28)
        tail.lineTo(21, 36)
        tail.lineTo(27, 28)
        tail.closeSubpath()
        painter.setPen(QPen(QColor("#a57d69"), 1.2))
        painter.setBrush(QColor("#fff7e7"))
        painter.drawPath(shape.united(tail))
        font = QFont()
        font.setPixelSize(19)
        painter.setFont(font)
        painter.setPen(QColor("#493428"))
        painter.drawText(QRect(2, 1, 39, 30), Qt.AlignmentFlag.AlignCenter, self.emoji)


class PropManager:
    def __init__(self):
        self.bubbles: dict[tuple[str, str], Bubble] = {}

    def bubble(self, pair, emoji, opacity, anchor, screen, on_top):
        view = self.bubbles.get(pair)
        if (
            view is not None
            and bool(view.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != on_top
        ):
            self.remove(pair)
            view = None
        if view is None:
            view = self.bubbles[pair] = Bubble(on_top)
        view.present(emoji, opacity, anchor, screen)

    def hide(self, pair):
        view = self.bubbles.get(pair)
        if view is not None:
            view.hide()

    def remove(self, pair):
        view = self.bubbles.pop(pair, None)
        if view is not None:
            view.close()
            view.deleteLater()

    def retain(self, visible):
        for pair in self.bubbles.keys() - visible:
            self.remove(pair)
